"""R6 — cash credited in another currency at an implicit rate away from the reference rate."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from .common import Context, Finding, source

OWNER = "Treasury"
RULE_ID = "R6_FX_RATE_DISCREPANCY"
HUNDRED = Decimal(100)


def evaluate(ctx: Context) -> list[Finding]:
    ds, fx, tol_pct = ctx.ds, ctx.fx, ctx.policy.fx_tolerance_pct
    invoices = {i["invoice_id"]: i for i in ds.invoices.rows}
    deals = ds.deals_by_id
    out = []
    for s in ds.settlements.rows:
        ic = s["instructed_currency"]
        if s["status"] != "settled" or not ic or ic == s["currency"] or not s["instructed_amount"]:
            continue
        day = s["settlement_date"]
        reference = fx.cross(s["currency"], ic, day)  # credited units per instructed unit
        implicit = s["settled_amount"] / s["instructed_amount"]
        deviation_pct = (implicit - reference) / reference * HUNDRED
        if abs(deviation_pct) <= tol_pct:
            continue
        amount = abs(s["instructed_amount"] - s["settled_amount"] / reference)
        inv = invoices.get(s["invoice_id"]) if s["invoice_id"] else None
        deal = deals[inv["deal_id"]] if inv else None
        sources = [source("bank_settlements.csv", s["settlement_id"], s)]
        if inv:
            sources.append(source("billing_invoices.csv", inv["invoice_id"], inv))
        for ccy in (s["currency"], ic):
            row = fx.row(ccy, day)
            if row:
                sources.append(source("fx_rates.csv", f"{day}/EUR/{ccy}", row))
        out.append(
            Finding(
                RULE_ID,
                OWNER,
                "settlement",
                s["settlement_id"],
                deal,
                ctx.eur_band(amount, ic),
                amount,
                ic,
                compared={
                    "settlement_date": day,
                    "instructed": f"{s['instructed_amount']} {ic}",
                    "credited": f"{s['settled_amount']} {s['currency']}",
                    "implicit_rate": implicit.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP),
                    "reference_rate": reference.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP),
                    "deviation_pct": deviation_pct.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP),
                    "fx_tolerance_pct": tol_pct,
                    "direction": "below_reference" if deviation_pct < 0 else "above_reference",
                },
                sources=sources,
                recommended_action=(
                    "Ask the bank for the conversion details and claim the difference, "
                    "or agree the rate source with the customer."
                    if deviation_pct < 0
                    else "Confirm the conversion with the bank: the customer may have overpaid."
                ),
                exposure="revenue_leakage" if deviation_pct < 0 else "customer_liability",
            )
        )
    return out
