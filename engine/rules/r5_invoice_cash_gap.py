"""R5 — invoice marked paid whose settled cash, in the invoice currency, does not match."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from ..policy import Policy
from ..schema import Dataset
from .common import Finding, source

RULE_ID = "R5_INVOICE_CASH_GAP"


def evaluate(ds: Dataset, policy: Policy, as_of: date) -> list[Finding]:
    deals = ds.deals_by_id
    by_invoice: dict[str, list[dict]] = {}
    for s in ds.settlements.rows:
        if s["invoice_id"]:
            by_invoice.setdefault(s["invoice_id"], []).append(s)
    tol = policy.amount_tolerance
    out = []
    for inv in ds.invoices.rows:
        if inv["status"] != "paid":
            continue
        d = deals[inv["deal_id"]]
        moves = by_invoice.get(inv["invoice_id"], [])
        same_ccy = [s for s in moves if s["currency"] == inv["currency"]]
        settled = sum((s["settled_amount"] for s in same_ccy if s["status"] == "settled"), Decimal(0))
        pending = sum((s["settled_amount"] for s in same_ccy if s["status"] == "pending"), Decimal(0))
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
        out.append(Finding(
            RULE_ID, "invoice", inv["invoice_id"], d, severity, abs(gap), inv["currency"],
            compared={"situation": situation, "invoice_total": total, "settled_cash": settled,
                      "pending_cash": pending, "gap": gap,
                      "reversed_cash": sum((s["settled_amount"] for s in same_ccy if s["status"] == "reversed"),
                                           Decimal(0)),
                      "ignored_other_currency_movements": len(moves) - len(same_ccy),
                      "amount_tolerance": tol},
            sources=[source("billing_invoices.csv", inv["invoice_id"], inv)]
            + [source("bank_settlements.csv", s["settlement_id"], s) for s in moves],
            recommended_action={
                "no_cash": "Reopen the invoice and trace the payment with the bank; chase the customer if none.",
                "partial": "Reopen the invoice for the unpaid balance and contact the customer.",
                "pending_only": "Keep the invoice under watch until the pending debit settles.",
                "overpaid": "Confirm the overpayment and refund or credit the customer.",
            }[situation],
        ))
    return out
