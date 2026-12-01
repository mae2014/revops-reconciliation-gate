"""KPIs per currency and consolidated in EUR at the as_of closing rate.

Only reconciled rows count: an invoice issued in another currency than its contract is excluded
from billed figures and reported separately.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from .rules.common import Context, Finding, money
from .rules.r5_invoice_cash_gap import instructed
from .schema import Row

CURRENCIES = ("EUR", "USD", "GBP")
LEAKAGE_RULES = {
    "R1_UNBILLED_WON",
    "R2_CONTRACT_INVOICE_MISMATCH",
    "R3_UNAUTHORIZED_DISCOUNT",
    "R5_INVOICE_CASH_GAP",
    "R6_FX_RATE_DISCREPANCY",
}
AT_RISK_GROUPS = {
    "revenue_leakage_at_risk": LEAKAGE_RULES,
    "collections_at_risk": {"R4_FAILED_PAYMENT_DUNNING"},
    "unapplied_cash_amount": {"R7_UNAPPLIED_CASH"},
    "billing_integrity_at_risk": {"R8_DUPLICATE_INVOICE"},
}
ZERO = Decimal(0)
AMOUNT_KEYS = (
    "contracted_arr",
    "billed_arr",
    "arr_gap",
    "collected_cash",
    "billed_due_to_date",
    "collected_on_due_to_date",
    "collection_gap_to_date",
    "revenue_leakage_at_risk",
    "collections_at_risk",
    "unapplied_cash_amount",
    "billing_integrity_at_risk",
)


def _sum(findings: list[Finding], ccy: str, rules: set[str]) -> Decimal:
    return sum((money(f.amount_at_risk) for f in findings if f.currency == ccy and f.rule_id in rules), ZERO)


def compute(ctx: Context, findings: list[Finding]) -> dict[str, Any]:
    ds, as_of = ctx.ds, ctx.as_of
    deals = ds.deals_by_id
    invoices = {i["invoice_id"]: i for i in ds.invoices.rows}
    won = [d for d in ds.deals.rows if d["stage"] == "closed_won"]

    latest: dict[str, Row] = {}
    mismatched = dict.fromkeys(CURRENCIES, 0)
    for inv in ds.invoices.rows:
        if inv["status"] == "void":
            continue
        d = deals[inv["deal_id"]]
        if inv["currency"] != d["currency"]:
            mismatched[inv["currency"]] += 1
            continue
        key = (inv["billing_period_start"], inv["issue_date"], inv["invoice_id"])
        cur = latest.get(d["deal_id"])
        if cur is None or key > (cur["billing_period_start"], cur["issue_date"], cur["invoice_id"]):
            latest[d["deal_id"]] = inv

    applied = [s for s in ds.settlements.rows if s["status"] == "settled" and s["invoice_id"]]
    raw: dict[str, dict[str, Decimal | int]] = {}
    for c in CURRENCIES:
        due = {
            i["invoice_id"]
            for i in ds.invoices.rows
            if i["status"] != "void"
            and i["currency"] == c
            and i["due_date"] <= as_of
            and deals[i["deal_id"]]["currency"] == c
        }
        r: dict[str, Decimal | int] = {
            "contracted_arr": sum((d["contracted_mrr"] * 12 for d in won if d["currency"] == c), ZERO),
            "billed_arr": sum(
                (
                    inv["billed_amount"] * (12 if deals[k]["billing_cycle"] == "monthly" else 1)
                    for k, inv in latest.items()
                    if deals[k]["stage"] == "closed_won" and inv["currency"] == c
                ),
                ZERO,
            ),
            "collected_cash": sum((s["settled_amount"] for s in applied if s["currency"] == c), ZERO),
            "billed_due_to_date": sum((invoices[k]["billed_amount"] + invoices[k]["tax_amount"] for k in due), ZERO),
            "_collected_on_due": sum(
                (instructed(s)[1] for s in applied if s["invoice_id"] in due and instructed(s)[0] == c), ZERO
            ),
            "revenue_leakage_at_risk": _sum(findings, c, LEAKAGE_RULES),
            "collections_at_risk": _sum(findings, c, {"R4_FAILED_PAYMENT_DUNNING"}),
            "unapplied_cash_amount": _sum(findings, c, {"R7_UNAPPLIED_CASH"}),
            "unapplied_cash_count": sum(1 for f in findings if f.currency == c and f.rule_id == "R7_UNAPPLIED_CASH"),
            "billing_integrity_at_risk": _sum(findings, c, {"R8_DUPLICATE_INVOICE"}),
            "invoices_excluded_currency_mismatch": mismatched[c],
        }
        r["arr_gap"] = r["contracted_arr"] - r["billed_arr"]
        r["collected_on_due_to_date"] = r["_collected_on_due"]
        r["collection_gap_to_date"] = r["billed_due_to_date"] - r["_collected_on_due"]
        raw[c] = r

    def present(r: dict[str, Decimal | int]) -> dict[str, str | int | None]:
        out: dict[str, str | int | None] = {k: str(money(Decimal(r[k]))) for k in AMOUNT_KEYS}
        billed_due, collected = Decimal(r["billed_due_to_date"]), Decimal(r["_collected_on_due"])
        out["net_collection_rate_pct"] = str(money(collected / billed_due * 100)) if billed_due else None
        out["unapplied_cash_count"] = int(r["unapplied_cash_count"])
        out["invoices_excluded_currency_mismatch"] = int(r["invoices_excluded_currency_mismatch"])
        return out

    by_currency = {c: present(raw[c]) for c in CURRENCIES}
    total: dict[str, Decimal | int] = {}
    for c in CURRENCIES:
        for k, v in raw[c].items():
            # A currency the data never uses may have no rate (validation requires rates only for
            # used currencies), and its amounts are all zero: nothing to convert.
            add = ctx.fx.to_eur(v, c, as_of) if isinstance(v, Decimal) and v else v
            total[k] = total.get(k, ZERO if isinstance(v, Decimal) else 0) + add
    # At-risk totals are the sum of the register's own EUR lines, so the register always adds up
    # to the headline figures (converting per-currency totals would differ by rounding cents).
    for kpi, rules in AT_RISK_GROUPS.items():
        total[kpi] = sum((f.amount_eur for f in findings if f.rule_id in rules), ZERO)
    return {
        "reporting_currency": "EUR",
        "fx_closing_date": as_of.isoformat(),
        "fx_closing_rates": {c: str(ctx.fx.rate(c, as_of)) for c in CURRENCIES if c != "EUR" and ctx.fx.has(c, as_of)},
        "by_currency": by_currency,
        "consolidated_eur": present(total),
    }


DEFINITIONS = {
    "contracted_arr": "Sum of contracted_mrr x 12 over closed_won deals.",
    "billed_arr": "Latest non-void invoice of each closed_won deal, annualized (x12 if monthly, x1 if annual). "
    "Invoices whose currency differs from the contract are excluded.",
    "arr_gap": "contracted_arr - billed_arr.",
    "collected_cash": "Settled movements tied to an invoice, by currency credited.",
    "billed_due_to_date": (
        "Totals incl. tax of non-void invoices due on or before as_of_date, in the contract currency."
    ),
    "collected_on_due_to_date": "Cash received on invoices due to date, by instructed amount in the invoice currency.",
    "collection_gap_to_date": "billed_due_to_date - collected_on_due_to_date.",
    "net_collection_rate_pct": "Cash received on those invoices (instructed amount, invoice currency) / "
    "billed_due_to_date x 100. Null when nothing is due.",
    "revenue_leakage_at_risk": "Sum of amount_at_risk for R1, R2, R3, R5 and R6. An exposure to verify, not a loss.",
    "collections_at_risk": "Sum of amount_at_risk for R4 (failed or past-due invoices).",
    "unapplied_cash_amount": "Sum of amount_at_risk for R7 (settled cash with no invoice).",
    "billing_integrity_at_risk": "Sum of amount_at_risk for R8 (duplicate invoices: customer over-billing risk).",
    "consolidated_eur": "Each currency converted at the fx_rates closing rate on as_of_date, then summed. "
    "At-risk totals are the sum of the findings' own EUR amounts, so they match the register to the cent.",
}
