"""Shared finding model, run context and helpers for the deterministic rules."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from ..fx import Fx
from ..policy import Policy
from ..schema import Dataset, Row

CENT = Decimal("0.01")
SEVERITY_ORDER = {"High": 0, "Medium": 1, "Low": 2}
EUR_BANDS = ((Decimal("1000"), "High"), (Decimal("100"), "Medium"))


def money(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def expected_amount(deal: Row) -> Decimal:
    """Expected net invoice amount for one billing period of a deal (contract semantics)."""
    return money(deal["contracted_mrr"] * (12 if deal["billing_cycle"] == "annual" else 1))


def source(file: str, key: str, row: Row) -> dict[str, Any]:
    return {"file": file, "key": key, "line": row["_line"]}


@dataclass(frozen=True)
class Context:
    ds: Dataset
    policy: Policy
    as_of: date
    fx: Fx

    def eur(self, amount: Decimal, ccy: str) -> Decimal:
        """Amount in EUR at the as_of closing rate, rounded to the cent."""
        return money(self.fx.to_eur(money(amount), ccy, self.as_of))

    def eur_band(self, amount: Decimal, ccy: str) -> str:
        eur = self.eur(amount, ccy)
        return next((sev for floor, sev in EUR_BANDS if eur >= floor), "Low")


@dataclass
class Finding:
    rule_id: str
    owner: str
    entity_type: str
    entity_id: str
    deal: Row | None
    severity: str
    amount_at_risk: Decimal
    currency: str
    compared: dict[str, Any]
    sources: list[dict[str, Any]]
    recommended_action: str
    extra: dict[str, Any] = field(default_factory=dict)
    amount_eur: Decimal = Decimal(0)  # set by the report, from the as_of closing rate

    def sort_key(self) -> tuple[int, Decimal, str, str]:
        return (SEVERITY_ORDER[self.severity], -self.amount_eur, self.rule_id, self.entity_id)

    def to_dict(self) -> dict[str, Any]:
        d = self.deal or {}
        return {
            "rule_id": self.rule_id,
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "deal_id": d.get("deal_id"),
            "account_name": d.get("account_name"),
            "owner": self.owner,
            "account_executive": d.get("owner"),
            "severity": self.severity,
            "amount_at_risk": f"{money(self.amount_at_risk)}",
            "currency": self.currency,
            "amount_at_risk_reporting_eur": f"{money(self.amount_eur)}",
            "evidence": {"compared": jsonable(self.compared), "sources": self.sources},
            "recommended_action": self.recommended_action,
            **jsonable(self.extra),
        }


def jsonable(obj: Any) -> Any:
    """Decimals and dates become strings: run.json never carries a binary float."""
    if isinstance(obj, dict):
        return {k: jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [jsonable(v) for v in obj]
    if isinstance(obj, (bool, int)) or obj is None or isinstance(obj, str):
        return obj
    return str(obj)
