"""The benchmark is what produces the published scores: its failure paths must be tested too."""

from __future__ import annotations

import csv
import json
import shutil
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pytest

from engine.benchmark import main, render, score

from .conftest import SAMPLE, edit_csv, sample_manifest

ALL_FILES = [p.name for p in SAMPLE.iterdir() if p.is_file()]


@pytest.fixture
def labelled(tmp_path: Path) -> Path:
    dst = tmp_path / "labelled"
    dst.mkdir()
    for name in ALL_FILES:
        shutil.copy(SAMPLE / name, dst / name)
    return dst


def _rewrite_expected(folder: Path, keep: int, extra: dict[str, str] | None = None) -> None:
    path = folder / "expected_findings.csv"
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        header, rows = list(reader.fieldnames or []), list(reader)
    rows = rows[:keep] + ([extra] if extra else [])
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=header, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def test_perfect_score_passes_and_renders() -> None:
    s = score(SAMPLE)
    assert s["passed"] is True
    text = render(s)
    n = sample_manifest()["counts"]["expected_findings"]
    assert f"Recall      {n} / {n}" in text
    assert "Result      PASS" in text


def test_a_finding_absent_from_labels_is_a_false_positive(labelled: Path) -> None:
    n = sample_manifest()["counts"]["expected_findings"]
    _rewrite_expected(labelled, keep=n - 1)  # drop one label: the engine's finding becomes unexpected
    s = score(labelled)
    assert s["precision"]["false_positives"] == 1
    assert s["passed"] is False
    assert "FALSE POS." in render(s)
    assert "Result      FAIL" in render(s)


def test_a_label_the_engine_does_not_find_is_a_miss(labelled: Path) -> None:
    fake = {
        "rule_id": "R1_UNBILLED_WON",
        "entity_type": "deal",
        "entity_id": "D-0000",
        "expected_severity": "High",
        "owner": "Billing Lead",
        "amount_at_risk": "1.00",
        "currency": "EUR",
        "amount_at_risk_reporting_eur": "1.00",
        "scenario": "planted for the test",
    }
    n = sample_manifest()["counts"]["expected_findings"]
    _rewrite_expected(labelled, keep=n, extra=fake)
    s = score(labelled)
    pct = str((Decimal(n) / Decimal(n + 1) * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    assert s["recall"] == {"found": n, "expected": n + 1, "pct": pct}
    assert s["missed"] == [{"rule_id": "R1_UNBILLED_WON", "entity_id": "D-0000", "scenario": "planted for the test"}]
    assert "MISSED      R1_UNBILLED_WON D-0000" in render(s)
    assert s["financial"]["abs_gap_eur"] == "1.00"


def test_severity_or_amount_disagreement_is_reported(labelled: Path) -> None:
    def tweak(header: list[str], rows: list[dict[str, str]]) -> None:
        rows[0]["amount_at_risk"] = "0.01"

    edit_csv(labelled / "expected_findings.csv", tweak)
    s = score(labelled)
    assert s["amount_exact"]["matching"] == sample_manifest()["counts"]["expected_findings"] - 1
    assert any(d["amount"][0] == "0.01" for d in s["mismatched_details"])
    assert "DETAIL" in render(s)


def test_a_fired_decoy_fails_the_benchmark_even_with_perfect_recall(labelled: Path) -> None:
    manifest = json.loads((labelled / "manifest.json").read_text(encoding="utf-8"))
    flagged = score(labelled)
    some_finding_deal = "D-1031"  # a planted R1 deal, declared here as a decoy
    manifest["decoys"][some_finding_deal] = "declared as decoy for the test"
    (labelled / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    s = score(labelled)
    assert flagged["passed"] is True
    assert s["decoys"]["fired"] == [some_finding_deal]
    assert s["passed"] is False


def test_blocked_dataset_is_reported_not_scored(labelled: Path) -> None:
    edit_csv(labelled / "crm_deals.csv", lambda h, rows: rows[0].update(stage="won"))
    s = score(labelled)
    assert s["status"] == "blocked"
    assert s["passed"] is False
    assert "BLOCKED by validation (1 anomalies)" in render(s)


def test_cli_exit_codes_and_json_output(in_tmp: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--data", "sample_data", "--out", "out/bench.json"]) == 0
    written = json.loads((in_tmp / "out" / "bench.json").read_text(encoding="utf-8"))
    assert written["recall"]["found"] == sample_manifest()["counts"]["expected_findings"]
    assert main(["--data", "../outside"]) == 2
    assert "error: --data" in capsys.readouterr().err
    _rewrite_expected(in_tmp / "sample_data", keep=sample_manifest()["counts"]["expected_findings"] - 4)
    assert main(["--data", "sample_data"]) == 1
