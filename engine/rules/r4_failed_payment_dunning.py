"""R4 — unpaid invoices that are due: failed, past due, or open after the due date, as a dunning queue.

The billing status is not trusted alone: the amount is what is still outstanding after the cash
actually received, and an `open` invoice past its due date is caught too.
"""

from __future__ import annotations

from decimal import Decimal

from ..schema import Row
from .common import Context, Finding, collectible_range, is_won, money, source
from .r5_invoice_cash_gap import instructed
from .r8_duplicate_invoice import duplicate_copy_ids

OWNER = "Billing Support"
RULE_ID = "R4_FAILED_PAYMENT_DUNNING"
ZERO = Decimal(0)

CURRENCY_HOLD = (
    "Pause customer reminders. Check the invoice currency and reconcile payments before contacting the customer."
)
PAYMENT_HOLD = (
    "Pause customer reminders and retries. Reconcile payment status, currency and balance before any contact."
)
ACTIONS = {
    "card_declined": "Ask the customer for another card or a bank transfer; retry after confirmation.",
    "insufficient_funds": "Agree a payment date or plan with the customer before the next retry.",
    "expired_card": "Send the update-payment-method link; retry once the card is updated.",
    None: "Check the bank remittance with the customer and send a reminder with the payment details.",
}


def cash_received(inv: Row, moves: list[Row]) -> Decimal:
    """Settled cash in the invoice currency, by effective instructed amount."""
    return sum(
        (instructed(s)[1] for s in moves if s["status"] == "settled" and instructed(s)[0] == inv["currency"]),
        ZERO,
    )


def needs_payment_review(currency: str, moves: list[Row]) -> bool:
    """A linked payment is pending or in another currency. It guides the next step, never the amount."""
    for s in moves:
        effective, amount = instructed(s)
        if amount <= ZERO and s["settled_amount"] <= ZERO:
            continue
        if s["status"] == "pending" or (s["status"] == "settled" and effective != currency):
            return True
    return False


def next_step(inv: Row, deal: Row, moves: list[Row]) -> str:
    if inv["currency"] != deal["currency"]:  # R2 disputes this invoice
        return CURRENCY_HOLD
    if needs_payment_review(inv["currency"], moves):
        return PAYMENT_HOLD
    return ACTIONS[inv["last_failure_reason"]]


def evaluate(ctx: Context) -> list[Finding]:
    ds, policy, as_of = ctx.ds, ctx.policy, ctx.as_of
    deals = ds.deals_by_id
    by_invoice: dict[str, list[Row]] = {}
    for s in ds.settlements.rows:
        if s["invoice_id"]:
            by_invoice.setdefault(s["invoice_id"], []).append(s)
    copies = duplicate_copy_ids(ds.invoices.rows)
    out = []
    for inv in ds.invoices.rows:
        status = inv["status"]
        overdue_open = status == "open" and inv["due_date"] < as_of
        if status not in ("failed", "past_due") and not overdue_open:
            continue
        d = deals[inv["deal_id"]]
        # Never chase money nobody owes: a duplicate copy (R8) or an invoice with no won deal (R2).
        if inv["invoice_id"] in copies or not is_won(d, as_of):
            continue
        moves = by_invoice.get(inv["invoice_id"], [])
        total = inv["billed_amount"] + inv["tax_amount"]
        collectible, _ = collectible_range(inv, d, policy.amount_tolerance)  # overbilled part is R2's
        received = cash_received(inv, moves)
        outstanding = collectible - received
        if outstanding <= policy.amount_tolerance:
            continue
        days = max(0, (as_of - inv["due_date"]).days)
        critical = (
            inv["attempt_count"] >= policy.dunning_critical_attempts or days >= policy.dunning_critical_days_past_due
        )
        action = next_step(inv, d, moves)
        out.append(
            Finding(
                RULE_ID,
                OWNER,
                "invoice",
                inv["invoice_id"],
                d,
                "High" if critical else "Medium",
                outstanding,
                inv["currency"],
                compared={
                    "status": status,
                    "due_date": inv["due_date"],
                    "days_past_due": days,
                    "invoice_total": money(total),
                    "collectible_total": money(collectible),
                    "cash_received": money(received),
                    "outstanding": money(outstanding),
                    "attempt_count": inv["attempt_count"],
                    "last_failure_reason": inv["last_failure_reason"],
                    "critical_attempts": policy.dunning_critical_attempts,
                    "critical_days_past_due": policy.dunning_critical_days_past_due,
                    "contracted_mrr": d["contracted_mrr"],
                },
                sources=[
                    source("billing_invoices.csv", inv["invoice_id"], inv),
                    source("crm_deals.csv", d["deal_id"], d),
                ]
                + [source("bank_settlements.csv", s["settlement_id"], s) for s in moves],
                recommended_action=("Escalate today. " + action) if critical else action,
                extra={
                    "ticket": {
                        "queue": "billing_support",
                        "failure_reason": inv["last_failure_reason"],
                        "mrr_impact": d["contracted_mrr"],
                    }
                },
                exposure="collections",
            )
        )
    return out
