"""Helpers shared by the browser tests: report edits, file import and reading the active state."""

from __future__ import annotations

import copy
import json
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Any

from tools.serve_ui import UI

DEMO = json.loads((UI / "sample_run.json").read_text(encoding="utf-8"))
EXPOSURE_KPI = {
    "revenue_leakage": "revenue_leakage_at_risk",
    "customer_liability": "customer_liability_at_risk",
    "to_verify": "to_verify_amount",
    "collections": "collections_at_risk",
    "unapplied_cash": "unapplied_cash_amount",
    "duplicate_billing": "billing_integrity_at_risk",
}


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


def unfold(page: Any) -> None:
    """Open every "Technical details" block. They start folded: an accountant reads the screen without them."""
    blocks = page.locator("main details.tech")
    if not blocks.count() or page.locator("main details.tech[open]").count():
        raise AssertionError("expected technical details, all folded")
    for i in range(blocks.count()):
        blocks.nth(i).locator("summary").first.click()
