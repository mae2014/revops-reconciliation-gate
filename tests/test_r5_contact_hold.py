"""R5 next step: no request to the customer while a linked payment or the invoice currency is under review."""

import pytest

from engine.rules.r5_invoice_cash_gap import ACTIONS, CURRENCY_HOLD, PAYMENT_HOLD
from tests.conftest import findings, make_dataset

R5 = "R5_INVOICE_CASH_GAP"
USD_BILL = {"currency": "USD", "billed_amount": "1250.00", "tax_amount": "0.00"}


def r5(tmp_path, *moves, **invoice):
    rows = [{"settlement_id": f"STL-{n:05d}", **move} for n, move in enumerate(moves, 1)]
    folder = make_dataset(tmp_path, deals=[{}], invoices=[{"status": "paid", **invoice}], settlements=rows)
    (finding,) = findings(folder, R5)
    return finding["evidence"]["compared"]["situation"], finding["amount_at_risk"], finding["recommended_action"]


def pay(amount, currency="EUR", status="settled", **extra):
    return {"settled_amount": amount, "currency": currency, "status": status, **extra}


@pytest.mark.parametrize(
    ("moves", "situation", "amount", "action"),
    [
        ([], "no_cash", "1200.00", ACTIONS["no_cash"]),
        ([pay("1200.00", status="reversed")], "no_cash", "1200.00", ACTIONS["no_cash"]),
        ([pay("1500.00", "USD", "pending")], "no_cash", "1200.00", PAYMENT_HOLD),
        ([pay("500.00")], "partial", "700.00", ACTIONS["partial"]),
        ([pay("500.00"), pay("100.00", status="pending")], "partial", "700.00", PAYMENT_HOLD),
        ([pay("500.00", status="pending")], "partial", "1200.00", PAYMENT_HOLD),
        ([pay("625.00", "USD")], "partial", "700.00", PAYMENT_HOLD),
        (
            [pay("625.00", "USD", instructed_currency="EUR", instructed_amount="500.00")],
            "partial",
            "700.00",
            ACTIONS["partial"],
        ),
        # The other situations do not ask for the missing money, so they keep their own next step.
        ([pay("1200.00", status="pending")], "pending_only", "1200.00", ACTIONS["pending_only"]),
        ([pay("1500.00", "USD")], "paid_in_other_currency", "1200.00", ACTIONS["paid_in_other_currency"]),
        ([pay("1300.00"), pay("1.00", status="pending")], "overpaid", "100.00", ACTIONS["overpaid"]),
    ],
)
def test_next_step_follows_the_linked_payments(tmp_path, moves, situation, amount, action):
    assert r5(tmp_path, *moves) == (situation, amount, action)


@pytest.mark.parametrize(
    ("moves", "situation", "amount"),
    [([], "no_cash", "1250.00"), ([pay("250.00", "USD")], "partial", "1000.00")],
)
def test_disputed_invoice_currency_suspends_contact(tmp_path, moves, situation, amount):
    assert r5(tmp_path, *moves, **USD_BILL) == (situation, amount, CURRENCY_HOLD)
