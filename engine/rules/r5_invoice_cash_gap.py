"""R5 — invoice marked paid whose cash received, in the invoice currency, does not match.

Cash received is counted with the *instructed* amount of each movement, so an invoice paid in
another currency at a poor rate is still fully covered here; the conversion loss is R6's.
Cash in another currency with no instructed amount is converted at the reference rate, so a
customer who simply paid in the wrong currency is not reported as having paid nothing.
"""

from __future__ import annotations

from decimal import Decimal

from ..schema import Row
from .common import Context, Finding, collectible_range, is_won, money, source
from .r8_duplicate_invoice import duplicate_copy_ids

OWNER = "AR / Billing Ops"
RULE_ID = "R5_INVOICE_CASH_GAP"
ZERO = Decimal(0)
HUNDRED = Decimal(100)

CURRENCY_HOLD = (
    "Pause customer reminders. Check the invoice currency and reconcile payments before contacting the customer."
)
PAYMENT_HOLD = (
    "Pause customer reminders and retries. Reconcile payment status, currency and balance before any contact."
)
SEVERITY = {
    "paid_in_other_currency": "Low",
    "overpaid": "Medium",
    "no_cash": "High",
    "pending_only": "Low",
    "partial": "Medium",
}
EXPOSURE = {
    "paid_in_other_currency": "to_verify",
    "overpaid": "customer_liability",
    "no_cash": "revenue_leakage",
    "pending_only": "to_verify",
    "partial": "revenue_leakage",
}
ACTIONS = {
    "paid_in_other_currency": "Record the payment currency on the settlement and confirm the conversion "
    "with the customer; then close the invoice.",
    "overpaid": "Confirm the overpayment and refund or credit the customer.",
    "no_cash": "Reopen the invoice and trace the payment with the bank; chase the customer if none.",
    "pending_only": "Keep the invoice under watch until the pending debit settles.",
    "partial": "Reopen the invoice for the unpaid balance and contact the customer.",
}
CONTACTS_CUSTOMER = {"no_cash", "partial"}  # the situations whose next step asks for the missing money


def instructed(s: Row) -> tuple[str, Decimal]:
    if s["instructed_currency"]:
        return s["instructed_currency"], s["instructed_amount"]
    return s["currency"], s["settled_amount"]


def needs_payment_review(currency: str, moves: list[Row]) -> bool:
    """A linked payment is pending or in another currency. It guides the next step, never the amount."""
    for s in moves:
        effective, amount = instructed(s)
        if amount <= ZERO and s["settled_amount"] <= ZERO:
            continue
        if s["status"] == "pending" or (s["status"] == "settled" and effective != currency):
            return True
    return False


def contact_hold(inv: Row, deal: Row, moves: list[Row]) -> str | None:
    """The step that replaces a reminder or a retry in R4 and R5, or None when contact may go ahead."""
    if inv["currency"] != deal["currency"]:  # R2 disputes this invoice
        return CURRENCY_HOLD
    return PAYMENT_HOLD if needs_payment_review(inv["currency"], moves) else None


def next_step(situation: str, inv: Row, deal: Row, moves: list[Row]) -> str:
    hold = contact_hold(inv, deal, moves) if situation in CONTACTS_CUSTOMER else None
    return hold or ACTIONS[situation]


def evaluate(ctx: Context) -> list[Finding]:
    ds, tol = ctx.ds, ctx.policy.amount_tolerance
    deals = ds.deals_by_id
    by_invoice: dict[str, list[Row]] = {}
    for s in ds.settlements.rows:
        if s["invoice_id"]:
            by_invoice.setdefault(s["invoice_id"], []).append(s)
    copies = duplicate_copy_ids(ds.invoices.rows)
    out = []
    for inv in ds.invoices.rows:
        if inv["status"] != "paid":
            continue
        deal = deals[inv["deal_id"]]
        # One problem, one finding: a duplicate copy is R8's, an invoice with no won deal is R2's.
        if inv["invoice_id"] in copies or not is_won(deal, ctx.as_of):
            continue
        ccy = inv["currency"]
        moves = by_invoice.get(inv["invoice_id"], [])
        same = [(s, instructed(s)[1]) for s in moves if instructed(s)[0] == ccy]
        other = [s for s in moves if s["status"] == "settled" and instructed(s)[0] != ccy]
        settled = sum((a for s, a in same if s["status"] == "settled"), ZERO)
        pending = sum((a for s, a in same if s["status"] == "pending"), ZERO)
        converted = sum(
            (instructed(s)[1] / ctx.fx.cross(instructed(s)[0], ccy, s["settlement_date"]) for s in other), ZERO
        )
        total = inv["billed_amount"] + inv["tax_amount"]
        # lowest: the contract amount when R2 reports the invoice overbilled; highest: what was billed.
        lowest, highest = collectible_range(inv, deal, tol)
        gap = total - settled
        if abs(gap) <= tol:
            continue
        short = lowest - settled - converted  # still missing, against what the customer really owes
        over = highest - settled - converted  # negative: paid more than was billed
        remaining = gap - converted
        band = max(tol, total * ctx.policy.fx_tolerance_pct / HUNDRED)
        if other and abs(remaining) <= band:
            situation, amount = "paid_in_other_currency", abs(gap)
        elif over < -tol:
            situation, amount = "overpaid", -over
        elif short <= tol:
            continue  # paid at least the contract amount; the overbilled excess is R2's
        elif settled == 0 and pending == 0 and not other:
            situation, amount = "no_cash", short
        elif pending >= short - tol:
            situation, amount = "pending_only", short
        else:
            situation, amount = "partial", short
        out.append(
            Finding(
                RULE_ID,
                OWNER,
                "invoice",
                inv["invoice_id"],
                deal,
                SEVERITY[situation],
                amount,
                ccy,
                compared={
                    "situation": situation,
                    "invoice_total": money(total),
                    "settled_cash": money(settled),
                    "pending_cash": money(pending),
                    "gap": money(gap),
                    "other_currency_cash_converted": money(converted),
                    "remaining_gap": money(remaining),
                    "collectible_total": money(lowest),
                    "reversed_cash": money(sum((a for s, a in same if s["status"] == "reversed"), ZERO)),
                    "other_currency_movements": len(other),
                    "amount_tolerance": tol,
                },
                sources=[source("billing_invoices.csv", inv["invoice_id"], inv)]
                + [source("bank_settlements.csv", s["settlement_id"], s) for s in moves],
                recommended_action=next_step(situation, inv, deal, moves),
                exposure=EXPOSURE[situation],
            )
        )
    return out
