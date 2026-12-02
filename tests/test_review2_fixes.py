"""Regression tests for the second independent review (before publication).

One problem, one finding: no money in two findings or two exposures, and no rule chasing
money that nobody owes. Plus the cost of a run never grows with the age of a deal.
"""

from __future__ import annotations

import time
from datetime import date, timedelta

import pytest

from engine.report import build
from engine.rules.common import add_months, due_period_count

from .conftest import AS_OF, make_dataset

R2, R4, R5, R8 = (
    "R2_CONTRACT_INVOICE_MISMATCH",
    "R4_FAILED_PAYMENT_DUNNING",
    "R5_INVOICE_CASH_GAP",
    "R8_DUPLICATE_INVOICE",
)
PAST_DUE = {"status": "past_due", "attempt_count": "1", "due_date": "2026-11-10"}


def _by_entity(folder) -> dict[str, list[tuple[str, str, str]]]:
    out: dict[str, list[tuple[str, str, str]]] = {}
    for f in build(folder, AS_OF)["findings"]:
        out.setdefault(f["entity_id"], []).append((f["rule_id"], f["amount_at_risk"], f["exposure"]))
    return out


def test_a_duplicate_copy_is_not_chased_for_payment(tmp_path) -> None:
    folder = make_dataset(
        tmp_path,
        deals=[{}],
        invoices=[
            {"invoice_id": "INV-00001", **PAST_DUE, "issue_date": "2026-11-02"},
            {"invoice_id": "INV-00002", **PAST_DUE, "issue_date": "2026-11-03"},
        ],
    )
    got = _by_entity(folder)
    assert got["INV-00002"] == [(R8, "1200.00", "duplicate_billing")]  # not also R4 "escalate today"
    assert got["INV-00001"] == [(R4, "1200.00", "collections")]  # the original is still owed


def test_a_duplicate_copy_marked_paid_without_cash_is_only_a_duplicate(tmp_path) -> None:
    folder = make_dataset(
        tmp_path,
        deals=[{}],
        invoices=[
            {"invoice_id": "INV-00001", "status": "paid", "issue_date": "2026-11-02"},
            {"invoice_id": "INV-00002", "status": "paid", "issue_date": "2026-11-03"},
        ],
        settlements=[{"invoice_id": "INV-00001"}],
    )
    assert _by_entity(folder)["INV-00002"] == [(R8, "1200.00", "duplicate_billing")]


@pytest.mark.parametrize(
    ("invoice", "exposure"),
    [
        ({"status": "failed", "attempt_count": "1", "last_failure_reason": "card_declined"}, "to_verify"),
        ({"status": "paid"}, "to_verify"),  # marked paid, but no cash came in: nothing to refund yet
    ],
)
def test_an_invoice_nobody_owes_is_only_reported_by_r2(tmp_path, invoice, exposure) -> None:
    folder = make_dataset(tmp_path, deals=[{"stage": "closed_lost"}], invoices=[invoice])
    assert _by_entity(folder)["INV-00001"] == [(R2, "1200.00", exposure)]


def test_cash_received_without_obligation_is_owed_back(tmp_path) -> None:
    folder = make_dataset(tmp_path, deals=[{"stage": "closed_lost"}], invoices=[{"status": "paid"}], settlements=[{}])
    assert _by_entity(folder)["INV-00001"] == [(R2, "1200.00", "customer_liability")]


def test_dunning_never_chases_the_overbilled_part(tmp_path) -> None:
    # Billed 5,000 + 1,000 tax against a 1,000 contract: R2 reports 4,000 overbilled; R4 chases the
    # contract amount with tax in the same proportion (1,000 + 200), not 6,000.
    folder = make_dataset(
        tmp_path, deals=[{}], invoices=[{**PAST_DUE, "billed_amount": "5000.00", "tax_amount": "1000.00"}]
    )
    got = sorted(_by_entity(folder)["INV-00001"])
    assert got == [(R2, "4000.00", "customer_liability"), (R4, "1200.00", "collections")]


@pytest.mark.parametrize(
    ("paid", "expected"),
    [
        ("1200.00", []),  # paid the contract amount: the overbilled excess is R2's alone
        ("6000.00", []),  # paid everything billed: R2 already reports the 4,000 to give back
        ("6500.00", [(R5, "500.00", "customer_liability")]),  # paid more than billed
        ("700.00", [(R5, "500.00", "revenue_leakage")]),  # short of the contract amount
    ],
)
def test_cash_checks_on_an_overbilled_invoice(tmp_path, paid, expected) -> None:
    folder = make_dataset(
        tmp_path,
        deals=[{}],
        invoices=[{"status": "paid", "attempt_count": "1", "billed_amount": "5000.00", "tax_amount": "1000.00"}],
        settlements=[{"settled_amount": paid}],
    )
    got = sorted(_by_entity(folder)["INV-00001"])
    assert got == sorted([(R2, "4000.00", "customer_liability"), *expected])


# ---- cost does not grow with the age of a deal --------------------------------------------------
def test_due_period_count_matches_walking_the_calendar() -> None:
    def naive(close: date, cycle: str, as_of: date, grace: int) -> int:
        step, k = (12 if cycle == "annual" else 1), 0
        while (as_of - add_months(close, k * step)).days > grace:
            k += 1
        return k

    as_of = date(2027, 3, 1)
    for offset in range(0, 1200, 7):
        close = as_of - timedelta(days=offset)
        for cycle in ("monthly", "annual"):
            for grace in (0, 3, 5, 31):
                deal = {"close_date": close, "billing_cycle": cycle}
                assert due_period_count(deal, as_of, grace) == naive(close, cycle, as_of, grace), (close, cycle, grace)


def test_an_ancient_close_date_cannot_slow_a_run(tmp_path) -> None:
    deals = [{"deal_id": f"D-{i:04d}", "close_date": "0001-01-01"} for i in range(2000)]
    invoices = [
        {
            "invoice_id": "INV-00001",
            "deal_id": "D-0000",
            "billing_period_start": "0001-01-01",
            "issue_date": "0001-01-02",
            "due_date": "0001-02-01",
            "status": "void",
        }
    ]
    folder = make_dataset(tmp_path, deals=deals, invoices=invoices)
    started = time.perf_counter()
    doc = build(folder, AS_OF)
    assert time.perf_counter() - started < 10  # was about 36 s before
    first = next(f for f in doc["findings"] if f["entity_id"] == "D-0001")
    assert first["evidence"]["compared"]["due_periods"] == 2025 * 12 + 11  # Jan 0001 to Nov 2026
