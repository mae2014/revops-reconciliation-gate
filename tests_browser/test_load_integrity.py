"""F1 — financial report loading integrity, tested in a real browser (G-03, G-04, G-05, G-06, G-18, G-21).

The viewer is served with exactly the headers of ui/vercel.json (CSP included) by tools/serve_ui.py.
This suite lives outside tests/ so `make verify` and the README test count are unchanged; it runs with
`python -m pytest tests_browser` once Playwright and a Chromium build are installed. Adding it to CI is
proposed to the workstream that owns the dependency files and workflows (docs/viewer-acceptance.md).
"""

# ruff: noqa: S101  # pytest assertions; pyproject.toml (shared, not edited here) exempts only tests/*.py
from __future__ import annotations

import copy
import json
import threading
from collections import Counter, defaultdict
from collections.abc import Iterator
from decimal import Decimal
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

from tools.serve_ui import UI, Handler  # noqa: E402

DEMO = json.loads((UI / "sample_run.json").read_text(encoding="utf-8"))
EXPOSURE_KPI = {
    "revenue_leakage": "revenue_leakage_at_risk",
    "customer_liability": "customer_liability_at_risk",
    "to_verify": "to_verify_amount",
    "collections": "collections_at_risk",
    "unapplied_cash": "unapplied_cash_amount",
    "duplicate_billing": "billing_integrity_at_risk",
}
COMBINED_TOTAL_FR = "149 355,38"  # the sum of all six exposures: money owed to and by the company


# ---------------------------------------------------------------------------------------------- fixtures
@pytest.fixture(scope="module")
def base_url() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(UI)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()


@pytest.fixture(scope="module")
def browser() -> Iterator[Any]:
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # pragma: no cover - environment without a browser build
            pytest.skip(f"no Chromium build: {exc}")
        yield b
        b.close()


@pytest.fixture
def page(browser: Any) -> Iterator[Any]:
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    pg = context.new_page()
    pg.set_default_timeout(5000)
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.errors = errors
    yield pg
    context.close()


def rebalance(doc: dict[str, Any]) -> dict[str, Any]:
    """Recompute the engine's documented aggregates from the findings (exact Decimal), as the engine does."""
    by_exp: dict[str, Decimal] = defaultdict(Decimal)
    by_rule: dict[str, Decimal] = defaultdict(Decimal)
    for f in doc["findings"]:
        by_exp[f["exposure"]] += Decimal(f["amount_at_risk_reporting_eur"])
        by_rule[f["rule_id"]] += Decimal(f["amount_at_risk_reporting_eur"])
    s = doc["summary"]
    s["findings"] = len(doc["findings"])
    s["by_rule"] = dict(sorted(Counter(f["rule_id"] for f in doc["findings"]).items()))
    s["by_severity"] = dict(Counter(f["severity"] for f in doc["findings"]))
    s["at_risk_eur_by_exposure"] = {e: f"{by_exp[e]:.2f}" for e in EXPOSURE_KPI}
    s["at_risk_eur_by_rule"] = {r: f"{v:.2f}" for r, v in sorted(by_rule.items())}
    for e, kpi in EXPOSURE_KPI.items():
        doc["kpis"]["consolidated_eur"][kpi] = f"{by_exp[e]:.2f}"
    return doc


def write(tmp_path: Path, name: str, doc: Any) -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(doc) if not isinstance(doc, str) else doc, encoding="utf-8")
    return path


def open_viewer(page: Any, base_url: str, lang: str = "en") -> None:
    page.goto(f"{base_url}?lang={lang}")
    page.wait_for_selector(".decide")


def import_file(page: Any, path: Path) -> None:
    page.set_input_files("#file-input", str(path))


def active(page: Any) -> dict[str, Any]:
    return page.evaluate(
        """() => ({
        title: document.getElementById('run-title').textContent,
        card: !document.getElementById('run-card').hidden,
        source: document.getElementById('source-badge').textContent,
        count: (document.querySelector('[data-view=exceptions] .count') || {}).textContent || null,
        alert: [...document.querySelectorAll('[role=alert]')].map(n => n.textContent).join(' | '),
    })"""
    )


def other_date(doc: dict[str, Any], as_of: str) -> dict[str, Any]:
    d = copy.deepcopy(doc)
    d["as_of_date"] = as_of
    return d


DELAY_DEMO = """(() => {
  const real = window.fetch.bind(window);
  window.__releaseDemo = null;
  const gate = new Promise((r) => { window.__releaseDemo = r; });
  window.fetch = (input, init) => {
    const url = String(input && input.url ? input.url : input);
    const res = real(input, init);
    return url.endsWith("sample_run.json") ? gate.then(() => res) : res;
  };
})()"""


def release_demo(page: Any) -> None:
    page.evaluate("window.__releaseDemo()")
    page.wait_for_timeout(800)


# ---------------------------------------------------------------------------------------------- G-03
def test_g03_stale_demo_does_not_overwrite_a_newer_local_import(page: Any, base_url: str, tmp_path: Path) -> None:
    page.add_init_script(DELAY_DEMO)
    page.goto(base_url)
    import_file(page, write(tmp_path, "local.json", other_date(DEMO, "2026-10-31")))
    page.wait_for_function("document.getElementById('run-title').textContent.includes('2026-10-31')")
    release_demo(page)
    state = active(page)
    assert "2026-10-31" in state["title"], state
    assert "local" in state["source"].lower(), state


def test_g03_clear_session_wins_over_a_pending_demo(page: Any, base_url: str) -> None:
    page.add_init_script(DELAY_DEMO)
    page.goto(base_url)
    page.click("#purge-btn")
    release_demo(page)
    assert not active(page)["card"], "a stale demo response restored a cleared session"


def test_g03_demo_reopened_after_clear_is_shown(page: Any, base_url: str) -> None:
    """The newest intent is honoured, not merely the first: clear, then open the demo again."""
    page.add_init_script(DELAY_DEMO)
    page.goto(base_url)
    page.click("#purge-btn")
    page.click("#demo-btn")
    release_demo(page)
    assert active(page)["card"]
    assert "2026-11-30" in active(page)["title"]


def test_g03_repeated_imports_last_one_wins(page: Any, base_url: str, tmp_path: Path) -> None:
    # The first file's read is made slow, so it completes after the second: the second must stay active.
    page.add_init_script(
        """(() => {
        const Real = window.FileReader;
        window.FileReader = class extends Real {
          readAsText(file) {
            if (file && file.name === 'slow.json') {
              const self = this, r = new Real();
              r.onload = () => setTimeout(() => {
                Object.defineProperty(self, 'result', { value: r.result, configurable: true });
                Object.defineProperty(self, 'readyState', { value: 2, configurable: true });
                if (self.onload) self.onload({ target: self });
                self.dispatchEvent(new ProgressEvent('load'));
              }, 700);
              r.readAsText(file);
              return;
            }
            return super.readAsText(file);
          }
        };
    })()"""
    )
    open_viewer(page, base_url)
    import_file(page, write(tmp_path, "slow.json", other_date(DEMO, "2026-09-30")))
    import_file(page, write(tmp_path, "fast.json", other_date(DEMO, "2026-10-31")))
    page.wait_for_timeout(1500)
    assert "2026-10-31" in active(page)["title"], active(page)


def test_g03_cancelled_file_picker_keeps_the_active_report(page: Any, base_url: str) -> None:
    open_viewer(page, base_url)
    before = active(page)
    page.set_input_files("#file-input", [])
    page.wait_for_timeout(300)
    assert active(page) == before


# ---------------------------------------------------------------------------------------------- G-04
def test_g04_malformed_report_is_refused_and_the_last_valid_state_kept(
    page: Any, base_url: str, tmp_path: Path
) -> None:
    open_viewer(page, base_url)
    before = active(page)
    bad = copy.deepcopy(DEMO)
    del bad["findings"][0]["amount_at_risk_reporting_eur"]
    import_file(page, write(tmp_path, "bad.json", bad))
    page.wait_for_selector("[role=alert]")
    after = active(page)
    assert after["title"] == before["title"]
    assert after["count"] == before["count"]
    assert after["source"] == before["source"]
    assert after["alert"], "no accessible refusal message"
    assert not page.errors, page.errors


def test_g04_a_valid_blocked_report_is_accepted(page: Any, base_url: str, tmp_path: Path) -> None:
    blocked = {
        "schema_version": "2.0",
        "tool": "revops-reconciliation-gate",
        "engine_version": "1.1.0",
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
                }
            ],
        },
        "findings": [],
        "audit_trail": DEMO["audit_trail"],
    }
    open_viewer(page, base_url)
    import_file(page, write(tmp_path, "blocked.json", blocked))
    page.wait_for_selector("text=billing_period_start")
    assert not page.errors, page.errors


# ---------------------------------------------------------------------------------------------- G-05
@pytest.mark.parametrize("version", ["3.0", "2", "2.1", "2.0.1", " 2.0"])
def test_g05_unsupported_schema_version_is_refused(page: Any, base_url: str, tmp_path: Path, version: str) -> None:
    open_viewer(page, base_url)
    before = active(page)
    doc = copy.deepcopy(DEMO)
    doc["schema_version"] = version
    import_file(page, write(tmp_path, "v.json", doc))
    page.wait_for_selector("[role=alert]")
    assert active(page)["title"] == before["title"]


def test_g05_a_supported_version_string_alone_is_not_enough(page: Any, base_url: str, tmp_path: Path) -> None:
    open_viewer(page, base_url)
    import_file(page, write(tmp_path, "v.json", {"schema_version": "2.0", "findings": [], "data_checks": {}}))
    page.wait_for_selector("[role=alert]")
    assert "2026-11-30" in active(page)["title"]


# ---------------------------------------------------------------------------------------------- G-06
def test_g06_totals_that_disagree_with_the_findings_are_refused(page: Any, base_url: str, tmp_path: Path) -> None:
    open_viewer(page, base_url)
    doc = copy.deepcopy(DEMO)
    doc["summary"]["at_risk_eur_by_exposure"]["revenue_leakage"] = "104117.75"  # one cent off
    import_file(page, write(tmp_path, "t.json", other_date(doc, "2026-10-31")))
    page.wait_for_selector("[role=alert]")
    assert "2026-11-30" in active(page)["title"]


def test_g06_exposure_kpi_that_disagrees_with_the_summary_is_refused(page: Any, base_url: str, tmp_path: Path) -> None:
    open_viewer(page, base_url)
    doc = copy.deepcopy(DEMO)
    doc["kpis"]["consolidated_eur"]["collections_at_risk"] = "1.00"
    import_file(page, write(tmp_path, "k.json", other_date(doc, "2026-10-31")))
    page.wait_for_selector("[role=alert]")
    assert "2026-11-30" in active(page)["title"]


def test_g06_no_grand_total_across_exposures(page: Any, base_url: str) -> None:
    open_viewer(page, base_url, "fr")
    text = page.inner_text("main").replace("\u202f", " ").replace("\u00a0", " ")
    assert COMBINED_TOTAL_FR not in text, "money owed to and by the company is added into one total"


# ---------------------------------------------------------------------------------------------- G-18
@pytest.mark.parametrize("value", ["abc", "12.5", "1e3", "", "-5.00", "1,000.00", 12.5, None])
def test_g18_malformed_money_is_refused_not_read_as_zero(page: Any, base_url: str, tmp_path: Path, value: Any) -> None:
    open_viewer(page, base_url)
    doc = copy.deepcopy(DEMO)
    doc["findings"][0]["amount_at_risk"] = value
    import_file(page, write(tmp_path, "m.json", other_date(doc, "2026-10-31")))
    page.wait_for_selector("[role=alert]")
    assert "2026-11-30" in active(page)["title"]


def test_g18_largest_items_are_ordered_exactly(page: Any, base_url: str, tmp_path: Path) -> None:
    # Two amounts a cent apart that a binary float cannot tell apart: the larger must come first.
    doc = copy.deepcopy(DEMO)
    doc["findings"][0]["amount_at_risk_reporting_eur"] = "90071992547409.93"
    doc["findings"][1]["amount_at_risk_reporting_eur"] = "90071992547409.94"
    doc = other_date(rebalance(doc), "2026-10-31")
    open_viewer(page, base_url)
    import_file(page, write(tmp_path, "o.json", doc))
    page.wait_for_function("document.getElementById('run-title').textContent.includes('2026-10-31')")
    first = page.inner_text(".decide .item >> nth=0").replace("\u202f", " ")
    assert "90,071,992,547,409.94" in first, first


# ---------------------------------------------------------------------------------------------- G-21
def test_g21_oversized_file_is_refused_before_parsing(page: Any, base_url: str, tmp_path: Path) -> None:
    open_viewer(page, base_url)
    big = tmp_path / "big.json"
    big.write_bytes(b" " * (16 * 1024 * 1024 + 1))
    import_file(page, big)
    page.wait_for_selector("[role=alert]")
    alert = active(page)["alert"].lower()
    assert "16 mib" in alert or "too large" in alert, alert
    assert "invalid json" not in alert


def test_g21_too_many_findings_are_refused(page: Any, base_url: str, tmp_path: Path) -> None:
    doc = copy.deepcopy(DEMO)
    doc["findings"] = [copy.deepcopy(DEMO["findings"][0]) for _ in range(10_001)]
    doc = other_date(rebalance(doc), "2026-10-31")
    open_viewer(page, base_url)
    import_file(page, write(tmp_path, "many.json", doc))
    page.wait_for_selector("[role=alert]")
    assert "2026-11-30" in active(page)["title"]


def test_g04_a_report_that_fails_to_draw_leaves_the_last_valid_state(page: Any, base_url: str, tmp_path: Path) -> None:
    """Defence in depth: even if drawing an accepted report throws, the previous report comes back."""
    page.add_init_script(
        """(() => {
        const real = Element.prototype.replaceChildren;
        window.__breakNextDraw = false;
        Element.prototype.replaceChildren = function (...nodes) {
          if (window.__breakNextDraw && this.id === 'main') {
            window.__breakNextDraw = false;
            throw new Error('draw failed');
          }
          return real.apply(this, nodes);
        };
    })()"""
    )
    open_viewer(page, base_url)
    before = active(page)
    page.evaluate("window.__breakNextDraw = true")
    import_file(page, write(tmp_path, "ok.json", other_date(DEMO, "2026-10-31")))
    page.wait_for_selector("[role=alert]")
    after = active(page)
    assert after["title"] == before["title"], after
    assert after["source"] == before["source"], after
