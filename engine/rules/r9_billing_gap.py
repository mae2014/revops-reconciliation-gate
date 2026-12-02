"""R9 — won deal billed at least once, with due periods left unbilled (billing stopped or skipped)."""

from __future__ import annotations

from .common import Context, Finding, due_periods, expected_amount, is_won, month, source

OWNER = "Billing Lead"
RULE_ID = "R9_BILLING_GAP"
MAX_LISTED = 24  # periods listed in the evidence; the count and amount always cover all of them


def evaluate(ctx: Context) -> list[Finding]:
    ds, policy, as_of = ctx.ds, ctx.policy, ctx.as_of
    billed: dict[str, set[tuple[int, int]]] = {}
    for inv in ds.invoices.rows:
        if inv["status"] != "void":
            billed.setdefault(inv["deal_id"], set()).add(month(inv["billing_period_start"]))
    out = []
    for d in ds.deals.rows:
        months = billed.get(d["deal_id"])
        if not months or not is_won(d, as_of):  # never billed at all is R1
            continue
        due = due_periods(d, as_of, policy.max_days_close_to_invoice)
        missing = [p for p in due if month(p) not in months]
        if not missing:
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
                per_period * len(missing),
                d["currency"],
                compared={
                    "close_date": d["close_date"],
                    "as_of_date": as_of,
                    "billing_cycle": d["billing_cycle"],
                    "due_periods": len(due),
                    "billed_periods": len(due) - len(missing),
                    "unbilled_periods": len(missing),
                    "unbilled_period_starts": missing[:MAX_LISTED],
                    "amount_per_period": per_period,
                    "max_days_close_to_invoice": policy.max_days_close_to_invoice,
                },
                sources=[source("crm_deals.csv", d["deal_id"], d)]
                + [
                    source("billing_invoices.csv", i["invoice_id"], i)
                    for i in ds.invoices.rows
                    if i["deal_id"] == d["deal_id"] and i["status"] != "void"
                ],
                recommended_action=(
                    f"Invoice the {len(missing)} unbilled period(s) of {d['deal_id']}, "
                    "or record the cancellation or pause in the CRM."
                ),
                exposure="revenue_leakage",
            )
        )
    return out
