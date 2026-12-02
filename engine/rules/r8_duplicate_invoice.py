"""R8 — the same deal billed twice for the same period and amount."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from ..schema import Row
from .common import Context, Finding, source

OWNER = "Billing Lead"
RULE_ID = "R8_DUPLICATE_INVOICE"


def duplicate_groups(invoices: list[Row]) -> list[tuple[Row, list[Row]]]:
    """(original, copies) for every deal, period and amount billed more than once (non-void only)."""
    groups: dict[tuple[str, date, Decimal], list[Row]] = {}
    for inv in invoices:
        if inv["status"] != "void":
            groups.setdefault((inv["deal_id"], inv["billing_period_start"], inv["billed_amount"]), []).append(inv)
    out = []
    for copies in groups.values():
        if len(copies) >= 2:
            first, *dups = sorted(copies, key=lambda i: (i["issue_date"], i["invoice_id"]))
            out.append((first, dups))
    return out


def duplicate_copy_ids(invoices: list[Row]) -> set[str]:
    """Invoice ids flagged by R8 as copies: R2 leaves them out so one problem is counted once."""
    return {dup["invoice_id"] for _, dups in duplicate_groups(invoices) for dup in dups}


def evaluate(ctx: Context) -> list[Finding]:
    deals = ctx.ds.deals_by_id
    out = []
    for first, dups in duplicate_groups(ctx.ds.invoices.rows):
        for dup in dups:
            total = dup["billed_amount"] + dup["tax_amount"]
            out.append(
                Finding(
                    RULE_ID,
                    OWNER,
                    "invoice",
                    dup["invoice_id"],
                    deals[dup["deal_id"]],
                    ctx.eur_band(total, dup["currency"]),
                    total,
                    dup["currency"],
                    compared={
                        "original_invoice": first["invoice_id"],
                        "original_issue_date": first["issue_date"],
                        "duplicate_issue_date": dup["issue_date"],
                        "billing_period_start": dup["billing_period_start"],
                        "billed_amount": dup["billed_amount"],
                        "duplicate_status": dup["status"],
                    },
                    sources=[
                        source("billing_invoices.csv", first["invoice_id"], first),
                        source("billing_invoices.csv", dup["invoice_id"], dup),
                    ],
                    recommended_action=(
                        "Void the duplicate before the customer pays it."
                        if dup["status"] != "paid"
                        else "Refund or credit the duplicate payment and void the duplicate."
                    ),
                    exposure="duplicate_billing",
                )
            )
    return out
