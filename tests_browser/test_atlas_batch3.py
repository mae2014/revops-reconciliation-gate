"""G01-P03 batch 3: the supported atlas screens left after batches 1 and 2, tested in a real browser.

UI-30 source record, UI-37 report preview, UI-50 anomaly detail, UI-68 declared metadata, UI-20 limits,
UI-22 share scale, ETAT-02 loading, ETAT-07 no finding; and no combined amount for a rule that produces several
exposures. Every figure shown must be the engine's own text; nothing is stored or sent.
"""

# ruff: noqa: S101  # pytest assertions; pyproject.toml (shared, not edited here) exempts only tests/*.py
from __future__ import annotations

import copy
import csv
import hashlib
import io
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from helpers import DEMO, import_file, open_viewer, rebalance, unfold, write
from test_workspace_screens import blocked_report, go, money_en, text

ROOT = Path(__file__).resolve().parents[1]
MULTI = ("R2_CONTRACT_INVOICE_MISMATCH", "R5_INVOICE_CASH_GAP", "R6_FX_RATE_DISCREPANCY")


def cited() -> tuple[dict[str, Any], dict[str, Any]]:
    f = next(f for f in DEMO["findings"] if f["evidence"]["sources"][0]["file"] == "crm_deals.csv")
    return f, f["evidence"]["sources"][0]


def source_route(src: dict[str, Any]) -> str:
    return f"source/{src['file']}?line={src['line']}&key={src['key']}"


# ------------------------------------------------------------------------------ UI-37 report preview
def test_report_preview_shows_each_exposure_and_no_combined_total(page: Any, base_url: str) -> None:
    go(page, base_url, "report")
    body = text(page, "main")
    by_exp = DEMO["summary"]["at_risk_eur_by_exposure"]
    for v in by_exp.values():
        assert money_en(v, "EUR").replace(" EUR", "") in body, v
    total = sum(Decimal(v) for v in by_exp.values())
    assert money_en(f"{total:.2f}", "EUR").replace(" EUR", "") not in body, "the preview adds exposures together"
    assert "Not additive" in body
    assert page.get_by_role("button", name="Print").count() == 1
    assert not page.errors, page.errors


def test_no_combined_amount_for_a_rule_with_several_exposures(page: Any, base_url: str) -> None:
    """R2, R5, R6 mix exposures of opposite meaning: their engine total by rule is never shown."""
    for route in ["report", "controls", *(f"controls/{r}" for r in MULTI)]:
        go(page, base_url, route)
        body = text(page, "main")
        for r in MULTI:
            v = DEMO["summary"]["at_risk_eur_by_rule"].get(r)
            if v and Decimal(v):
                assert money_en(v, "EUR").replace(" EUR", "") not in body, (route, r)
    go(page, base_url, "controls/R4_FAILED_PAYMENT_DUNNING")
    r4 = DEMO["summary"]["at_risk_eur_by_rule"]["R4_FAILED_PAYMENT_DUNNING"]
    assert money_en(r4, "EUR").replace(" EUR", "") in text(page, "main"), "a single-exposure rule keeps its total"


def test_print_hides_the_chrome(page: Any, base_url: str) -> None:
    go(page, base_url, "report")
    page.emulate_media(media="print")
    assert page.evaluate("getComputedStyle(document.querySelector('.side')).display") == "none"
    assert page.evaluate("getComputedStyle(document.querySelector('.head-a')).display") == "none"
    assert page.locator(".tbl").first.is_visible()


# ------------------------------------------------------------------------------ UI-30 source record
def test_evidence_row_opens_its_source_record_and_comes_back(page: Any, base_url: str) -> None:
    f, src = cited()
    page.goto(f"{base_url}#/exceptions?sel={f.get('id') or f['entity_id'] + f['rule_id']}")
    page.wait_for_selector(".reg-d .chain")
    page.locator(".reg-d .chain .link").first.get_by_role("button", name="Open the record").click()
    page.wait_for_selector(".head h2:has-text('Source record')")
    assert f"line={src['line']}" in page.evaluate("location.hash")
    body = text(page, "main")
    assert src["file"] in body
    assert str(src["line"]) in body
    assert DEMO["audit_trail"]["inputs"][src["file"]] in body
    assert "Not loaded" in body
    page.get_by_role("button", name="Back to Exceptions register").click()
    page.wait_for_selector(".reg-d .chain")
    assert page.locator(".ri[aria-selected=true]").count() == 1


def test_row_shown_only_from_the_file_the_engine_read(page: Any, base_url: str, tmp_path: Path) -> None:
    _, src = cited()
    go(page, base_url, source_route(src))
    page.set_input_files("[data-fk=srcfile]", str(ROOT / "sample_data" / src["file"]))
    page.wait_for_selector("text=SHA-256 matches")
    row = page.locator(".row-content").inner_text()
    assert src["key"] in row
    assert "deal_id" in row
    altered = tmp_path / src["file"]
    altered.write_bytes((ROOT / "sample_data" / src["file"]).read_bytes() + b"\n")
    page.set_input_files("[data-fk=srcfile]", str(altered))
    page.wait_for_selector("text=its SHA-256 differs")
    assert page.locator(".row-content").count() == 0
    assert not page.errors, page.errors


def test_citation_and_file_must_agree_on_the_key(page: Any, base_url: str) -> None:
    _, src = cited()
    go(page, base_url, f"source/{src['file']}?line={src['line'] + 1}&key={src['key']}")
    page.set_input_files("[data-fk=srcfile]", str(ROOT / "sample_data" / src["file"]))
    page.wait_for_selector("[role=alert]")
    assert "the citation and the file disagree" in page.locator("[role=alert]").inner_text()
    assert page.locator(".row-content").count() == 0


def test_line_numbers_follow_the_engine_csv_reader(page: Any, base_url: str, tmp_path: Path) -> None:
    """A quoted field spanning two lines: each record is found on the line Python's csv.reader reports."""
    sample = 'deal_id,note\r\nA,"one\ntwo"\r\nB,plain\n'
    reader = csv.reader(io.StringIO(sample, newline=""))
    lines = {row[0]: reader.line_num for row in reader}
    assert lines == {"deal_id": 1, "A": 3, "B": 4}
    crafted = tmp_path / "crm_deals.csv"
    crafted.write_bytes(sample.encode("utf-8"))
    doc = copy.deepcopy(DEMO)
    doc["audit_trail"]["inputs"]["crm_deals.csv"] = hashlib.sha256(crafted.read_bytes()).hexdigest()
    open_viewer(page, base_url)
    import_file(page, write(tmp_path, "run.json", doc))
    page.wait_for_function("() => document.body.innerText.includes('Local report')")
    for key, cells in (("A", "one"), ("B", "plain")):
        page.evaluate(f"location.hash = '#/source/crm_deals.csv?line={lines[key]}&key={key}'")
        page.wait_for_selector("[data-fk=srcfile]")
        page.set_input_files("[data-fk=srcfile]", str(crafted))
        page.wait_for_selector(".row-content")
        assert cells in page.locator(".row-content").inner_text(), key


def test_unknown_file_or_line_is_refused(page: Any, base_url: str) -> None:
    go(page, base_url, "source/secrets.csv?line=1")
    assert "This report cites no such file." in text(page, "main")
    go(page, base_url, "source/crm_deals.csv?line=x")
    assert "This report cites no such file." in text(page, "main")


# ------------------------------------------------------------------------------ UI-50 anomaly detail
def test_anomaly_detail_and_its_row(page: Any, base_url: str, tmp_path: Path) -> None:
    open_viewer(page, base_url)
    import_file(page, write(tmp_path, "blocked.json", blocked_report()))
    page.wait_for_function("() => document.body.innerText.includes('Local report')")
    page.evaluate("location.hash = '#/data'")
    page.wait_for_selector("text=Validation errors")
    page.locator(".tbl tbody tr.go .row-btn").last.click()
    page.wait_for_selector(".head h2:has-text('Validation anomaly')")
    a = blocked_report()["data_checks"]["anomalies"][-1]
    body = text(page, "main")
    for v in (a["file"], a["column"], a["value"], a["expected"]):
        assert str(v) in body, v
    assert "no control ran" in body
    page.get_by_role("button", name="Open the row").click()
    page.wait_for_selector(".head h2:has-text('Source record')")
    assert a["expected"] in text(page, "main")
    page.get_by_role("button", name="Back to Validation anomaly").click()
    page.wait_for_selector(".head h2:has-text('Validation anomaly')")
    assert not page.errors, page.errors


# ------------------------------------------------------------------------------ UI-68, UI-20, UI-22
def test_declared_metadata_is_labelled_as_a_declaration(page: Any, base_url: str) -> None:
    go(page, base_url, "integrity")
    assert DEMO["schema_version"] + " · " not in text(page, "main")
    unfold(page)
    body = text(page, "main")
    assert "Declared in the file" in body
    assert "not a certificate" in body
    for v in (DEMO["schema_version"], DEMO["engine_version"], DEMO["kpis"]["reporting_currency"]):
        assert v in body, v


def test_control_limits_are_sourced(page: Any, base_url: str) -> None:
    go(page, base_url, "controls/R9_BILLING_GAP")
    body = text(page, "main")
    assert "Listed by this report" in body
    assert "In the control specification" in body
    assert "calendar month" in body
    unfold(page)
    assert "contracts/README.md" in text(page, "main")
    go(page, base_url, "controls/R3_UNAUTHORIZED_DISCOUNT")
    assert "names no limit specific to this control" in text(page, "main")


def test_exposure_list_shows_the_share_of_findings(page: Any, base_url: str) -> None:
    go(page, base_url, "exposure")
    assert "Share of findings" in text(page, "main")
    assert page.locator("main .ticks").count() == 6


# ------------------------------------------------------------------------------ ETAT-02 loading, ETAT-07 no finding
def test_loading_is_announced_and_the_report_stays(page: Any, base_url: str) -> None:
    open_viewer(page, base_url)
    held: list[Any] = []

    # Playwright 1.63 stores metadata on its handler. A built-in list.append cannot hold it.
    def hold(route: Any) -> None:
        held.append(route)

    page.route("**/sample_run.json", hold)
    with page.expect_request("**/sample_run.json"):
        page.click("#demo-btn")
    page.wait_for_selector("#loading[role=status]", state="visible")
    assert "stays until the new one is validated" in page.locator(".loading").inner_text()
    assert page.locator(".decide").count() == 1, "the report on screen was dropped while loading"
    held[0].continue_()
    page.wait_for_selector("#loading", state="hidden")
    page.unroute("**/sample_run.json")
    assert not page.errors, page.errors


def test_a_valid_report_with_no_finding(page: Any, base_url: str, tmp_path: Path) -> None:
    doc = copy.deepcopy(DEMO)
    doc["findings"] = []
    rebalance(doc)
    open_viewer(page, base_url)
    import_file(page, write(tmp_path, "none.json", doc))
    page.wait_for_function("() => document.body.innerText.includes('Local report')")
    for view in ("overview", "exposure", "exceptions", "queue", "controls", "report"):
        page.evaluate(f"location.hash = '#/{view}'")
        page.wait_for_timeout(150)
        assert page.locator("[role=alert]").count() == 0, view
    page.evaluate("location.hash = '#/exceptions'")
    page.wait_for_timeout(150)
    assert "has no finding" in text(page, "main")
    assert page.locator("#attn").is_hidden()
    assert not page.errors, page.errors


# ------------------------------------------------------------------------------ UI-82 benchmark method
def test_benchmark_method_is_read_from_the_published_results(page: Any, base_url: str) -> None:
    go(page, base_url, "benchmark")
    page.get_by_role("button", name="How it is measured").click()
    page.wait_for_selector(".head h2:has-text('How the benchmark is measured')")
    assert page.evaluate("location.hash") == "#/benchmark/method"
    blind = json.loads((ROOT / "ui" / "benchmark_blind.json").read_text(encoding="utf-8"))
    body = text(page, "main")
    assert f"As of {blind['as_of_date']}" in body
    assert f"Decoys {blind['decoys']['count']}" in body
    assert f"Expected findings {blind['recall']['expected']}" in body
    assert "At least 95 %" in body
    assert "not an exposure figure" in body
    assert "does not show coverage of real-world leakage" in body
    page.get_by_role("button", name="Back to Benchmark").click()
    page.wait_for_selector(".head h2:has-text('Benchmark')")
    go(page, base_url, "benchmark/method", "fr")
    assert "Ce que le résultat n'établit pas" in text(page, "main")
    assert not page.errors, page.errors
