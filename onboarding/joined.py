"""Run the engine on each part and join the reports. The rules are in docs/onboarding.md, "Large volumes"."""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from collections.abc import Iterable
from copy import deepcopy
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from engine.audit import seal
from engine.kpis import AMOUNT_KEYS, EXPOSURE_KPIS
from engine.report import build
from engine.rules.common import SEVERITY_ORDER, money

from .prepare import Prepared

KEY = re.compile(r"\b(?:D-[0-9]{4}|INV-[0-9]{5}|STL-[0-9]{5})\b")
COUNTS = ("unapplied_cash_count", "invoices_excluded_currency_mismatch")
SHARED = ("revops_policy", "fx_rates")  # the same in every part
Doc = dict[str, Any]
Found = tuple[Doc, Prepared]  # a finding, with the part that knows the client's references


def run(prepared: Prepared, folder: Path, as_of: date) -> tuple[Doc, list[Found]]:
    docs = [build(folder / part.name, as_of) for part in prepared.parts]
    if any(doc["status"] != "ok" for doc in docs):
        raise RuntimeError("the engine blocked files that had just passed its own validation")
    found = [(f, part) for doc, part in zip(docs, prepared.parts, strict=True) for f in doc["findings"]]
    if len(docs) == 1:
        return docs[0], found
    found.sort(key=lambda item: _order(*item))
    return _join(docs, found), found


def _order(f: Doc, part: Prepared) -> tuple[int, Decimal, str, str]:
    """The engine's order. Its keys follow the client's, so the client's reference settles a tie across parts."""
    amount = Decimal(f["amount_at_risk_reporting_eur"])
    return SEVERITY_ORDER[f["severity"]], -amount, f["rule_id"], part.client_key(f["entity_id"])


def _named(value: Any, part: str) -> Any:
    """Keys are unique in a part only: P02/D-0001."""
    if isinstance(value, str):
        return KEY.sub(lambda m: f"{part}/{m[0]}", value)
    if isinstance(value, dict):
        return {k: _named(v, part) for k, v in value.items()}
    return [_named(v, part) for v in value] if isinstance(value, list) else value


def _sum(values: Iterable[Any]) -> Decimal:
    return sum((Decimal(v) for v in values), Decimal(0))


def _rate(collected: Decimal, due: Decimal) -> str | None:
    return str(money(collected / due * 100)) if due else None


def _kpis(docs: list[Doc], findings: list[Doc]) -> Doc:
    kpis: Doc = deepcopy(docs[0]["kpis"])
    rates = {"EUR": Decimal(1)}  # every part has the same rate file
    rates.update({c: Decimal(r) for c, r in kpis["fx_closing_rates"].items()})
    for c, block in kpis["by_currency"].items():
        each = [doc["kpis"]["by_currency"][c] for doc in docs]
        block.update({k: str(money(_sum(b[k] for b in each))) for k in AMOUNT_KEYS})
        block.update({k: sum(b[k] for b in each) for k in COUNTS})
        block["net_collection_rate_pct"] = _rate(
            Decimal(block["collected_on_due_to_date"]), Decimal(block["billed_due_to_date"])
        )
    total, parts = kpis["consolidated_eur"], kpis["by_currency"]
    raw = {k: _sum(Decimal(parts[c][k]) / rates[c] for c in parts if Decimal(parts[c][k])) for k in AMOUNT_KEYS}
    total.update({k: str(money(v)) for k, v in raw.items()})
    total.update({k: sum(parts[c][k] for c in parts) for k in COUNTS})
    total["net_collection_rate_pct"] = _rate(raw["collected_on_due_to_date"], raw["billed_due_to_date"])
    for exposure, kpi in EXPOSURE_KPIS.items():
        total[kpi] = str(money(_eur(findings, "exposure", exposure)))
    return kpis


def _eur(findings: list[Doc], name: str, value: str) -> Decimal:
    return _sum(f["amount_at_risk_reporting_eur"] for f in findings if f[name] == value)


def _join(docs: list[Doc], found: list[Found]) -> Doc:
    doc: Doc = deepcopy({k: v for k, v in docs[0].items() if k != "findings"})
    findings = [_named(f, part.name) for f, part in found]
    left_out = doc["data_checks"]["point_in_time"]
    left_out.update({k: sum(d["data_checks"]["point_in_time"][k] for d in docs) for k in left_out})
    rows = doc["row_counts"]
    rows.update({k: sum(d["row_counts"][k] for d in docs) for k in rows if k not in SHARED})
    doc["kpis"] = _kpis(docs, findings)
    summary = doc["summary"]
    summary["findings"] = len(findings)
    for name, key in (("by_rule", "rule_id"), ("by_severity", "severity")):
        counted = Counter(f[key] for f in findings)
        summary[name] = {k: counted[k] for k in summary[name]}
    for name, key in (("at_risk_eur_by_exposure", "exposure"), ("at_risk_eur_by_rule", "rule_id")):
        summary[name] = {k: str(_eur(findings, key, k)) for k in summary[name]}
    trail = doc.pop("audit_trail")
    for file in trail["inputs"]:
        prints = "\n".join(d["audit_trail"]["inputs"][file] for d in docs)
        trail["inputs"][file] = hashlib.sha256(prints.encode()).hexdigest()
    trail["parts"] = {part: d["audit_trail"]["report_body_sha256"] for part, d in _numbered(docs)}
    return seal({**doc, "findings": findings, "audit_trail": trail})


def _numbered(docs: list[Doc]) -> list[tuple[str, Doc]]:
    return [(f"P{n:02d}", doc) for n, doc in enumerate(docs, 1)]
