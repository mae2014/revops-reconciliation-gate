"""Shared finding model and helpers for the deterministic rules."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

CENT = Decimal("0.01")
SEVERITY_ORDER = {"High": 0, "Medium": 1, "Low": 2}


def money(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def expected_amount(deal: dict) -> Decimal:
    """Expected net invoice amount for one billing period of a deal (contract semantics)."""
    return money(deal["contracted_mrr"] * (12 if deal["billing_cycle"] == "annual" else 1))


def source(file: str, key: str, row: dict) -> dict[str, Any]:
    return {"file": file, "key": key, "line": row["_line"]}


@dataclass
class Finding:
    rule_id: str
    entity_type: str
    entity_id: str
    deal: dict
    severity: str
    amount_at_risk: Decimal
    currency: str
    compared: dict[str, Any]
    sources: list[dict[str, Any]]
    recommended_action: str
    extra: dict[str, Any] = field(default_factory=dict)

    def sort_key(self) -> tuple:
        return (SEVERITY_ORDER[self.severity], -money(self.amount_at_risk), self.rule_id, self.entity_id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "deal_id": self.deal["deal_id"],
            "account_name": self.deal["account_name"],
            "owner": self.deal["owner"],
            "severity": self.severity,
            "amount_at_risk": f"{money(self.amount_at_risk)}",
            "currency": self.currency,
            "evidence": {"compared": _jsonable(self.compared), "sources": self.sources},
            "recommended_action": self.recommended_action,
            **_jsonable(self.extra),
        }


def _jsonable(obj: Any) -> Any:
    """Decimals and dates become strings: run.json never carries a binary float."""
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, (bool, int)) or obj is None or isinstance(obj, str):
        return obj
    return str(obj)
