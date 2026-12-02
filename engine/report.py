"""Builds the deterministic run.json document."""

from __future__ import annotations

from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from . import __version__
from .audit import contract_hashes, dumps, engine_hash, input_hashes, redact, seal
from .fx import Fx
from .kpis import DEFINITIONS, compute
from .policy import Policy
from .rules import RULES
from .rules.common import EXPOSURES, SEVERITY_ORDER, Context, Finding, point_in_time
from .schema import FILE_ORDER, Dataset, load_contract, load_dataset

__all__ = ["BANNER", "DISCLAIMER", "build", "dumps", "evaluate"]

SCHEMA_VERSION = "2.0"
DISCLAIMER = {
    "en": "amount_at_risk is an exposure to verify, not a confirmed accounting loss. "
    "No finding is an accusation against a person, a customer or a team.",
    "fr": "amount_at_risk est une exposition à vérifier, pas une perte comptable constatée. "
    "Aucun constat n'est une accusation contre une personne, un client ou une équipe.",
}
BANNER = (
    "Synthetic Demo Data · Deterministic Rule Engine · Amount at risk = unverified exposure requiring human review."
)
KNOWN_LIMITS = [
    {
        "id": "fx_closing_rate",
        "description": "EUR consolidation uses the single closing rate of as_of_date, not transaction-date rates.",
    },
    {"id": "no_dunning_history", "description": "R4 sees the current invoice status only, not the dunning history."},
    {
        "id": "status_at_export",
        "description": "Statuses (paid, void, failed) are read as exported: run on an export taken on as_of_date.",
    },
    {
        "id": "calendar_month_matching",
        "description": "Billing periods are matched by calendar month; a contract billed on another day cycle "
        "(closed on the 31st, billed on the 1st) shows a one-period gap (R9).",
    },
    {
        "id": "one_invoice_one_period",
        "description": "A prepaid invoice covering several periods shows as overbilled (R2) with later periods "
        "unbilled (R9).",
    },
    {
        "id": "no_contract_end_date",
        "description": "The CRM export has no end date: a won contract is expected to bill until as_of_date (R1, R9).",
    },
    {
        "id": "no_revenue_recognition",
        "description": "ARR figures are billing run-rates, not IFRS 15 / ASC 606 revenue.",
    },
    {"id": "no_ml", "description": "No machine learning: every finding comes from a written, tested rule."},
]


def evaluate(ds: Dataset, as_of: date) -> tuple[Context, list[Finding]]:
    """Run every rule on the books as they stood on as_of (later rows are already left out)."""
    ctx = Context(ds, Policy.from_dataset(ds), as_of, Fx(ds))
    findings = [f for rule in RULES for f in rule.evaluate(ctx)]
    for f in findings:
        if f.exposure not in EXPOSURES:
            raise ValueError(f"{f.rule_id} {f.entity_id}: unknown exposure {f.exposure!r}")
        f.amount_eur = ctx.eur(f.amount_at_risk, f.currency)
    return ctx, sorted(findings, key=Finding.sort_key)


def build(data_dir: Path | str, as_of: date, pii_salt: bytes | None = None) -> dict[str, Any]:
    data_dir = Path(data_dir)
    ds, anomalies = load_dataset(data_dir, as_of)
    files = [load_contract(n)["file"] for n in FILE_ORDER]
    failed = {a.file for a in anomalies}
    passed = len([f for f in files if f not in failed])
    doc: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "tool": "revops-reconciliation-gate",
        "engine_version": __version__,
        "as_of_date": as_of.isoformat(),
        "status": "blocked" if ds is None else "ok",
        "banner": BANNER,
        "disclaimer": DISCLAIMER,
        "data_checks": {
            "files_checked": len(files),
            "files_passed": passed,
            "label": f"Data checks: {passed} of {len(files)} passed",
            "anomalies": [a.to_dict() for a in anomalies],
        },
    }
    if ds is not None:
        ds, left_out = point_in_time(ds, as_of)
        doc["data_checks"]["point_in_time"] = left_out
        ctx, findings = evaluate(ds, as_of)
        doc["policy"] = ctx.policy.to_dict()
        doc["row_counts"] = {
            "crm_deals": len(ds.deals.rows),
            "billing_invoices": len(ds.invoices.rows),
            "bank_settlements": len(ds.settlements.rows),
            "revops_policy": len(ds.policy.rows),
            "fx_rates": len(ds.fx.rows),
        }
        doc["kpis"] = compute(ctx, findings)
        doc["kpi_definitions"] = DEFINITIONS
        by_rule, by_sev = Counter(f.rule_id for f in findings), Counter(f.severity for f in findings)
        doc["summary"] = {
            "findings": len(findings),
            "by_rule": {r.RULE_ID: by_rule.get(r.RULE_ID, 0) for r in RULES},
            "by_severity": {s: by_sev.get(s, 0) for s in SEVERITY_ORDER},
            "at_risk_eur_by_exposure": {
                e: str(sum((f.amount_eur for f in findings if f.exposure == e), Decimal(0))) for e in EXPOSURES
            },
            "at_risk_eur_by_rule": {
                r.RULE_ID: str(sum((f.amount_eur for f in findings if f.rule_id == r.RULE_ID), Decimal(0)))
                for r in RULES
            },
        }
        doc["known_limits"] = KNOWN_LIMITS
        doc["findings"] = [f.to_dict() for f in findings]
    else:
        doc["findings"] = []
    if pii_salt is not None:
        redact(doc, pii_salt)
    doc["audit_trail"] = {
        "algorithm": "sha256",
        "inputs": input_hashes(data_dir),
        "contracts": contract_hashes(),
        "engine_source": engine_hash(),
        "report_body_sha256": "",
        "note": "report_body_sha256 covers this document with that field blank; "
        "run.json.sha256 covers the file as written.",
    }
    return seal(doc)
