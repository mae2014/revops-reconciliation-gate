"""Exact and immutable monetary values."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext

MAX_AMOUNT = Decimal("9999999999999999.99")
MINOR_UNITS = {"EUR": 2, "USD": 2, "GBP": 2, "KES": 2, "XAF": 0, "XOF": 0}
SUPPORTED_CURRENCIES = tuple(MINOR_UNITS)

_AMOUNT_PATTERNS = {
    0: re.compile(r"-?(?:0|[1-9][0-9]{0,15})"),
    2: re.compile(r"-?(?:0|[1-9][0-9]{0,15})(?:\.[0-9]{1,2})?"),
}


def _normalize(amount: object, places: int) -> Decimal:
    if not isinstance(amount, Decimal):
        raise TypeError("Monetary amount must be Decimal")

    if not amount.is_finite():
        raise ValueError("Monetary amount must be finite")

    if amount.copy_abs() > MAX_AMOUNT:
        raise ValueError("Monetary amount exceeds supported range")

    with localcontext(Context(prec=40)):
        normalized = amount.quantize(Decimal(1).scaleb(-places))

    if normalized != amount:
        raise ValueError("Monetary amount exceeds currency precision")

    return normalized.copy_abs() if normalized.is_zero() else normalized


@dataclass(frozen=True, slots=True)
class Money:
    """A monetary value in one explicit currency."""

    amount: Decimal
    currency: str

    def __post_init__(self) -> None:
        if self.currency not in SUPPORTED_CURRENCIES:
            raise ValueError("Unsupported currency")

        object.__setattr__(
            self,
            "amount",
            _normalize(self.amount, MINOR_UNITS[self.currency]),
        )

    @classmethod
    def from_text(cls, value: object, currency: str) -> Money:
        if not isinstance(value, str):
            raise TypeError("Monetary input must be text")

        if currency not in MINOR_UNITS:
            raise ValueError("Unsupported currency")

        if _AMOUNT_PATTERNS[MINOR_UNITS[currency]].fullmatch(value) is None:
            raise ValueError("Invalid monetary representation")

        return cls(Decimal(value), currency)

    def _require_same_currency(self, other: Money) -> None:
        if self.currency != other.currency:
            raise ValueError("Currency mismatch")

    def add(self, other: Money) -> Money:
        self._require_same_currency(other)

        with localcontext(Context(prec=40)):
            return Money(
                self.amount + other.amount,
                self.currency,
            )

    def subtract(self, other: Money) -> Money:
        self._require_same_currency(other)

        with localcontext(Context(prec=40)):
            return Money(
                self.amount - other.amount,
                self.currency,
            )

    def negated(self) -> Money:
        return Money(-self.amount, self.currency)

    def to_wire(self) -> dict[str, str]:
        return {
            "amount": format(self.amount, "f"),
            "currency": self.currency,
        }
