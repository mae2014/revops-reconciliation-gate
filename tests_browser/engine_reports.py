"""Reports produced by the actual engine CLI, for the viewer's compatibility tests.

Each case is a subset of sample_data (some deals, with their invoices and settlements), sometimes edited the
way a real export could be, then run through `python -m engine.cli` exactly as a user would. Nothing here
writes a report by hand: the viewer must accept what the engine really emits (legacy "0" aggregates included).
"""

from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "sample_data"
AS_OF = "2026-11-30"
CLEAN_DEALS = {"D-1001", "D-1002", "D-1003", "D-1004", "D-1005"}  # no finding on their own at AS_OF
ONE_LEAK_DEAL = "D-1031"  # one revenue_leakage finding (R1)

Rows = list[dict[str, str]]


def _read(path: Path) -> Rows:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _write(path: Path, rows: Rows, fields: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def subset(dst: Path, deals: set[str], edit: Callable[[dict[str, Rows]], None] | None = None) -> Path:
    """sample_data restricted to `deals`; `edit` may change the rows before they are written."""
    dst.mkdir(parents=True)
    for name in ("fx_rates.csv", "revops_policy.csv"):
        shutil.copy(SAMPLE / name, dst / name)
    deals_rows = [r for r in _read(SAMPLE / "crm_deals.csv") if r["deal_id"] in deals]
    inv_rows = [r for r in _read(SAMPLE / "billing_invoices.csv") if r["deal_id"] in deals]
    ids = {r["invoice_id"] for r in inv_rows}
    stl_rows = [r for r in _read(SAMPLE / "bank_settlements.csv") if r["invoice_id"] in ids]
    tables = {"crm_deals.csv": deals_rows, "billing_invoices.csv": inv_rows, "bank_settlements.csv": stl_rows}
    if edit:
        edit(tables)
    for name, rows in tables.items():
        _write(dst / name, rows, list(_read(SAMPLE / name)[0].keys()))
    return dst


def run_engine(work: Path, data: Path) -> dict[str, Any]:
    """Run the engine CLI in `work` on `data` and return the report it wrote."""
    out = work / "out" / "run.json"
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    proc = subprocess.run(  # noqa: S603 - fixed argv: this interpreter running the engine CLI
        [
            sys.executable,
            "-m",
            "engine.cli",
            "--data",
            str(data.relative_to(work)),
            "--as-of",
            AS_OF,
            "--out",
            str(out.relative_to(work)),
        ],
        cwd=work,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    if not out.exists():
        raise RuntimeError(f"engine wrote no report (exit {proc.returncode}): {proc.stderr[-400:]}")
    report: dict[str, Any] = json.loads(out.read_text(encoding="utf-8"))
    return report


def _signed(t: dict[str, Rows]) -> None:
    """Billing above the contract (ARR gap < 0) and a due invoice paid twice over (collection gap < 0)."""
    for r in t["billing_invoices.csv"]:
        if r["invoice_id"] == "INV-10004":
            r["billed_amount"] = "1600.00"
    for r in t["bank_settlements.csv"]:
        if r["invoice_id"] == "INV-10003":
            r["settled_amount"] = "2100.00"


def _corrupt(t: dict[str, Rows]) -> None:
    t["billing_invoices.csv"][0]["billing_period_start"] = "2026-13-45"


CASES: dict[str, tuple[set[str], Callable[[dict[str, Rows]], None] | None]] = {
    "zero_findings": (CLEAN_DEALS, None),
    "one_exposure": (CLEAN_DEALS | {ONE_LEAK_DEAL}, None),
    "signed_kpis": ({"D-1001"}, _signed),
    "blocked": ({"D-1001"}, _corrupt),
}


def build_all(base: Path) -> dict[str, dict[str, Any]]:
    reports = {}
    for name, (deals, edit) in CASES.items():
        work = base / name
        work.mkdir()
        reports[name] = run_engine(work, subset(work / "data", deals, edit))
    return reports
