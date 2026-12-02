"""R9 — won deal billed at least once, with due periods left unbilled (billing stopped or skipped)."""

from __future__ import annotations

from datetime import date

from .common import Context, Finding, due_period_count, expected_amount, is_won, period_index, period_start, source

OWNER = "Billing Lead"
RULE_ID = "R9_BILLING_GAP"
MAX_LISTED = 24  # periods listed in the evidence; the count and amount always cover all of them


def evaluate(ctx: Context) -> list[Finding]:
    ds, policy, as_of = ctx.ds, ctx.policy, ctx.as_of
    billed: dict[str, set[date]] = {}
    for inv in ds.invoices.rows:
        if inv["status"] != "void":
            billed.setdefault(inv["deal_id"], set()).add(inv["billing_period_start"])
    out = []
    for d in ds.deals.rows:
        starts = billed.get(d["deal_id"])
        if not starts or not is_won(d, as_of):  # never billed at all is R1
            continue
        n_due = due_period_count(d, as_of, policy.max_days_close_to_invoice)
        # Work from the invoices, not the calendar: cost grows with invoices, never with the age of the deal.
        billed_k = {k for when in starts if (k := period_index(d, when)) is not None and k < n_due}
        n_missing = n_due - len(billed_k)
        if not n_missing:
            continue
        listed: list[date] = []
        k = 0
        while len(listed) < min(MAX_LISTED, n_missing):
            if k not in billed_k:
                listed.append(period_start(d, k))
            k += 1
        per_period = expected_amount(d)
        out.append(
            Finding(
                RULE_ID,
                OWNER,
                "deal",
                d["deal_id"],
                d,
                "High",
                per_period * n_missing,
                d["currency"],
                compared={
                    "close_date": d["close_date"],
                    "as_of_date": as_of,
                    "billing_cycle": d["billing_cycle"],
                    "due_periods": n_due,
                    "billed_periods": len(billed_k),
                    "unbilled_periods": n_missing,
                    "unbilled_period_starts": listed,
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
                    f"Invoice the {n_missing} unbilled period(s) of {d['deal_id']}, "
                    "or record the cancellation or pause in the CRM."
                ),
                exposure="revenue_leakage",
            )
        )
    return out
