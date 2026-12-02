"""R1 — won deal never billed: no non-void invoice at all, although periods are due."""

from __future__ import annotations

from .common import Context, Finding, due_periods, expected_amount, is_won, source

OWNER = "Billing Lead"
RULE_ID = "R1_UNBILLED_WON"


def evaluate(ctx: Context) -> list[Finding]:
    ds, policy, as_of = ctx.ds, ctx.policy, ctx.as_of
    invoiced = {i["deal_id"] for i in ds.invoices.rows if i["status"] != "void"}
    out = []
    for d in ds.deals.rows:
        if not is_won(d, as_of) or d["deal_id"] in invoiced:
            continue
        due = due_periods(d, as_of, policy.max_days_close_to_invoice)
        if not due:
            continue
        per_period = expected_amount(d)
        out.append(
            Finding(
                RULE_ID,
                OWNER,
                "deal",
                d["deal_id"],
                d,
                "High",
                per_period * len(due),
                d["currency"],
                compared={
                    "close_date": d["close_date"],
                    "as_of_date": as_of,
                    "days_since_close": (as_of - d["close_date"]).days,
                    "max_days_close_to_invoice": policy.max_days_close_to_invoice,
                    "non_void_invoices": 0,
                    "billing_cycle": d["billing_cycle"],
                    "due_periods": len(due),
                    "first_due_period": due[0],
                    "last_due_period": due[-1],
                    "amount_per_period": per_period,
                },
                sources=[source("crm_deals.csv", d["deal_id"], d)],
                recommended_action=(
                    f"Invoice the {len(due)} due {d['billing_cycle']} period(s) of {d['deal_id']} "
                    "or record why billing is on hold."
                ),
                exposure="revenue_leakage",
            )
        )
    return out
