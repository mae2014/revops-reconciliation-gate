"""R4 — failed or past-due invoices, as a prioritized dunning queue."""

from __future__ import annotations

from .common import Context, Finding, source

OWNER = "Billing Support"
RULE_ID = "R4_FAILED_PAYMENT_DUNNING"

ACTIONS = {
    "card_declined": "Ask the customer for another card or a bank transfer; retry after confirmation.",
    "insufficient_funds": "Agree a payment date or plan with the customer before the next retry.",
    "expired_card": "Send the update-payment-method link; retry once the card is updated.",
    None: "Check the bank remittance with the customer and send a reminder with the payment details.",
}


def evaluate(ctx: Context) -> list[Finding]:
    ds, policy, as_of = ctx.ds, ctx.policy, ctx.as_of
    deals = ds.deals_by_id
    out = []
    for inv in ds.invoices.rows:
        if inv["status"] not in ("failed", "past_due"):
            continue
        d = deals[inv["deal_id"]]
        days = max(0, (as_of - inv["due_date"]).days)
        critical = (
            inv["attempt_count"] >= policy.dunning_critical_attempts or days >= policy.dunning_critical_days_past_due
        )
        action = ACTIONS[inv["last_failure_reason"]]
        out.append(
            Finding(
                RULE_ID,
                OWNER,
                "invoice",
                inv["invoice_id"],
                d,
                "High" if critical else "Medium",
                inv["billed_amount"] + inv["tax_amount"],
                inv["currency"],
                compared={
                    "status": inv["status"],
                    "due_date": inv["due_date"],
                    "days_past_due": days,
                    "attempt_count": inv["attempt_count"],
                    "last_failure_reason": inv["last_failure_reason"],
                    "critical_attempts": policy.dunning_critical_attempts,
                    "critical_days_past_due": policy.dunning_critical_days_past_due,
                    "contracted_mrr": d["contracted_mrr"],
                },
                sources=[
                    source("billing_invoices.csv", inv["invoice_id"], inv),
                    source("crm_deals.csv", d["deal_id"], d),
                ],
                recommended_action=("Escalate today. " + action) if critical else action,
                extra={
                    "ticket": {
                        "queue": "billing_support",
                        "failure_reason": inv["last_failure_reason"],
                        "mrr_impact": d["contracted_mrr"],
                    }
                },
            )
        )
    return out
