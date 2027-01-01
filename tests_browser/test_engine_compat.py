"""F1 compatibility: the viewer accepts what the engine really emits, and refuses what it never emits.

Every report here comes from `python -m engine.cli` (tests_browser/engine_reports.py), edited afterwards only
to prove a refusal. Refusals are checked for their category (structure or financial consistency) and for not
echoing an imported value at length. Acceptance proves the report is whole and consistent, nothing about where
its data came from (docs/viewer-acceptance.md §8).
"""

# ruff: noqa: S101  # pytest assertions; pyproject.toml (shared, not edited here) exempts only tests/*.py
from __future__ import annotations

import copy
import re
import time
from pathlib import Path
from typing import Any

import pytest
from engine_reports import build_all
from helpers import DEMO, active, import_file, open_viewer, other_date, rebalance, write

NNBSP, MINUS, LINE_SEP = "\u202f", "\u2212", "\u2028"


@pytest.fixture(scope="module")
def reports(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict[str, Any]]:
    return build_all(tmp_path_factory.mktemp("engine"))


def accept(page: Any, tmp_path: Path, doc: dict[str, Any], as_of: str = "2026-10-31") -> None:
    """Import `doc` under a distinct as_of date and wait until it is the active report."""
    import_file(page, write(tmp_path, "r.json", other_date(doc, as_of)))
    y, m, d = as_of.split("-")
    page.locator("#run-title", has_text=re.compile(f"{as_of}|{d}/{m}/{y}")).wait_for()


def refused(page: Any, tmp_path: Path, doc: Any) -> str:
    before = active(page)
    import_file(page, write(tmp_path, "r.json", doc))
    page.wait_for_selector("[role=alert]")
    after = active(page)
    assert after["title"] == before["title"]
    assert after["source"] == before["source"]
    return str(after["alert"])


# ------------------------------------------------------------------------------- what the engine emits
def test_engine_report_with_zero_findings_is_accepted(page: Any, base_url: str, tmp_path: Path, reports: Any) -> None:
    doc = reports["zero_findings"]
    assert doc["findings"] == []
    assert set(doc["summary"]["at_risk_eur_by_exposure"].values()) == {"0"}  # the legacy zero form
    open_viewer(page, base_url)
    accept(page, tmp_path, doc)
    assert not page.errors, page.errors
    page.click('[data-view="exceptions"]')
    page.click('[data-view="overview"]')
    assert not page.errors, page.errors


def test_engine_report_with_one_exposure_and_unused_categories_is_accepted(
    page: Any, base_url: str, tmp_path: Path, reports: Any
) -> None:
    doc = reports["one_exposure"]
    assert {f["exposure"] for f in doc["findings"]} == {"revenue_leakage"}
    assert "0" in doc["summary"]["at_risk_eur_by_rule"].values()
    open_viewer(page, base_url)
    accept(page, tmp_path, doc)
    assert not page.errors, page.errors


def test_engine_report_with_signed_kpis_is_accepted(page: Any, base_url: str, tmp_path: Path, reports: Any) -> None:
    doc = reports["signed_kpis"]
    k = doc["kpis"]["consolidated_eur"]
    assert k["arr_gap"].startswith("-")
    assert k["collection_gap_to_date"].startswith("-")
    open_viewer(page, base_url)
    accept(page, tmp_path, doc)
    assert "-1,800.00" in page.inner_text("main").replace(NNBSP, " ").replace(MINUS, "-")
    assert not page.errors, page.errors


def test_engine_blocked_report_is_accepted(page: Any, base_url: str, tmp_path: Path, reports: Any) -> None:
    doc = reports["blocked"]
    assert doc["status"] == "blocked"
    open_viewer(page, base_url)
    accept(page, tmp_path, doc)
    page.wait_for_selector("text=billing_period_start")
    assert not page.errors, page.errors


# ------------------------------------------------------------------------------- invalid money
@pytest.mark.parametrize("value", ["0.0", "00", "-0", "0.000", "0,00", "1e2", " 0", "0 "])
def test_malformed_aggregate_is_refused(page: Any, base_url: str, tmp_path: Path, reports: Any, value: str) -> None:
    doc = copy.deepcopy(reports["zero_findings"])
    doc["summary"]["at_risk_eur_by_exposure"]["collections"] = value
    open_viewer(page, base_url)
    assert "structure" in refused(page, tmp_path, doc)


def test_legacy_zero_is_refused_where_findings_exist(page: Any, base_url: str, tmp_path: Path, reports: Any) -> None:
    doc = copy.deepcopy(reports["one_exposure"])
    doc["summary"]["at_risk_eur_by_exposure"]["revenue_leakage"] = "0"
    open_viewer(page, base_url)
    alert = refused(page, tmp_path, doc)
    assert "financial consistency" in alert
    assert "but findings exist" in alert  # the legacy form is named, not just a total that does not add up


def test_malformed_kpi_is_refused(page: Any, base_url: str, tmp_path: Path, reports: Any) -> None:
    doc = copy.deepcopy(reports["signed_kpis"])
    doc["kpis"]["by_currency"]["EUR"]["arr_gap"] = "-1800"
    open_viewer(page, base_url)
    assert "structure" in refused(page, tmp_path, doc)


# ------------------------------------------------------------------------------- contradictory data checks
def test_ok_report_with_an_anomaly_is_refused(page: Any, base_url: str, tmp_path: Path, reports: Any) -> None:
    doc = copy.deepcopy(reports["zero_findings"])
    doc["data_checks"]["anomalies"] = copy.deepcopy(reports["blocked"]["data_checks"]["anomalies"])
    doc["data_checks"]["files_passed"] = doc["data_checks"]["files_checked"] - 1
    open_viewer(page, base_url)
    assert "structure" in refused(page, tmp_path, doc)


def test_blocked_report_without_anomaly_is_refused(page: Any, base_url: str, tmp_path: Path, reports: Any) -> None:
    doc = copy.deepcopy(reports["blocked"])
    doc["data_checks"]["anomalies"] = []
    doc["data_checks"]["files_passed"] = doc["data_checks"]["files_checked"]
    open_viewer(page, base_url)
    refused(page, tmp_path, doc)


def test_files_passed_that_contradicts_the_anomalies_is_refused(
    page: Any, base_url: str, tmp_path: Path, reports: Any
) -> None:
    doc = copy.deepcopy(reports["blocked"])
    doc["data_checks"]["files_passed"] = doc["data_checks"]["files_checked"]
    open_viewer(page, base_url)
    refused(page, tmp_path, doc)


# ------------------------------------------------------------------------------- missing material evidence
@pytest.mark.parametrize(
    ("field", "value"),
    [("sources", []), ("compared", {}), ("sources", [{"file": "elsewhere.csv", "key": "X", "line": 2}])],
)
def test_finding_without_material_evidence_is_refused(  # noqa: PLR0917 - pytest fixtures and parameters
    page: Any, base_url: str, tmp_path: Path, reports: Any, field: str, value: Any
) -> None:
    doc = copy.deepcopy(reports["one_exposure"])
    doc["findings"][0]["evidence"][field] = value
    open_viewer(page, base_url)
    assert "structure" in refused(page, tmp_path, doc)


# ------------------------------------------------------------------------------- bounded messages
def test_refusal_does_not_echo_a_long_imported_value(page: Any, base_url: str, tmp_path: Path) -> None:
    doc = copy.deepcopy(DEMO)
    doc["schema_version"] = "9" * 5000 + LINE_SEP + "<script>"
    open_viewer(page, base_url)
    alert = refused(page, tmp_path, doc)
    assert len(alert) < 400, len(alert)
    assert "9" * 60 not in alert
    assert "<script>" not in alert


# ------------------------------------------------------------------------------- limits and their cost
def test_report_at_the_findings_limit_loads_in_bounded_time(page: Any, base_url: str, tmp_path: Path) -> None:
    doc = copy.deepcopy(DEMO)
    doc["findings"] = [copy.deepcopy(DEMO["findings"][i % len(DEMO["findings"])]) for i in range(10_000)]
    for i, f in enumerate(doc["findings"]):
        f["entity_id"] = f"T-{i}"
    doc = other_date(rebalance(doc), "2026-10-31")
    path = write(tmp_path, "limit.json", doc)
    size = path.stat().st_size
    assert size < 16 * 1024 * 1024, size
    open_viewer(page, base_url)
    started = time.monotonic()
    import_file(page, path)
    page.locator("#run-title", has_text="2026-10-31").wait_for(timeout=30_000)
    loaded = time.monotonic() - started
    started = time.monotonic()
    page.click('[data-view="exceptions"]')
    page.wait_for_selector(".ri >> nth=99", state="attached", timeout=30_000)
    register = time.monotonic() - started
    # Drawn a page at a time, counted in full, and the last finding stays reachable from the keyboard.
    assert page.locator(".ri").count() == 100
    assert page.inner_text(".reg-c") == "10,000 of 10,000 findings"
    page.click("text=Show 100 more")
    assert page.locator(".ri").count() == 200
    page.locator(".ri").first.focus()
    page.keyboard.press("End")
    page.wait_for_selector(".ri >> nth=9999", state="attached", timeout=30_000)
    assert page.locator('.ri[aria-selected="true"]').evaluate("n => !n.nextElementSibling")
    print(  # noqa: T201 - timing evidence for the delivery report
        f"10,000 findings, {size / 1048576:.1f} MiB: load {loaded:.2f} s, register {register:.2f} s"
    )
    assert loaded < 15
    assert register < 15
    assert not page.errors, page.errors


def test_blocked_report_at_the_anomalies_limit_loads_in_bounded_time(
    page: Any, base_url: str, tmp_path: Path, reports: Any
) -> None:
    doc = copy.deepcopy(reports["blocked"])
    one = doc["data_checks"]["anomalies"][0]
    doc["data_checks"]["anomalies"] = [dict(one, row=i + 2) for i in range(10_000)]
    open_viewer(page, base_url)
    started = time.monotonic()
    accept(page, tmp_path, doc)
    took = time.monotonic() - started
    print(  # noqa: T201 - timing evidence for the delivery report
        f"10,000 anomalies: load {took:.2f} s"
    )
    assert took < 15
    assert not page.errors, page.errors


# ------------------------------------------------------------------------------- PR #23 review (CodeRabbit)
def _zero_value_report(reports: Any) -> dict[str, Any]:
    """The one-exposure engine report with its single finding priced at 0.00 EUR, rebalanced."""
    doc = copy.deepcopy(reports["one_exposure"])
    f = doc["findings"][0]
    f["amount_at_risk"] = f["amount_at_risk_reporting_eur"] = "0.00"
    doc["summary"]["at_risk_eur_by_exposure"][f["exposure"]] = "0.00"
    doc["summary"]["at_risk_eur_by_rule"][f["rule_id"]] = "0.00"
    for block in [doc["kpis"]["consolidated_eur"], *doc["kpis"]["by_currency"].values()]:
        block["revenue_leakage_at_risk"] = "0.00"
    return doc


@pytest.mark.parametrize("outcome", ["accepted", "refused"])
def test_file_input_is_reset_after_each_import(
    page: Any, base_url: str, tmp_path: Path, reports: Any, outcome: str
) -> None:
    """A browser fires no change event for the same file twice unless the input was emptied."""
    open_viewer(page, base_url)
    if outcome == "accepted":
        accept(page, tmp_path, reports["zero_findings"])
    else:
        refused(page, tmp_path, {"schema_version": "2.0"})
    assert page.eval_on_selector("#file-input", "n => n.value") == ""
    assert page.eval_on_selector("#file-input", "n => n.files.length") == 0


def test_zero_value_category_with_its_aggregates_is_accepted(
    page: Any, base_url: str, tmp_path: Path, reports: Any
) -> None:
    open_viewer(page, base_url)
    accept(page, tmp_path, _zero_value_report(reports))
    assert not page.errors, page.errors


@pytest.mark.parametrize("table", ["at_risk_eur_by_exposure", "at_risk_eur_by_rule"])
def test_missing_aggregate_for_a_populated_category_is_refused(
    page: Any, base_url: str, tmp_path: Path, reports: Any, table: str
) -> None:
    doc = _zero_value_report(reports)
    f = doc["findings"][0]
    del doc["summary"][table][f["exposure"] if table.endswith("exposure") else f["rule_id"]]
    open_viewer(page, base_url)
    assert "financial consistency" in refused(page, tmp_path, doc)


@pytest.mark.parametrize("table", ["at_risk_eur_by_exposure", "at_risk_eur_by_rule"])
def test_missing_aggregate_for_an_empty_category_is_accepted(
    page: Any, base_url: str, tmp_path: Path, reports: Any, table: str
) -> None:
    doc = copy.deepcopy(reports["one_exposure"])
    del doc["summary"][table]["collections" if table.endswith("exposure") else "R8_DUPLICATE_INVOICE"]
    open_viewer(page, base_url)
    accept(page, tmp_path, doc)


def test_refusal_bounds_a_computed_total(page: Any, base_url: str, tmp_path: Path, reports: Any) -> None:
    doc = copy.deepcopy(reports["one_exposure"])
    f = doc["findings"][0]
    f["amount_at_risk"] = f["amount_at_risk_reporting_eur"] = "9" * 5000 + ".00"  # canonical, absurdly long
    open_viewer(page, base_url)
    alert = refused(page, tmp_path, doc)
    assert "financial consistency" in alert
    assert len(alert) < 400, len(alert)
    assert "9" * 60 not in alert


@pytest.mark.parametrize(("lang", "zero"), [("en", "0.00 EUR"), ("fr", "0,00 EUR")])
def test_legacy_zero_is_displayed_with_two_decimals(  # noqa: PLR0917 - pytest fixtures and parameters
    page: Any, base_url: str, tmp_path: Path, reports: Any, lang: str, zero: str
) -> None:
    doc = reports["zero_findings"]
    assert doc["summary"]["at_risk_eur_by_exposure"]["revenue_leakage"] == "0"
    open_viewer(page, base_url, lang)
    accept(page, tmp_path, doc)
    text = page.inner_text("main").replace(NNBSP, " ")
    assert "undefined" not in text
    assert page.inner_text(".stats .v >> nth=0").replace("\n", "") == zero
    assert page.inner_text(".decide h3").startswith(zero)
    cells = page.locator(".card:has(th[colspan='2']) tbody tr td:last-child").all_inner_texts()
    assert len(cells) == 6, cells
    assert all(c.replace("\n", "") == zero for c in cells), cells


def test_refusal_bounds_a_computed_rule_total(page: Any, base_url: str, tmp_path: Path, reports: Any) -> None:
    """Exposure totals agree; only the rule total disagrees, so the rule message is the one shown."""
    doc = copy.deepcopy(reports["one_exposure"])
    f = doc["findings"][0]
    huge = "9" * 5000 + ".00"
    f["amount_at_risk"] = f["amount_at_risk_reporting_eur"] = huge
    doc["summary"]["at_risk_eur_by_exposure"][f["exposure"]] = huge
    open_viewer(page, base_url)
    alert = refused(page, tmp_path, doc)
    assert "at_risk_eur_by_rule" in alert
    assert len(alert) < 400, len(alert)
    assert "9" * 60 not in alert
