"""R4 next step: no reminder or retry while a linked payment or the invoice currency is under review."""

import pytest

from engine.rules.r4_failed_payment_dunning import ACTIONS
from engine.rules.r5_invoice_cash_gap import CURRENCY_HOLD, PAYMENT_HOLD
from tests.conftest import findings, make_dataset

R4 = "R4_FAILED_PAYMENT_DUNNING"
LATE = {"status": "past_due", "attempt_count": "0", "due_date": "2026-11-28", "last_failure_reason": ""}
REMIND = ACTIONS[None]


def r4(tmp_path, *moves, **invoice):
    rows = [{"settlement_id": f"STL-{n:05d}", **move} for n, move in enumerate(moves, 1)]
    folder = make_dataset(tmp_path / "data", deals=[{}], invoices=[{**LATE, **invoice}], settlements=rows)
    return findings(folder, R4)


def pay(amount, currency="EUR", status="settled", **extra):
    return {"settled_amount": amount, "currency": currency, "status": status, **extra}


@pytest.mark.parametrize(
    ("moves", "action", "outstanding"),
    [
        ([], REMIND, "1200.00"),
        ([pay("200.00")], REMIND, "1000.00"),
        ([pay("1200.00", status="pending")], PAYMENT_HOLD, "1200.00"),
        ([pay("0.01", status="pending")], PAYMENT_HOLD, "1200.00"),
        ([pay("0.00", status="pending")], REMIND, "1200.00"),
        ([pay("200.00"), pay("1000.00", status="pending")], PAYMENT_HOLD, "1000.00"),
        ([pay("1500.00", "USD")], PAYMENT_HOLD, "1200.00"),
        ([pay("0.00", status="pending", instructed_currency="USD", instructed_amount="5.00")], PAYMENT_HOLD, "1200.00"),
        ([pay("1500.00", "USD", "reversed")], REMIND, "1200.00"),
        ([pay("1200.00", status="reversed")], REMIND, "1200.00"),
        ([pay("1500.00", "USD", settlement_date="2026-12-01")], REMIND, "1200.00"),
        ([pay("1500.00", "USD", invoice_id="")], REMIND, "1200.00"),
        ([pay("250.00", "USD", instructed_currency="EUR", instructed_amount="200.00")], REMIND, "1000.00"),
        ([pay("1200.00", instructed_currency="USD", instructed_amount="1500.00")], PAYMENT_HOLD, "1200.00"),
    ],
)
def test_next_step_follows_the_linked_payments(tmp_path, moves, action, outstanding):
    (finding,) = r4(tmp_path, *moves)
    assert finding["recommended_action"] == action
    assert (finding["amount_at_risk"], finding["severity"], finding["exposure"]) == (
        outstanding,
        "Medium",
        "collections",
    )


def test_disputed_invoice_currency_wins_over_payment_review(tmp_path):
    usd = {"currency": "USD", "billed_amount": "1250.00", "tax_amount": "0.00"}
    (alone,) = r4(tmp_path / "a", **usd)
    (paid,) = r4(tmp_path / "b", pay("1000.00", status="pending"), **usd)
    assert alone["recommended_action"] == paid["recommended_action"] == CURRENCY_HOLD
    assert alone["amount_at_risk"] == paid["amount_at_risk"] == "1250.00"


def test_critical_invoice_is_still_escalated_but_not_retried(tmp_path):
    failed = {"status": "failed", "attempt_count": "2", "last_failure_reason": "expired_card"}
    (finding,) = r4(tmp_path, pay("1200.00", status="pending"), **failed)
    assert finding["severity"] == "High"
    assert finding["recommended_action"] == "Escalate today. " + PAYMENT_HOLD


@pytest.mark.parametrize(("paid", "found"), [("1199.99", 0), ("1199.98", 1)])
def test_outstanding_equal_to_the_tolerance_is_not_chased(tmp_path, paid, found):
    assert len(r4(tmp_path, pay(paid))) == found
