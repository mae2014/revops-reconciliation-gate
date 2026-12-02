"""Shared helpers: build small, explicit datasets for isolated tests."""

from __future__ import annotations

import csv
import shutil
from datetime import date, timedelta
from pathlib import Path

import pytest

from engine.report import build

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "sample_data"
AS_OF = date(2026, 11, 30)
INPUTS = ("crm_deals.csv", "billing_invoices.csv", "bank_settlements.csv", "revops_policy.csv", "fx_rates.csv")

DEAL = {
    "deal_id": "D-0001",
    "account_name": "Acme Ltd",
    "stage": "closed_won",
    "close_date": "2026-11-01",
    "plan_tier": "growth",
    "billing_cycle": "monthly",
    "currency": "EUR",
    "contracted_mrr": "1000.00",
    "discount_pct": "0.00",
    "payment_terms_days": "30",
    "approval_status": "not_required",
    "owner": "A. Owner",
}
INVOICE = {
    "invoice_id": "INV-00001",
    "deal_id": "D-0001",
    "account_name": "Acme Ltd",
    "billing_period_start": "2026-11-01",
    "issue_date": "2026-11-02",
    "due_date": "2026-12-02",
    "currency": "EUR",
    "billed_amount": "1000.00",
    "tax_amount": "200.00",
    "status": "open",
    "attempt_count": "0",
    "last_failure_reason": "",
}
SETTLEMENT = {
    "settlement_id": "STL-00001",
    "invoice_id": "INV-00001",
    "settlement_date": "2026-11-20",
    "settled_amount": "1200.00",
    "currency": "EUR",
    "payment_method": "sepa_debit",
    "status": "settled",
    "instructed_currency": "",
    "instructed_amount": "",
}
POLICY = [
    {
        "policy_key": "max_discount_pct_without_approval",
        "value": "15",
        "unit": "percent",
        "owner": "VP Sales",
        "description": "cap",
    },
    {"policy_key": "max_days_close_to_invoice", "value": "3", "unit": "days", "owner": "Billing", "description": "d"},
    {
        "policy_key": "dunning_critical_attempts",
        "value": "2",
        "unit": "attempts",
        "owner": "Billing",
        "description": "a",
    },
    {
        "policy_key": "dunning_critical_days_past_due",
        "value": "7",
        "unit": "days",
        "owner": "Billing",
        "description": "p",
    },
    {
        "policy_key": "amount_tolerance",
        "value": "0.01",
        "unit": "currency_amount",
        "owner": "Finance",
        "description": "t",
    },
    {"policy_key": "fx_tolerance_pct", "value": "1.00", "unit": "percent", "owner": "Treasury", "description": "f"},
]
# Flat, round reference rates for hand-checkable tests: 1 EUR = 1.25 USD = 0.80 GBP.
FX = {"USD": "1.250000", "GBP": "0.800000"}


def fx_rows(start: date = date(2026, 9, 1), end: date = AS_OF, rates: dict | None = None) -> list[dict]:
    rows, day = [], start
    while day <= end:
        for ccy, rate in (rates or FX).items():
            rows.append(
                {
                    "rate_date": day.isoformat(),
                    "base_currency": "EUR",
                    "quote_currency": ccy,
                    "fx_rate": rate,
                    "source": "SYNTHETIC_REF",
                }
            )
        day += timedelta(days=1)
    return rows


def write_csv(path: Path, header: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=header, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def read_csv(path: Path) -> tuple[list[str], list[dict]]:
    with path.open("r", newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        return list(r.fieldnames or []), list(r)


def edit_csv(path: Path, fn) -> None:
    header, rows = read_csv(path)
    result = fn(header, rows)
    if result is not None:
        header, rows = result
    write_csv(path, header, rows)


def make_dataset(
    folder: Path,
    *,
    deals: list[dict[str, str]] | None = None,
    invoices: list[dict[str, str]] | None = None,
    settlements: list[dict[str, str]] | None = None,
    policy: dict[str, str] | None = None,
    fx: list[dict[str, str]] | None = None,
) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    write_csv(folder / "crm_deals.csv", list(DEAL), [{**DEAL, **d} for d in (deals or [])])
    write_csv(folder / "billing_invoices.csv", list(INVOICE), [{**INVOICE, **i} for i in (invoices or [])])
    write_csv(folder / "bank_settlements.csv", list(SETTLEMENT), [{**SETTLEMENT, **s} for s in (settlements or [])])
    pol = [dict(p) for p in POLICY]
    for p in pol:
        if policy and p["policy_key"] in policy:
            p["value"] = policy[p["policy_key"]]
    write_csv(folder / "revops_policy.csv", list(POLICY[0]), pol)
    write_csv(
        folder / "fx_rates.csv",
        ["rate_date", "base_currency", "quote_currency", "fx_rate", "source"],
        fx if fx is not None else fx_rows(),
    )
    return folder


def run(folder: Path, as_of: date = AS_OF) -> dict:
    return build(folder, as_of)


def findings(folder: Path, rule: str | None = None, as_of: date = AS_OF) -> list[dict]:
    doc = run(folder, as_of)
    assert doc["status"] == "ok", doc["data_checks"]["anomalies"]
    return [f for f in doc["findings"] if rule is None or f["rule_id"] == rule]


@pytest.fixture
def in_tmp(tmp_path: Path, monkeypatch) -> Path:
    """Run inside tmp_path with a copy of sample_data, as the CLI only accepts paths under the cwd."""
    monkeypatch.chdir(tmp_path)
    shutil.copytree(SAMPLE, tmp_path / "sample_data")
    return tmp_path


@pytest.fixture
def sample_copy(tmp_path: Path) -> Path:
    dst = tmp_path / "data"
    dst.mkdir()
    for name in INPUTS:
        shutil.copy(SAMPLE / name, dst / name)
    return dst


def sample_manifest() -> dict:
    """Counts and decoys of the development set, so tests follow the generator instead of copying numbers."""
    import json  # noqa: PLC0415

    return json.loads((ROOT / "sample_data" / "manifest.json").read_text(encoding="utf-8"))
