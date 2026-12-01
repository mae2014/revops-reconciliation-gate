"""Regression tests for the defects found by the independent review (step 7).

Each test reproduces the reviewer's case and fails on the code as it was before the fix.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from engine import cli
from engine.audit import seal, verify, write_report
from engine.policy import _plain
from engine.report import build

from .conftest import AS_OF, ROOT, fx_rows, make_dataset

NAME = "Jane Doe Consulting"
SALT = "s" * 32


def _main(args: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    code = cli.main(args)
    return code, capsys.readouterr().err


# ---- a valid single-currency dataset must not crash --------------------------------------------
def test_eur_only_dataset_without_fx_rates_runs(tmp_path: Path) -> None:
    folder = make_dataset(tmp_path / "eur", deals=[{"close_date": "2026-10-01"}], fx=[])
    doc = build(folder, AS_OF)
    assert doc["status"] == "ok"
    assert doc["kpis"]["fx_closing_rates"] == {}
    assert doc["kpis"]["consolidated_eur"]["contracted_arr"] == "12000.00"


def test_usd_only_rates_are_enough_for_a_usd_and_eur_dataset(tmp_path: Path) -> None:
    usd_only = fx_rows(rates={"USD": "1.250000"})
    folder = make_dataset(tmp_path / "d", deals=[{}, {"deal_id": "D-0002", "currency": "USD"}], fx=usd_only)
    doc = build(folder, AS_OF)
    assert doc["status"] == "ok"
    assert doc["kpis"]["fx_closing_rates"] == {"USD": "1.250000"}


# ---- --redact-pii covers blocked runs -----------------------------------------------------------
@pytest.mark.parametrize(
    "deal",
    [
        {"account_name": f"-{NAME}"},  # formula prefix in a free-text column
        {"owner": f"@{NAME}"},
        {"contracted_mrr": NAME},  # a name typed in a numeric column
    ],
)
def test_redacted_blocked_report_never_contains_the_offending_value(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], deal: dict[str, str]
) -> None:
    make_dataset(in_tmp / "d", deals=[deal])
    (in_tmp / "salt.txt").write_text(SALT, encoding="utf-8")
    args = ["--data", "d", "--as-of", "2026-11-30", "--out", "o/r.json", "--redact-pii", "--pii-salt-file", "salt.txt"]
    code, err = _main(args, capsys)
    assert code == 1
    text = (in_tmp / "o" / "r.json").read_text(encoding="utf-8")
    assert NAME not in text
    assert NAME not in err
    doc = json.loads(text)
    [anomaly] = doc["data_checks"]["anomalies"]
    assert anomaly["value"].startswith("REDACTED-")
    assert anomaly["column"] in deal  # still says where to look
    assert doc["privacy"]["pii_redaction"] is True


# ---- outputs: no symlinked checksum, no overwriting inputs --------------------------------------
def test_symlinked_checksum_file_is_refused(in_tmp: Path, capsys: pytest.CaptureFixture[str]) -> None:
    outside = in_tmp.parent / "outside.txt"
    outside.write_text("original", encoding="utf-8")
    (in_tmp / "o").mkdir()
    (in_tmp / "o" / "r.json.sha256").symlink_to(outside)
    code, err = _main(["--data", "sample_data", "--as-of", "2026-11-30", "--out", "o/r.json"], capsys)
    assert code == 2
    assert err.rstrip().endswith("[RRG-E012]")
    assert outside.read_text(encoding="utf-8") == "original"
    assert not (in_tmp / "o" / "r.json").exists()


@pytest.mark.parametrize(
    "extra",
    [
        ["--out", "sample_data/run.json"],
        ["--out", "o/r.json", "--export-csv", "sample_data/crm_deals.csv"],
    ],
)
def test_outputs_may_not_overwrite_inputs(in_tmp: Path, capsys: pytest.CaptureFixture[str], extra: list[str]) -> None:
    before = (in_tmp / "sample_data" / "crm_deals.csv").read_bytes()
    code, err = _main(["--data", "sample_data", "--as-of", "2026-11-30", *extra], capsys)
    assert code == 2
    assert err.rstrip().endswith("[RRG-E016]")
    assert (in_tmp / "sample_data" / "crm_deals.csv").read_bytes() == before
    assert not (in_tmp / "sample_data" / "run.json").exists()


def test_report_bytes_and_checksum_match_on_every_platform(tmp_path: Path) -> None:
    out = tmp_path / "r.json"
    digest = write_report({"a": "b\nc"}, out)
    data = out.read_bytes()
    assert b"\r\n" not in data
    assert (tmp_path / "r.json.sha256").read_bytes() == f"{digest}  r.json\n".encode()


# ---- strict number and date syntax --------------------------------------------------------------
@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("contracted_mrr", "\u0661\u0660\u0660\u0660.00"),  # Arabic-Indic digits
        ("payment_terms_days", "\u0663\u0660"),
        ("payment_terms_days", "30\n"),
        ("contracted_mrr", "-0.00"),
        ("payment_terms_days", "-0"),
        ("close_date", "2026-10-0\u0661"),
    ],
)
def test_only_ascii_digits_without_trailing_newline_or_negative_zero(tmp_path: Path, column: str, value: str) -> None:
    folder = make_dataset(tmp_path / "d", deals=[{column: value}])
    doc = build(folder, AS_OF)
    assert doc["status"] == "blocked"
    assert [a["column"] for a in doc["data_checks"]["anomalies"]] == [column]


def test_policy_values_are_written_in_fixed_point() -> None:
    assert _plain(Decimal("0.0000001")) == "0.0000001"
    assert _plain(Decimal("12")) == "12"
    assert _plain(5) == "5"


# ---- one problem, one finding; the register adds up to the headline ----------------------------
def test_duplicate_copy_is_not_also_reported_as_a_contract_mismatch(tmp_path: Path) -> None:
    invoices = [
        {"invoice_id": "INV-00001", "billed_amount": "900.00", "issue_date": "2026-11-02"},
        {"invoice_id": "INV-00002", "billed_amount": "900.00", "issue_date": "2026-11-03"},
    ]
    folder = make_dataset(tmp_path / "d", deals=[{}], invoices=invoices)
    found = {(f["rule_id"], f["entity_id"]) for f in build(folder, AS_OF)["findings"]}
    assert ("R8_DUPLICATE_INVOICE", "INV-00002") in found
    assert ("R2_CONTRACT_INVOICE_MISMATCH", "INV-00001") in found  # the original is still underbilled
    assert ("R2_CONTRACT_INVOICE_MISMATCH", "INV-00002") not in found


def test_register_adds_up_to_the_consolidated_at_risk_figures() -> None:
    doc = json.loads((ROOT / "ui" / "sample_run.json").read_text(encoding="utf-8"))
    by_rule = {k: Decimal(v) for k, v in doc["summary"]["at_risk_eur_by_rule"].items()}
    k = doc["kpis"]["consolidated_eur"]
    leakage = ("R1_UNBILLED_WON", "R2_CONTRACT_INVOICE_MISMATCH", "R3_UNAUTHORIZED_DISCOUNT", "R5_INVOICE_CASH_GAP",
               "R6_FX_RATE_DISCREPANCY")  # fmt: skip
    assert Decimal(k["revenue_leakage_at_risk"]) == sum(by_rule[r] for r in leakage)
    assert Decimal(k["collections_at_risk"]) == by_rule["R4_FAILED_PAYMENT_DUNNING"]
    assert Decimal(k["unapplied_cash_amount"]) == by_rule["R7_UNAPPLIED_CASH"]
    assert Decimal(k["billing_integrity_at_risk"]) == by_rule["R8_DUPLICATE_INVOICE"]
    lines = sum(Decimal(f["amount_at_risk_reporting_eur"]) for f in doc["findings"])
    assert lines == sum(by_rule.values())


# ---- integrity claims stay honest ---------------------------------------------------------------
def test_the_seal_detects_accidents_not_forgery() -> None:
    """Documented limit (threat T4): anyone can recompute an unkeyed SHA-256 seal."""
    doc = json.loads((ROOT / "ui" / "sample_run.json").read_text(encoding="utf-8"))
    doc["findings"][0]["amount_at_risk"] = "1.00"
    assert verify(json.dumps(doc)) is False  # an edit alone breaks the seal...
    assert verify(json.dumps(seal(doc))) is True  # ...but resealing hides it: proof needs a rerun
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Tamper-evident" not in readme
    assert "rerun" in readme


def test_line_endings_are_pinned_for_every_platform() -> None:
    assert "* text=auto eol=lf" in (ROOT / ".gitattributes").read_text(encoding="utf-8")
    git = shutil.which("git")
    if git is None or not (ROOT / ".git").exists():
        pytest.skip("needs a git checkout")
    tracked = subprocess.run(  # noqa: S603 - fixed arguments, git resolved by shutil.which
        [git, "ls-files", "--eol"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.splitlines()
    crlf = [line for line in tracked if "i/crlf" in line or "i/mixed" in line]
    assert crlf == []


def test_rates_of_unused_currencies_are_optional(tmp_path: Path) -> None:
    folder = make_dataset(tmp_path / "d", deals=[{}], fx=[])
    assert build(folder, date(2026, 11, 30))["status"] == "ok"
