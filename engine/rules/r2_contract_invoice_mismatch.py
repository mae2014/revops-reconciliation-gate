"""R2 — non-void invoice whose amount or currency differs from the contract."""

from __future__ import annotations

from decimal import Decimal

from .common import Context, Finding, expected_amount, source
from .r8_duplicate_invoice import duplicate_copy_ids

OWNER = "Billing Lead"
RULE_ID = "R2_CONTRACT_INVOICE_MISMATCH"
HIGH_FROM, MEDIUM_FROM = Decimal("1000"), Decimal("100")


def evaluate(ctx: Context) -> list[Finding]:
    ds, policy = ctx.ds, ctx.policy
    deals = ds.deals_by_id
    copies = duplicate_copy_ids(ds.invoices.rows)  # reported by R8, not twice
    out = []
    for inv in ds.invoices.rows:
        if inv["status"] == "void" or inv["invoice_id"] in copies:
            continue
        d = deals[inv["deal_id"]]
        expected = expected_amount(d)
        billed = inv["billed_amount"]
        if inv["currency"] != d["currency"]:
            severity, amount, issue = "High", expected, "currency"
        else:
            diff = abs(billed - expected)
            if diff <= policy.amount_tolerance:
                continue
            severity = "High" if diff >= HIGH_FROM else "Medium" if diff >= MEDIUM_FROM else "Low"
            amount, issue = diff, ("underbilled" if billed < expected else "overbilled")
        out.append(
            Finding(
                RULE_ID,
                OWNER,
                "invoice",
                inv["invoice_id"],
                d,
                severity,
                amount,
                d["currency"],
                compared={
                    "issue": issue,
                    "billed_amount": billed,
                    "invoice_currency": inv["currency"],
                    "expected_amount": expected,
                    "contract_currency": d["currency"],
                    "contracted_mrr": d["contracted_mrr"],
                    "billing_cycle": d["billing_cycle"],
                    "amount_tolerance": policy.amount_tolerance,
                },
                sources=[
                    source("billing_invoices.csv", inv["invoice_id"], inv),
                    source("crm_deals.csv", d["deal_id"], d),
                ],
                recommended_action=(
                    "Reissue the invoice in the contract currency and void the wrong one."
                    if issue == "currency"
                    else "Credit and reissue the invoice at the contract amount; fix the price in billing."
                ),
            )
        )
    return out
