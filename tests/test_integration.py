"""End-to-end: ground truth on sample_data, blind benchmark, determinism, output contract."""

from __future__ import annotations

import csv
import json
from decimal import Decimal
from pathlib import Path

from engine.benchmark import score
from engine.cli import main
from engine.report import build

from .conftest import AS_OF, ROOT, SAMPLE, make_dataset, run, sample_manifest

BLIND = ROOT / "blind_test_data"


def _expected(folder: Path) -> set[tuple]:
    with (folder / "expected_findings.csv").open(encoding="utf-8") as f:
        return {
            (
                r["rule_id"],
                r["entity_id"],
                r["expected_severity"],
                r["owner"],
                r["amount_at_risk"],
                r["currency"],
                r["amount_at_risk_reporting_eur"],
            )
            for r in csv.DictReader(f)
        }


def _got(doc: dict) -> set[tuple]:
    return {
        (
            f["rule_id"],
            f["entity_id"],
            f["severity"],
            f["owner"],
            f["amount_at_risk"],
            f["currency"],
            f["amount_at_risk_reporting_eur"],
        )
        for f in doc["findings"]
    }


def test_ground_truth_exact_match_on_sample():
    doc = build(SAMPLE, AS_OF)
    assert doc["status"] == "ok"
    expected = _expected(SAMPLE)
    assert len(expected) == sample_manifest()["counts"]["expected_findings"]
    assert _got(doc) - expected == set(), "false positives"
    assert expected - _got(doc) == set(), "missed findings"
    assert len(doc["findings"]) == sample_manifest()["counts"]["expected_findings"]


def test_no_decoy_fires_on_sample():
    decoys = json.loads((SAMPLE / "manifest.json").read_text(encoding="utf-8"))["decoys"]
    assert len(decoys) == len(sample_manifest()["decoys"]) >= 13
    flagged = {k for f in build(SAMPLE, AS_OF)["findings"] for k in (f["deal_id"], f["entity_id"])}
    assert flagged.isdisjoint(decoys)


def test_benchmark_sample_and_blind_pass():
    for folder in (SAMPLE, BLIND):
        n = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["counts"]["expected_findings"]
        s = score(folder)
        assert s["passed"], s
        assert (s["recall"]["found"], s["recall"]["expected"]) == (n, n)
        assert s["precision"]["false_positives"] == 0
        assert s["decoys"]["fired"] == []
        assert s["amount_exact"]["matching"] == n
        assert s["financial"]["abs_gap_eur"] == "0.00"


def test_blind_set_uses_other_thresholds_and_as_of():
    manifest = json.loads((BLIND / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["as_of_date"] == "2027-01-31"
    with (BLIND / "revops_policy.csv").open(encoding="utf-8") as f:
        pol = {r["policy_key"]: r["value"] for r in csv.DictReader(f)}
    with (ROOT / "sample_data" / "revops_policy.csv").open(encoding="utf-8") as f:
        sample = {r["policy_key"]: r["value"] for r in csv.DictReader(f)}
    assert all(pol[k] != sample[k] for k in sample), "every threshold differs from the development set"
    assert len(manifest["decoys"]) >= 20


def test_run_is_byte_identical_across_runs(in_tmp):
    assert main(["--data", "sample_data", "--as-of", "2026-11-30", "--out", "a.json"]) == 0
    assert main(["--data", "sample_data", "--as-of", "2026-11-30", "--out", "b.json"]) == 0
    assert (in_tmp / "a.json").read_bytes() == (in_tmp / "b.json").read_bytes()


def test_run_json_contract():
    doc = build(SAMPLE, AS_OF)
    assert doc["as_of_date"] == "2026-11-30"
    assert doc["data_checks"]["label"] == "Data checks: 5 of 5 passed"
    assert "not a confirmed accounting loss" in doc["disclaimer"]["en"]
    assert "pas une perte comptable" in doc["disclaimer"]["fr"]
    assert doc["banner"].startswith("Synthetic Demo Data")
    assert set(doc["kpis"]["by_currency"]) == {"EUR", "USD", "GBP"}
    assert doc["kpis"]["reporting_currency"] == "EUR"
    manifest = sample_manifest()["expected_findings_by_rule"]
    assert doc["summary"]["by_rule"] == {rule: manifest.get(rule, 0) for rule in doc["summary"]["by_rule"]}
    assert len(doc["summary"]["by_rule"]) == 9
    text = json.dumps(doc)
    json.loads(text, parse_float=lambda s: (_ for _ in ()).throw(AssertionError(f"float {s}")))
    assert str(ROOT) not in text


def test_findings_sorted_by_eur_amount_within_severity():
    f = build(SAMPLE, AS_OF)["findings"]
    order = {"High": 0, "Medium": 1, "Low": 2}
    keys = [
        (order[x["severity"]], -Decimal(x["amount_at_risk_reporting_eur"]), x["rule_id"], x["entity_id"]) for x in f
    ]
    assert keys == sorted(keys)


def test_kpis_on_a_hand_checked_dataset(tmp_path):
    folder = make_dataset(
        tmp_path,
        deals=[
            {"deal_id": "D-0001", "contracted_mrr": "1000.00"},
            {"deal_id": "D-0002", "billing_cycle": "annual", "contracted_mrr": "500.00", "close_date": "2026-10-01"},
            {"deal_id": "D-0003", "currency": "USD", "contracted_mrr": "250.00"},
        ],
        invoices=[
            {
                "invoice_id": "INV-00001",
                "deal_id": "D-0001",
                "status": "paid",
                "attempt_count": "1",
                "issue_date": "2026-10-02",
                "due_date": "2026-11-01",
            },
            {
                "invoice_id": "INV-00003",
                "deal_id": "D-0003",
                "currency": "USD",
                "billed_amount": "250.00",
                "tax_amount": "0.00",
            },
        ],
        settlements=[
            {"settled_amount": "1200.00"},
            {"settlement_id": "STL-00002", "invoice_id": "", "settled_amount": "300.00"},
        ],
    )
    k = run(folder)["kpis"]
    eur, usd, cons = k["by_currency"]["EUR"], k["by_currency"]["USD"], k["consolidated_eur"]
    assert eur["contracted_arr"] == "18000.00"
    assert eur["billed_arr"] == "12000.00"
    assert eur["arr_gap"] == "6000.00"
    assert eur["collected_cash"] == "1200.00"
    assert eur["net_collection_rate_pct"] == "100.00"
    assert eur["revenue_leakage_at_risk"] == "6000.00"  # R1 on the unbilled annual deal
    assert eur["unapplied_cash_amount"] == "300.00"
    assert eur["unapplied_cash_count"] == 1
    assert usd["contracted_arr"] == "3000.00"
    assert usd["net_collection_rate_pct"] is None
    assert cons["contracted_arr"] == "20400.00"  # 18000 + 3000 / 1.25
    assert k["fx_closing_rates"] == {"USD": "1.250000", "GBP": "0.800000"}


def test_engine_source_never_uses_float_and_only_benchmark_reads_labels():
    for path in (ROOT / "engine").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "float(" not in text, path
        if path.name != "benchmark.py":
            assert "expected_findings" not in text, path
            assert "manifest.json" not in text, path


def test_amounts_are_two_decimal_strings():
    for f in build(SAMPLE, AS_OF)["findings"]:
        assert Decimal(f["amount_at_risk"]).as_tuple().exponent == -2
        assert Decimal(f["amount_at_risk_reporting_eur"]).as_tuple().exponent == -2


def test_every_rounding_in_the_engine_is_explicit() -> None:
    """ADR-002: no quantize() may fall back on the context's default rounding mode."""
    for path in (ROOT / "engine").rglob("*.py"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if ".quantize(" in line:
                assert "rounding=ROUND_HALF_UP" in line, f"{path.name}: {line.strip()}"
