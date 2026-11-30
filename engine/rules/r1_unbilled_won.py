"""R1 — closed_won deal with no non-void invoice after the allowed delay."""

from __future__ import annotations

from datetime import date

from ..policy import Policy
from ..schema import Dataset
from .common import Finding, expected_amount, source

RULE_ID = "R1_UNBILLED_WON"


def evaluate(ds: Dataset, policy: Policy, as_of: date) -> list[Finding]:
    invoiced = {i["deal_id"] for i in ds.invoices.rows if i["status"] != "void"}
    out = []
    for d in ds.deals.rows:
        if d["stage"] != "closed_won" or d["deal_id"] in invoiced:
            continue
        days = (as_of - d["close_date"]).days
        if days <= policy.max_days_close_to_invoice:
            continue
        out.append(Finding(
            RULE_ID, "deal", d["deal_id"], d, "High", expected_amount(d), d["currency"],
            compared={"close_date": d["close_date"], "as_of_date": as_of, "days_since_close": days,
                      "max_days_close_to_invoice": policy.max_days_close_to_invoice,
                      "non_void_invoices": 0, "billing_cycle": d["billing_cycle"],
                      "first_period_amount": expected_amount(d)},
            sources=[source("crm_deals.csv", d["deal_id"], d)],
            recommended_action=(f"Issue the first {d['billing_cycle']} invoice for {d['deal_id']} "
                                "or record why billing is on hold."),
        ))
    return out
