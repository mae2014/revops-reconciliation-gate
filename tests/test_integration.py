"""End-to-end: ground truth on sample_data, determinism, output contract."""

from __future__ import annotations

import csv
import json
from decimal import Decimal
from pathlib import Path

from engine.cli import main
from engine.report import build, dumps

from .conftest import AS_OF, ROOT, SAMPLE, make_dataset, run


def test_ground_truth_exact_match():
    doc = build(SAMPLE, AS_OF)
    assert doc["status"] == "ok"
    got = {(f["rule_id"], f["entity_id"], f["severity"], f["amount_at_risk"], f["currency"]) for f in doc["findings"]}
    with (SAMPLE / "expected_findings.csv").open(encoding="utf-8") as f:
        expected = {(r["rule_id"], r["entity_id"], r["expected_severity"], r["amount_at_risk"], r["currency"])
                    for r in csv.DictReader(f)}
    assert len(expected) == 18
    assert got - expected == set(), "false positives"
    assert expected - got == set(), "missed findings"
    assert len(doc["findings"]) == 18  # no duplicates either


def test_no_decoy_fires():
    decoys = json.loads((SAMPLE / "manifest.json").read_text(encoding="utf-8"))["decoys"]
    assert len(decoys) == 11
    flagged_deals = {f["deal_id"] for f in build(SAMPLE, AS_OF)["findings"]}
    assert flagged_deals.isdisjoint(decoys)


def test_run_is_byte_identical_across_runs(tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    assert main(["--data", str(SAMPLE), "--as-of", "2026-11-30", "--out", str(a)]) == 0
    assert main(["--data", str(SAMPLE), "--as-of", "2026-11-30", "--out", str(b)]) == 0
    assert a.read_bytes() == b.read_bytes()


def test_run_json_contract(tmp_path):
    doc = build(SAMPLE, AS_OF)
    assert doc["as_of_date"] == "2026-11-30"
    assert doc["data_checks"]["label"] == "Data checks: 4 of 4 passed"
    assert "not a confirmed accounting loss" in doc["disclaimer"]["en"]
    assert "pas une perte comptable" in doc["disclaimer"]["fr"]
    assert set(doc["kpis"]) == {"EUR", "USD", "GBP"}
    assert doc["summary"]["by_rule"] == {"R1_UNBILLED_WON": 3, "R2_CONTRACT_INVOICE_MISMATCH": 4,
                                         "R3_UNAUTHORIZED_DISCOUNT": 3, "R4_FAILED_PAYMENT_DUNNING": 4,
                                         "R5_INVOICE_CASH_GAP": 4}
    # money never travels as a binary float, and no absolute path leaks into the report
    text = dumps(doc)
    json.loads(text, parse_float=lambda s: (_ for _ in ()).throw(AssertionError(f"float {s}")))
    assert str(ROOT) not in text and str(SAMPLE) not in text


def test_kpis_on_a_hand_checked_dataset(tmp_path):
    folder = make_dataset(tmp_path, deals=[
        {"deal_id": "D-0001", "contracted_mrr": "1000.00"},
        {"deal_id": "D-0002", "billing_cycle": "annual", "contracted_mrr": "500.00", "close_date": "2026-10-01"},
    ], invoices=[
        {"invoice_id": "INV-00001", "deal_id": "D-0001", "status": "paid", "attempt_count": "1",
         "issue_date": "2026-10-02", "due_date": "2026-11-01"},
    ], settlements=[
        {"settled_amount": "1200.00"},
        {"settlement_id": "STL-00002", "invoice_id": "", "settled_amount": "300.00"},
    ])
    k = run(folder)["kpis"]["EUR"]
    assert k["contracted_arr"] == "18000.00"          # 1000 x 12 + 500 x 12
    assert k["billed_arr"] == "12000.00"              # only D-0001 billed, monthly x 12
    assert k["arr_gap"] == "6000.00"
    assert k["collected_cash"] == "1200.00"
    assert k["net_collection_rate_pct"] == "100.00"
    assert k["revenue_leakage_at_risk"] == "6000.00"  # R1 on the unbilled annual deal
    assert k["unapplied_cash_amount"] == "300.00" and k["unapplied_cash_count"] == 1
    assert run(folder)["kpis"]["GBP"]["net_collection_rate_pct"] is None


def test_engine_source_never_uses_float_or_reads_ground_truth():
    for path in (ROOT / "engine").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "float(" not in text, path
        assert "expected_findings" not in text, path


def test_engine_opens_inputs_read_only(monkeypatch):
    seen = []
    original = Path.open

    def spy(self, mode="r", *args, **kwargs):
        if self.suffix == ".csv":
            seen.append(mode)
        return original(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", spy)
    build(SAMPLE, AS_OF)
    assert seen and set(seen) <= {"r", "rb"}


def test_amounts_are_two_decimal_strings():
    for f in build(SAMPLE, AS_OF)["findings"]:
        assert Decimal(f["amount_at_risk"]).as_tuple().exponent == -2
