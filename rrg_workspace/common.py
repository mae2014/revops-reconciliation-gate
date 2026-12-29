"""Small helpers shared by the reviews: identifiers, groups, totals and tolerances."""

from __future__ import annotations

from collections.abc import Hashable, Iterable, Mapping
from typing import Protocol, TypeVar

from .money import Money


class Keyed(Protocol):
    @property
    def key(self) -> str: ...


R = TypeVar("R", bound=Keyed)
S = TypeVar("S")
G = TypeVar("G", bound=Hashable)


def index(rows: Iterable[R]) -> dict[str, R]:
    found: dict[str, R] = {}
    for row in rows:
        if found.setdefault(row.key, row) is not row:
            raise ValueError("duplicate identifier")
    return found


def group(rows: Iterable[S], keys: Iterable[G], known: Iterable[G]) -> dict[G, list[S]]:
    groups: dict[G, list[S]] = {key: [] for key in known}
    for row, key in zip(rows, keys, strict=True):
        if key not in groups:
            raise ValueError("unknown reference")
        groups[key].append(row)
    return groups


def zero(currency: str) -> Money:
    return Money.from_text("0", currency)


def total(amounts: Iterable[Money], currency: str) -> Money:
    result = zero(currency)
    for amount in amounts:
        result = result.add(amount)
    return result


def tolerance(limits: Mapping[str, Money], currency: str) -> Money:
    limit = limits.get(currency)
    if limit is None or limit.currency != currency or limit.amount < 0:
        raise ValueError("a tolerance is required for each currency")
    return limit
