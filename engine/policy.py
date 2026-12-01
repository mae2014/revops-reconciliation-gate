"""Typed governance thresholds, read from the validated revops_policy.csv."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .schema import Dataset


@dataclass(frozen=True)
class Policy:
    max_discount_pct_without_approval: Decimal
    max_days_close_to_invoice: int
    dunning_critical_attempts: int
    dunning_critical_days_past_due: int
    amount_tolerance: Decimal
    fx_tolerance_pct: Decimal

    @classmethod
    def from_dataset(cls, ds: Dataset) -> Policy:
        v = {r["policy_key"]: r["value"] for r in ds.policy.rows}
        return cls(
            max_discount_pct_without_approval=v["max_discount_pct_without_approval"],
            max_days_close_to_invoice=int(v["max_days_close_to_invoice"]),
            dunning_critical_attempts=int(v["dunning_critical_attempts"]),
            dunning_critical_days_past_due=int(v["dunning_critical_days_past_due"]),
            amount_tolerance=v["amount_tolerance"],
            fx_tolerance_pct=v["fx_tolerance_pct"],
        )

    def to_dict(self) -> dict[str, str]:
        return {k: _plain(getattr(self, k)) for k in self.__dataclass_fields__}


def _plain(value: object) -> str:
    """Fixed-point text for decimals: str(Decimal("1E-7")) would print scientific notation."""
    return format(value, "f") if isinstance(value, Decimal) else str(value)
