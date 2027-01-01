"""Which customers a wrong line touches. The rules are in docs/onboarding-ledgers.md, "Lines set aside"."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping

from .catalogue import plain
from .tables import CONTRACTS, INVOICES, RECEIPTS, Row

CREDIT_NOTE = re.compile(r"\s*avoir sur\s+([^\s:]+)\s*(?::.*)?", re.IGNORECASE | re.DOTALL)
_WORD = re.compile(r"[\w-]+")


def folded(raw: str) -> str:
    return raw.strip().casefold()


class Numbers:
    """The invoice numbers that a label can cite, found without trying each of them on each label."""

    def __init__(self, numbers: Iterable[str]) -> None:
        self.keys: dict[str, list[tuple[int, str]]] = defaultdict(list)  # first word -> place in the order, number
        for place, key in enumerate(numbers):
            if len(key) >= 4 or any(ch.isalpha() for ch in key):  # a short number without a letter could be anything
                first = _WORD.match(key)
                self.keys[first[0] if first else ""].append((place, key))

    def cited(self, label: str) -> list[str]:
        """The numbers written in a label, in the order the invoices were given."""
        text = label.casefold()
        found = [item for word in {"", *_WORD.findall(text)} for item in self.keys.get(word, ())]
        return [
            key for _, key in sorted(found) if key in text and re.search(rf"(?<![\w-]){re.escape(key)}(?![\w-])", text)
        ]


def who(row: Row) -> str:
    """The customer a line names, spelling evened out, or nothing when the name cannot be used."""
    name = " ".join(row["customer"].split())
    return plain(name) if name.isprintable() else ""


class Links:
    """Built from the raw lines, right or wrong, so that a wrong one still leads to its customers."""

    def __init__(self, rows: Mapping[str, list[Row]]) -> None:
        self.found: dict[tuple[str, int], set[str]] = {}
        self.books = [*rows[CONTRACTS], *rows[INVOICES]]
        self.under_contract = {who(row) for row in rows[CONTRACTS]} - {""}
        self.names: dict[str, str] = {}
        self.by_contract: dict[str, set[str]] = defaultdict(set)
        self.by_invoice: dict[str, set[str]] = defaultdict(set)
        for row in self.books:
            if name := who(row):
                self.names.setdefault(name, " ".join(row["customer"].split()))
                self.by_contract[folded(row["contract"])].add(name)
                if row.file == INVOICES:
                    self.by_invoice[folded(row["invoice"])].add(name)
        for numbers in (self.by_contract, self.by_invoice):
            numbers.pop("", None)
        self.numbers = Numbers(self.by_invoice)

    def touched(self, row: Row) -> set[str]:
        """The customers of a line. Kept, because a long file is asked about several times."""
        key = (row.file, row.line)
        if key not in self.found:
            self.found[key] = self.search(row)
        return self.found[key]

    def search(self, row: Row) -> set[str]:
        found = {who(row)}
        if row.file == RECEIPTS:
            for number in self.numbers.cited(row["label"]):
                found |= self.by_invoice[number]
            return (found & self.names.keys()) - {""}
        found |= self.by_contract.get(folded(row["contract"]), set())
        if row.file == INVOICES:
            found |= self.by_invoice.get(folded(row["invoice"]), set())
            if hit := CREDIT_NOTE.fullmatch(row["note"]):
                found |= self.by_invoice.get(folded(hit[1]), set())
        return found - {""}

    def spread(self, start: Collection[str]) -> set[str]:
        """Customers that share a contract or an invoice number go out together."""
        away, links = set(start), [names for row in self.books if len(names := self.touched(row)) > 1]
        while more := set().union(*(names for names in links if names & away)) - away:
            away |= more
        return away
