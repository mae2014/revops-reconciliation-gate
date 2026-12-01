"""Deterministic FX from the validated fx_rates.csv. EUR is the reporting currency."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from .schema import Dataset, Row

REPORTING_CURRENCY = "EUR"
ONE = Decimal(1)


class Fx:
    def __init__(self, ds: Dataset) -> None:
        self._rows = {(r["rate_date"], r["quote_currency"]): r for r in ds.fx.rows}

    def rate(self, ccy: str, on: date) -> Decimal:
        """Units of `ccy` for 1 EUR on `on`. Coverage was enforced by validation (FX-R1/R2)."""
        return ONE if ccy == REPORTING_CURRENCY else self._rows[(on, ccy)]["fx_rate"]

    def has(self, ccy: str, on: date) -> bool:
        return ccy == REPORTING_CURRENCY or (on, ccy) in self._rows

    def row(self, ccy: str, on: date) -> Row | None:
        return None if ccy == REPORTING_CURRENCY else self._rows[(on, ccy)]

    def cross(self, credited: str, instructed: str, on: date) -> Decimal:
        """Units of `credited` for 1 unit of `instructed` on `on`."""
        return self.rate(credited, on) / self.rate(instructed, on)

    def to_eur(self, amount: Decimal, ccy: str, on: date) -> Decimal:
        return amount / self.rate(ccy, on)
