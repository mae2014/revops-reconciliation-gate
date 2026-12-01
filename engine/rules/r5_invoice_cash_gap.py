"""R5 — invoice marked paid whose cash received, in the invoice currency, does not match.

Cash received is counted with the *instructed* amount of each movement, so an invoice paid in
another currency at a poor rate is still fully covered here; the conversion loss is R6's.
"""

from __future__ import annotations

from decimal import Decimal

from ..schema import Row
from .common import Context, Finding, money, source

OWNER = "AR / Billing Ops"
RULE_ID = "R5_INVOICE_CASH_GAP"
ZERO = Decimal(0)


def instructed(s: Row) -> tuple[str, Decimal]:
    if s["instructed_currency"]:
        return s["instructed_currency"], s["instructed_amount"]
    return s["currency"], s["settled_amount"]


def evaluate(ctx: Context) -> list[Finding]:
    ds, tol = ctx.ds, ctx.policy.amount_tolerance
    deals = ds.deals_by_id
    by_invoice: dict[str, list[Row]] = {}
    for s in ds.settlements.rows:
        if s["invoice_id"]:
            by_invoice.setdefault(s["invoice_id"], []).append(s)
    out = []
    for inv in ds.invoices.rows:
        if inv["status"] != "paid":
            continue
        d = deals[inv["deal_id"]]
        moves = by_invoice.get(inv["invoice_id"], [])
        same = [(s, instructed(s)[1]) for s in moves if instructed(s)[0] == inv["currency"]]
        settled = sum((a for s, a in same if s["status"] == "settled"), ZERO)
        pending = sum((a for s, a in same if s["status"] == "pending"), ZERO)
        total = inv["billed_amount"] + inv["tax_amount"]
        gap = total - settled
        if abs(gap) <= tol:
            continue
        if gap < 0:
            severity, situation = "Medium", "overpaid"
        elif settled == 0 and pending == 0:
            severity, situation = "High", "no_cash"
        elif pending >= gap - tol:
            severity, situation = "Low", "pending_only"
        else:
            severity, situation = "Medium", "partial"
        out.append(
            Finding(
                RULE_ID,
                OWNER,
                "invoice",
                inv["invoice_id"],
                d,
                severity,
                abs(gap),
                inv["currency"],
                compared={
                    "situation": situation,
                    "invoice_total": money(total),
                    "settled_cash": money(settled),
                    "pending_cash": money(pending),
                    "gap": money(gap),
                    "reversed_cash": money(sum((a for s, a in same if s["status"] == "reversed"), ZERO)),
                    "ignored_other_currency_movements": len(moves) - len(same),
                    "amount_tolerance": tol,
                },
                sources=[source("billing_invoices.csv", inv["invoice_id"], inv)]
                + [source("bank_settlements.csv", s["settlement_id"], s) for s in moves],
                recommended_action={
                    "no_cash": "Reopen the invoice and trace the payment with the bank; chase the customer if none.",
                    "partial": "Reopen the invoice for the unpaid balance and contact the customer.",
                    "pending_only": "Keep the invoice under watch until the pending debit settles.",
                    "overpaid": "Confirm the overpayment and refund or credit the customer.",
                }[situation],
            )
        )
    return out
