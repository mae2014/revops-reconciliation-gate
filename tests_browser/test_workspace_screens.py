"""Workspace screens, batch 1 (G01-P03): exposure (UI-22, UI-23), control library and detail (UI-19, UI-20),
data sources and quality (UI-08, UI-13, UI-14) and integrity verification (UI-31), tested in a real browser.

Every figure these screens show must be the engine's own (run.json), never one the viewer computed; every screen
has an address; every population opened from a headline can be left back to that headline
(docs/frontend/screen-map.md, docs/frontend/navigation-map.md).
"""

# ruff: noqa: S101  # pytest assertions; pyproject.toml (shared, not edited here) exempts only tests/*.py
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from helpers import DEMO, EXPOSURE_KPI, import_file, unfold, write

from tools.serve_ui import UI

RULES = list(DEMO["summary"]["by_rule"])
MULTI_EXPOSURE = ("R2_CONTRACT_INVOICE_MISMATCH", "R5_INVOICE_CASH_GAP", "R6_FX_RATE_DISCREPANCY")

SCREENS = [
    "overview",
    "report",
    "benchmark/method",
    "source/crm_deals.csv?line=33&key=D-1032",
    "data/a0",
    "exposure",
    "exposure/collections",
    "exceptions",
    "queue",
    "controls",
    "controls/R2_CONTRACT_INVOICE_MISMATCH",
    "data",
    "integrity",
    "audit",
    "benchmark",
]


def go(page: Any, base_url: str, route: str, lang: str = "en") -> None:
    page.goto(f"{base_url}?lang={lang}#/{route}")
    page.wait_for_selector(".head h2")
    page.wait_for_function("() => document.getElementById('run-card') && !document.getElementById('run-card').hidden")


def text(page: Any, selector: str) -> str:
    return " ".join(page.locator(selector).all_inner_texts())


def money_en(v: str, ccy: str) -> str:
    i, d = v.split(".")
    return f"{int(i):,}.{d} {ccy}"


# ------------------------------------------------------------------------------------------ every screen
@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("width", [1440, 390, 320])
def test_every_screen_draws_without_error_or_horizontal_scroll(page: Any, base_url: str, lang: str, width: int) -> None:
    page.set_viewport_size({"width": width, "height": 900})
    for route in SCREENS:
        go(page, base_url, route, lang)
        page.evaluate("document.fonts.ready")
        assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0, route
        if width <= 390:
            assert page.locator("#crumbs").evaluate("""n =>
                n.getBoundingClientRect().bottom <= document.querySelector('.seg').getBoundingClientRect().top
                && n.querySelector('b').clientWidth > 0
            """), route
        assert page.evaluate("document.documentElement.lang") == lang
    assert not page.errors, page.errors


def test_every_view_in_the_menu_has_its_own_address(page: Any, base_url: str) -> None:
    go(page, base_url, "overview")
    for view in page.eval_on_selector_all("[data-view]", "ns => ns.map(n => n.dataset.view)"):
        page.click(f"[data-view={view}]")
        assert page.evaluate("location.hash").startswith(f"#/{view}"), view
        assert page.get_attribute(f"[data-view={view}]", "aria-current") == "page"
    assert not page.errors, page.errors


def test_an_unknown_address_falls_back_without_error(page: Any, base_url: str) -> None:
    for route, title in (("controls/R99_NOPE", "Control library"), ("exposure/nope", "Exposure"), ("nope", "Overview")):
        go(page, base_url, route)
        assert page.inner_text(".head h2") == title, route
    go(page, base_url, "exceptions?rule=R99&owner=Nobody&severity=High")
    assert page.inner_text(".reg-c") == f"{DEMO['summary']['by_severity']['High']} of {len(DEMO['findings'])} findings"
    assert not page.errors, page.errors


# ------------------------------------------------------------------------------------------ UI-22, UI-23
def test_exposure_figures_are_the_engine_figures_and_never_added_together(page: Any, base_url: str) -> None:
    go(page, base_url, "exposure")
    body = text(page, "main")
    for e, v in DEMO["summary"]["at_risk_eur_by_exposure"].items():
        assert money_en(v, "EUR") in body, e
    assert "Not additive" in body
    go(page, base_url, "exposure/collections")
    assert money_en(DEMO["summary"]["at_risk_eur_by_exposure"]["collections"], "EUR") in text(page, ".tiles")
    table = text(page, "main")
    for ccy in ("EUR", "USD", "GBP"):
        assert money_en(DEMO["kpis"]["by_currency"][ccy][EXPOSURE_KPI["collections"]], ccy) in table, ccy


def test_exposure_population_opens_filtered_and_returns(page: Any, base_url: str) -> None:
    n = sum(1 for f in DEMO["findings"] if f["exposure"] == "revenue_leakage")
    go(page, base_url, "exposure/revenue_leakage")
    page.click(f"text=Open the {n} findings")
    assert page.inner_text(".reg-c") == f"{n} of {len(DEMO['findings'])} findings"
    page.click("text=Back to Revenue leakage to verify")
    assert page.evaluate("location.hash") == "#/exposure/revenue_leakage"
    page.go_back()
    page.wait_for_selector(".reg-c")
    assert page.inner_text(".reg-c") == f"{n} of {len(DEMO['findings'])} findings"
    assert not page.errors, page.errors


# ------------------------------------------------------------------------------------------ UI-19, UI-20
def test_control_library_lists_the_nine_controls_with_the_engine_counts(page: Any, base_url: str) -> None:
    go(page, base_url, "controls")
    rows = page.locator("main tbody tr")
    assert rows.count() == 9
    for i, r in enumerate(RULES):
        row = rows.nth(i).inner_text()
        assert r[:2] in row
        assert f"Findings {DEMO['summary']['by_rule'][r]}" in row
        if r in MULTI_EXPOSURE:  # batch 3: an amount across exposures of opposite meaning is never shown
            assert "Several exposures" in row
            assert money_en(DEMO["summary"]["at_risk_eur_by_rule"][r], "EUR") not in row
        else:
            assert money_en(DEMO["summary"]["at_risk_eur_by_rule"][r], "EUR") in row


def test_control_detail_shows_the_thresholds_of_this_run_and_opens_its_findings(page: Any, base_url: str) -> None:
    go(page, base_url, "controls")
    page.locator("main tbody tr").nth(3).locator(".row-btn").focus()  # F3 G-10: the row's real button
    page.keyboard.press("Enter")  # keyboard reaches a control as well as the pointer
    assert page.evaluate("location.hash") == "#/controls/R4_FAILED_PAYMENT_DUNNING"
    assert "the critical number of payment attempts" in text(page, "main").lower()  # said in words
    unfold(page)
    body = text(page, "main")
    for key in ("dunning_critical_attempts", "dunning_critical_days_past_due"):
        assert key in body, key
        assert DEMO["policy"][key] in body, key
    n = DEMO["summary"]["by_rule"]["R4_FAILED_PAYMENT_DUNNING"]
    page.click(f"text=Open the {n} findings")
    assert page.inner_text(".reg-c") == f"{n} of {len(DEMO['findings'])} findings"
    page.click("text=Back to R4 · Failed or past-due payment")
    assert page.evaluate("location.hash") == "#/controls/R4_FAILED_PAYMENT_DUNNING"
    assert not page.errors, page.errors


def test_a_finding_links_to_its_control_and_exposure(page: Any, base_url: str) -> None:
    f = DEMO["findings"][0]
    go(page, base_url, "exceptions")
    page.click("text=R1 · Control library")
    assert page.evaluate("location.hash") == f"#/controls/{f['rule_id']}"
    page.go_back()
    page.wait_for_selector(".reg-c")
    page.click("text=Revenue leakage to verify · Exposure")
    assert page.evaluate("location.hash") == f"#/exposure/{f['exposure']}"


# ------------------------------------------------------------------------------------------ blocked report
def blocked_report() -> dict[str, Any]:
    return {
        "schema_version": "2.0",
        "tool": DEMO["tool"],
        "engine_version": DEMO["engine_version"],
        "as_of_date": "2026-11-30",
        "status": "blocked",
        "banner": DEMO["banner"],
        "disclaimer": DEMO["disclaimer"],
        "data_checks": {
            "files_checked": 5,
            "files_passed": 4,
            "label": "Data checks: 4 of 5 passed",
            "anomalies": [
                {
                    "file": "billing_invoices.csv",
                    "row": 3,
                    "column": "billing_period_start",
                    "value": "12,5x",
                    "expected": "a date in YYYY-MM-DD format",
                },
                {
                    "file": "billing_invoices.csv",
                    "row": 9,
                    "column": "currency",
                    "value": "EURO",
                    "expected": "one of EUR, USD, GBP",
                },
            ],
        },
        "findings": [],
        "audit_trail": DEMO["audit_trail"],
        "row_counts": DEMO["row_counts"],
    }


def test_a_blocked_report_never_shows_a_control_as_run(page: Any, base_url: str, tmp_path: Path) -> None:
    go(page, base_url, "controls")
    import_file(page, write(tmp_path, "blocked.json", blocked_report()))
    page.wait_for_selector("text=Local file · in memory only")
    assert page.locator("main tbody tr").count() == 9
    assert page.locator("main tbody tr", has_text="Not run").count() == 9
    assert "Findings" not in text(page, "main tbody")
    page.click("[data-view=data]")
    assert "Blocked: 2 validation errors" in text(page, "main")
    assert "2 anomalies" in text(page, "main tbody")
    page.click("[data-view=exposure]")
    assert "The data checks blocked this run" in text(page, "main")
    assert not page.errors, page.errors


# ------------------------------------------------------------------------------------------ UI-31
def test_demo_fingerprints_match_the_engine(page: Any, base_url: str) -> None:
    go(page, base_url, "integrity")
    unfold(page)
    body = text(page, "main")
    assert hashlib.sha256((UI / "sample_run.json").read_bytes()).hexdigest() in body
    assert DEMO["audit_trail"]["report_body_sha256"] in body
    assert page.locator("main .tag", has_text="Matches").count() == 2
    assert "Does not match" not in body


def test_a_local_report_is_checked_against_its_sidecar(page: Any, base_url: str, tmp_path: Path) -> None:
    raw = (UI / "sample_run.json").read_bytes()
    go(page, base_url, "integrity")
    import_file(page, write(tmp_path, "run.json", raw.decode("utf-8")))
    page.wait_for_selector("text=Load run.json.sha256")
    page.set_input_files(
        "main input[type=file]",
        str(write(tmp_path, "run.json.sha256", f"{hashlib.sha256(raw).hexdigest()}  run.json\n")),
    )
    page.wait_for_function(
        "() => [...document.querySelectorAll('main .tag')].filter(n => n.textContent === 'Matches').length === 2"
    )
    assert page.locator("main .tag", has_text="Matches").count() == 2
    page.set_input_files("main input[type=file]", str(write(tmp_path, "other.sha256", "0" * 64 + "  run.json\n")))
    page.wait_for_selector("main .tag:has-text('Does not match')")
    page.set_input_files("main input[type=file]", str(write(tmp_path, "bad.sha256", "not a checksum")))
    page.wait_for_selector("main [role=alert]")
    assert not page.errors, page.errors


def test_an_edited_report_breaks_the_seal(page: Any, base_url: str, tmp_path: Path) -> None:
    doc = copy.deepcopy(DEMO)
    doc["disclaimer"]["en"] = doc["disclaimer"]["en"] + " Edited."
    go(page, base_url, "integrity")
    import_file(page, write(tmp_path, "edited.json", json.dumps(doc, indent=2, ensure_ascii=False) + "\n"))
    page.wait_for_selector("text=Load run.json.sha256")
    assert page.locator("main .tag", has_text="Does not match").count() == 1
    assert "the body was changed after the engine sealed it" in text(page, "main")


def test_identification_never_claims_provenance(page: Any, base_url: str, tmp_path: Path) -> None:
    """UI-31 (atlas) and F2: identification comes from the loading path; authenticity is never asserted."""
    go(page, base_url, "integrity")
    body = text(page, "main")
    assert "Synthetic demonstration data" in body
    assert "Source authenticity not verified" in body
    assert "Not available: the engine does not sign its reports" in body
    import_file(page, write(tmp_path, "run.json", (UI / "sample_run.json").read_text(encoding="utf-8")))
    page.wait_for_selector("text=Load run.json.sha256")
    body = text(page, "main")
    assert "Local report — source authenticity not independently verified" in body
    assert "Not performed" in body
    assert "verified source" not in body.lower().replace("not verified", "")
    assert not page.errors, page.errors
