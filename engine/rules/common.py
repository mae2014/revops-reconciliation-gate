"""Shared finding model, run context and helpers for the deterministic rules."""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from ..fx import Fx
from ..policy import Policy
from ..schema import Dataset, Row

CENT = Decimal("0.01")
SEVERITY_ORDER = {"High": 0, "Medium": 1, "Low": 2}
EUR_BANDS = ((Decimal("1000"), "High"), (Decimal("100"), "Medium"))
# Which way the money goes; the KPIs total each one separately (contracts/README.md).
EXPOSURES = (
    "revenue_leakage",
    "customer_liability",
    "to_verify",
    "collections",
    "unapplied_cash",
    "duplicate_billing",
)


def money(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def expected_amount(deal: Row) -> Decimal:
    """Expected net invoice amount for one billing period of a deal (contract semantics)."""
    return money(deal["contracted_mrr"] * (12 if deal["billing_cycle"] == "annual" else 1))


def is_won(deal: Row, as_of: date) -> bool:
    """Won on as_of: closed_won with a close date on or before it (point in time)."""
    return bool(deal["stage"] == "closed_won" and deal["close_date"] <= as_of)


def add_months(start: date, months: int) -> date:
    """Same day `months` later; a day missing in the target month falls on its last day."""
    index = start.month - 1 + months
    year, month = start.year + index // 12, index % 12 + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def due_periods(deal: Row, as_of: date, grace_days: int) -> list[date]:
    """Billing period starts of a won deal that should be invoiced by as_of."""
    step = 12 if deal["billing_cycle"] == "annual" else 1
    out, k = [], 0
    while (as_of - (start := add_months(deal["close_date"], k * step))).days > grace_days:
        out.append(start)
        k += 1
    return out


def month(d: date) -> tuple[int, int]:
    return (d.year, d.month)


def point_in_time(ds: Dataset, as_of: date) -> tuple[Dataset, dict[str, int]]:
    """The books as they stood on as_of: later invoices and settlements are left out, and counted."""
    invoices = [i for i in ds.invoices.rows if i["issue_date"] <= as_of]
    settlements = [s for s in ds.settlements.rows if s["settlement_date"] <= as_of]
    view = replace(
        ds,
        invoices=replace(ds.invoices, rows=invoices),
        settlements=replace(ds.settlements, rows=settlements),
    )
    counts = {
        "invoices_issued_after_as_of": len(ds.invoices.rows) - len(invoices),
        "settlements_after_as_of": len(ds.settlements.rows) - len(settlements),
        "deals_won_after_as_of": sum(
            1 for d in ds.deals.rows if d["stage"] == "closed_won" and d["close_date"] > as_of
        ),
    }
    return view, counts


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
    exposure: str = ""  # see EXPOSURES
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
            "exposure": self.exposure,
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
