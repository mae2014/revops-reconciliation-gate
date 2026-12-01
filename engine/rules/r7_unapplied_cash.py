"""R7 — settled cash not tied to any invoice."""

from __future__ import annotations

from .common import Context, Finding, source

OWNER = "AR / Billing Ops"
RULE_ID = "R7_UNAPPLIED_CASH"


def evaluate(ctx: Context) -> list[Finding]:
    out = []
    for s in ctx.ds.settlements.rows:
        if s["status"] != "settled" or s["invoice_id"]:
            continue
        out.append(
            Finding(
                RULE_ID,
                OWNER,
                "settlement",
                s["settlement_id"],
                None,
                ctx.eur_band(s["settled_amount"], s["currency"]),
                s["settled_amount"],
                s["currency"],
                compared={
                    "settlement_date": s["settlement_date"],
                    "settled_amount": s["settled_amount"],
                    "currency": s["currency"],
                    "payment_method": s["payment_method"],
                    "days_unapplied": (ctx.as_of - s["settlement_date"]).days,
                },
                sources=[source("bank_settlements.csv", s["settlement_id"], s)],
                recommended_action=(
                    "Identify the payer from the bank remittance and apply the cash to the right invoice."
                ),
            )
        )
    return out
