"""Builds the deterministic run.json document."""

from __future__ import annotations

import json
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

from . import __version__
from .kpis import DEFINITIONS, compute
from .policy import Policy
from .rules import RULES
from .rules.common import SEVERITY_ORDER, Finding
from .schema import FILE_ORDER, load_contract, load_dataset

SCHEMA_VERSION = "1.0"
DISCLAIMER = {
    "en": "amount_at_risk is an exposure to verify, not a confirmed accounting loss. "
          "No finding is an accusation against a person, a customer or a team.",
    "fr": "amount_at_risk est une exposition à vérifier, pas une perte comptable constatée. "
          "Aucun constat n'est une accusation contre une personne, un client ou une équipe.",
}
KNOWN_GAPS = [
    {"id": "unapplied_cash", "description": "Settlements with no invoice_id are counted in KPIs but no rule covers them."},
    {"id": "no_fx", "description": "KPIs are per currency; no conversion between currencies."},
]


def evaluate(ds, as_of: date) -> list[Finding]:
    policy = Policy.from_dataset(ds)
    findings = [f for rule in RULES for f in rule.evaluate(ds, policy, as_of)]
    return sorted(findings, key=Finding.sort_key)


def build(data_dir: Path | str, as_of: date) -> dict[str, Any]:
    ds, anomalies = load_dataset(data_dir)
    files = [load_contract(n)["file"] for n in FILE_ORDER]
    failed = {a.file for a in anomalies}
    checks = {
        "files_checked": len(files),
        "files_passed": len([f for f in files if f not in failed]),
        "label": f"Data checks: {len([f for f in files if f not in failed])} of {len(files)} passed",
        "anomalies": [a.to_dict() for a in anomalies],
    }
    doc: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "tool": "revops-reconciliation-gate",
        "engine_version": __version__,
        "as_of_date": as_of.isoformat(),
        "status": "blocked" if ds is None else "ok",
        "disclaimer": DISCLAIMER,
        "data_checks": checks,
    }
    if ds is None:
        doc["findings"] = []
        return doc
    policy = Policy.from_dataset(ds)
    findings = evaluate(ds, as_of)
    doc["policy"] = policy.to_dict()
    doc["row_counts"] = {"crm_deals": len(ds.deals.rows), "billing_invoices": len(ds.invoices.rows),
                         "bank_settlements": len(ds.settlements.rows), "revops_policy": len(ds.policy.rows)}
    doc["kpis"] = compute(ds, findings, as_of)
    doc["kpi_definitions"] = DEFINITIONS
    by_rule = Counter(f.rule_id for f in findings)
    by_sev = Counter(f.severity for f in findings)
    doc["summary"] = {
        "findings": len(findings),
        "by_rule": {r.RULE_ID: by_rule.get(r.RULE_ID, 0) for r in RULES},
        "by_severity": {s: by_sev.get(s, 0) for s in SEVERITY_ORDER},
    }
    doc["known_gaps"] = KNOWN_GAPS
    doc["findings"] = [f.to_dict() for f in findings]
    return doc


def dumps(doc: dict[str, Any]) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
