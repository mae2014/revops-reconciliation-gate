"""R3 — signed deal with a discount above the cap and no approved exception."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from .common import Context, Finding, is_won, source

OWNER = "VP Sales"
RULE_ID = "R3_UNAUTHORIZED_DISCOUNT"
HUNDRED = Decimal(100)


def evaluate(ctx: Context) -> list[Finding]:
    ds, policy = ctx.ds, ctx.policy
    cap = policy.max_discount_pct_without_approval
    out = []
    for d in ds.deals.rows:
        disc = d["discount_pct"]
        if not is_won(d, ctx.as_of) or disc <= cap or d["approval_status"] == "approved":
            continue
        if disc < HUNDRED:
            list_mrr = d["contracted_mrr"] / (1 - disc / HUNDRED)
            amount = 12 * list_mrr * (disc - cap) / HUNDRED
            list_text: object = list_mrr.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        else:  # list price cannot be derived from a 100 % discount
            amount, list_text = Decimal(0), "undefined (100% discount)"
        out.append(
            Finding(
                RULE_ID,
                OWNER,
                "deal",
                d["deal_id"],
                d,
                "High" if d["approval_status"] == "rejected" else "Medium",
                amount,
                d["currency"],
                compared={
                    "discount_pct": disc,
                    "cap_pct": cap,
                    "excess_pct": disc - cap,
                    "approval_status": d["approval_status"],
                    "contracted_mrr": d["contracted_mrr"],
                    "derived_list_mrr": list_text,
                },
                sources=[source("crm_deals.csv", d["deal_id"], d)],
                recommended_action=(
                    "Discount was rejected but the deal was signed: escalate to the VP Sales "
                    "and decide whether to amend the contract."
                    if d["approval_status"] == "rejected"
                    else "Obtain and record a VP approval, or amend the contract to the cap."
                ),
                exposure="revenue_leakage",
            )
        )
    return out
