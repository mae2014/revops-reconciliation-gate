"""R2 — non-void invoice without a billing obligation, or whose currency or amount differs from the contract."""

from __future__ import annotations

from decimal import Decimal

from .common import Context, Finding, expected_amount, is_won, source
from .r8_duplicate_invoice import duplicate_copy_ids

OWNER = "Billing Lead"
RULE_ID = "R2_CONTRACT_INVOICE_MISMATCH"
HIGH_FROM, MEDIUM_FROM = Decimal("1000"), Decimal("100")
ACTIONS = {
    "no_billing_obligation": "Check the deal stage with Sales; if the deal is not won, void or credit the invoice.",
    "currency": "Reissue the invoice in the contract currency and void the wrong one.",
    "underbilled": "Credit and reissue the invoice at the contract amount; fix the price in billing.",
    "overbilled": "Credit and reissue the invoice at the contract amount; fix the price in billing.",
}
EXPOSURE = {
    "no_billing_obligation": "customer_liability",
    "currency": "to_verify",
    "underbilled": "revenue_leakage",
    "overbilled": "customer_liability",
}


def evaluate(ctx: Context) -> list[Finding]:
    ds, policy = ctx.ds, ctx.policy
    deals = ds.deals_by_id
    copies = duplicate_copy_ids(ds.invoices.rows)  # reported by R8, not twice
    paid_cash = {s["invoice_id"] for s in ds.settlements.rows if s["status"] == "settled" and s["invoice_id"]}
    out = []
    for inv in ds.invoices.rows:
        if inv["status"] == "void" or inv["invoice_id"] in copies:
            continue
        d = deals[inv["deal_id"]]
        expected = expected_amount(d)
        billed = inv["billed_amount"]
        currency = d["currency"]
        if not is_won(d, ctx.as_of):
            total = billed + inv["tax_amount"]
            issue, amount, currency = "no_billing_obligation", total, inv["currency"]
            severity = ctx.eur_band(total, currency)
        elif inv["currency"] != d["currency"]:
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
                currency,
                compared={
                    "issue": issue,
                    "deal_stage": d["stage"],
                    "deal_close_date": d["close_date"],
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
                recommended_action=ACTIONS[issue],
                # Without a won deal, money is owed back only once cash came in; before that the
                # invoice must be cancelled, which is a reconciliation still to complete.
                exposure=(
                    "to_verify"
                    if issue == "no_billing_obligation" and inv["invoice_id"] not in paid_cash
                    else EXPOSURE[issue]
                ),
            )
        )
    return out
