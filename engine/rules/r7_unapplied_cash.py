"""R7 — settled cash not applied to a valid invoice: no invoice, a void one, or one not yet issued."""

from __future__ import annotations

from .common import Context, Finding, source

OWNER = "AR / Billing Ops"
RULE_ID = "R7_UNAPPLIED_CASH"
ACTIONS = {
    "no_invoice": "Identify the payer from the bank remittance and apply the cash to the right invoice.",
    "void_invoice": "The cash was applied to a void invoice: apply it to the live invoice or refund it.",
    "invoice_not_issued": "The cash arrived before its invoice was issued: hold it as a prepayment and apply it.",
}


def evaluate(ctx: Context) -> list[Finding]:
    invoices = {i["invoice_id"]: i for i in ctx.ds.invoices.rows}  # issued on or before as_of
    out = []
    for s in ctx.ds.settlements.rows:
        if s["status"] != "settled":
            continue
        inv = invoices.get(s["invoice_id"]) if s["invoice_id"] else None
        if not s["invoice_id"]:
            reason = "no_invoice"
        elif inv is None:
            reason = "invoice_not_issued"
        elif inv["status"] == "void":
            reason = "void_invoice"
        else:
            continue
        sources = [source("bank_settlements.csv", s["settlement_id"], s)]
        if inv is not None:
            sources.append(source("billing_invoices.csv", inv["invoice_id"], inv))
        out.append(
            Finding(
                RULE_ID,
                OWNER,
                "settlement",
                s["settlement_id"],
                ctx.ds.deals_by_id.get(inv["deal_id"]) if inv is not None else None,
                ctx.eur_band(s["settled_amount"], s["currency"]),
                s["settled_amount"],
                s["currency"],
                compared={
                    "reason": reason,
                    "invoice_id": s["invoice_id"] or None,
                    "settlement_date": s["settlement_date"],
                    "settled_amount": s["settled_amount"],
                    "currency": s["currency"],
                    "payment_method": s["payment_method"],
                    "days_unapplied": (ctx.as_of - s["settlement_date"]).days,
                },
                sources=sources,
                recommended_action=ACTIONS[reason],
                exposure="unapplied_cash",
            )
        )
    return out
