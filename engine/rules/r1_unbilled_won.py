"""R1 — won deal never billed: no non-void invoice at all, although periods are due."""

from __future__ import annotations

from .common import Context, Finding, due_period_count, expected_amount, is_won, period_start, source

OWNER = "Billing Lead"
RULE_ID = "R1_UNBILLED_WON"


def evaluate(ctx: Context) -> list[Finding]:
    ds, policy, as_of = ctx.ds, ctx.policy, ctx.as_of
    invoiced = {i["deal_id"] for i in ds.invoices.rows if i["status"] != "void"}
    out = []
    for d in ds.deals.rows:
        if not is_won(d, as_of) or d["deal_id"] in invoiced:
            continue
        n_due = due_period_count(d, as_of, policy.max_days_close_to_invoice)
        if not n_due:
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
                per_period * n_due,
                d["currency"],
                compared={
                    "close_date": d["close_date"],
                    "as_of_date": as_of,
                    "days_since_close": (as_of - d["close_date"]).days,
                    "max_days_close_to_invoice": policy.max_days_close_to_invoice,
                    "non_void_invoices": 0,
                    "billing_cycle": d["billing_cycle"],
                    "due_periods": n_due,
                    "first_due_period": period_start(d, 0),
                    "last_due_period": period_start(d, n_due - 1),
                    "amount_per_period": per_period,
                },
                sources=[source("crm_deals.csv", d["deal_id"], d)],
                recommended_action=(
                    f"Invoice the {n_due} due {d['billing_cycle']} period(s) of {d['deal_id']} "
                    "or record why billing is on hold."
                ),
                exposure="revenue_leakage",
            )
        )
    return out
