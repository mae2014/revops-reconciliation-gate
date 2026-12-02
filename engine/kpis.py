"""KPIs per currency and consolidated in EUR at the as_of closing rate.

Only reconciled rows count: an invoice issued in another currency than its contract is excluded
from billed figures and reported separately.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from .rules.common import Context, Finding, add_months, is_won, money
from .rules.r5_invoice_cash_gap import instructed
from .rules.r8_duplicate_invoice import duplicate_copy_ids
from .schema import Row

CURRENCIES = ("EUR", "USD", "GBP")
# One KPI per exposure (contracts/README.md): money owed to the company is never added to money it owes.
EXPOSURE_KPIS = {
    "revenue_leakage": "revenue_leakage_at_risk",
    "customer_liability": "customer_liability_at_risk",
    "to_verify": "to_verify_amount",
    "collections": "collections_at_risk",
    "unapplied_cash": "unapplied_cash_amount",
    "duplicate_billing": "billing_integrity_at_risk",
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
    *EXPOSURE_KPIS.values(),
)


def _sum(findings: list[Finding], ccy: str, exposure: str) -> Decimal:
    return sum((money(f.amount_at_risk) for f in findings if f.currency == ccy and f.exposure == exposure), ZERO)


def compute(ctx: Context, findings: list[Finding]) -> dict[str, Any]:
    ds, as_of = ctx.ds, ctx.as_of
    deals = ds.deals_by_id
    invoices = {i["invoice_id"]: i for i in ds.invoices.rows}
    won = [d for d in ds.deals.rows if is_won(d, as_of)]
    won_ids = {d["deal_id"] for d in won}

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

    # Cash on a void or not-yet-issued invoice is unapplied (R7): it is not collected on an invoice.
    applied = [
        s
        for s in ds.settlements.rows
        if s["status"] == "settled" and s["invoice_id"] in invoices and invoices[s["invoice_id"]]["status"] != "void"
    ]
    # Duplicate copies (R8) and invoices without a won deal (R2) are not money the customer owes.
    not_owed = duplicate_copy_ids(ds.invoices.rows) | {
        i["invoice_id"] for i in ds.invoices.rows if i["deal_id"] not in won_ids
    }
    raw: dict[str, dict[str, Decimal | int]] = {}
    for c in CURRENCIES:
        due = {
            i["invoice_id"]
            for i in ds.invoices.rows
            if i["status"] != "void"
            and i["invoice_id"] not in not_owed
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
                    if k in won_ids and inv["currency"] == c and _running(inv, deals[k], as_of)
                ),
                ZERO,
            ),
            "collected_cash": sum((s["settled_amount"] for s in applied if s["currency"] == c), ZERO),
            "billed_due_to_date": sum((invoices[k]["billed_amount"] + invoices[k]["tax_amount"] for k in due), ZERO),
            "_collected_on_due": sum(
                (instructed(s)[1] for s in applied if s["invoice_id"] in due and instructed(s)[0] == c), ZERO
            ),
            **{kpi: _sum(findings, c, exposure) for exposure, kpi in EXPOSURE_KPIS.items()},
            "unapplied_cash_count": sum(1 for f in findings if f.currency == c and f.rule_id == "R7_UNAPPLIED_CASH"),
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
    for exposure, kpi in EXPOSURE_KPIS.items():
        total[kpi] = sum((f.amount_eur for f in findings if f.exposure == exposure), ZERO)
    return {
        "reporting_currency": "EUR",
        "fx_closing_date": as_of.isoformat(),
        "fx_closing_rates": {c: str(ctx.fx.rate(c, as_of)) for c in CURRENCIES if c != "EUR" and ctx.fx.has(c, as_of)},
        "by_currency": by_currency,
        "consolidated_eur": present(total),
    }


def _running(inv: Row, deal: Row, as_of: date) -> bool:
    """The invoice's billing period is still running on as_of (not an old invoice of a stopped deal)."""
    months = 12 if deal["billing_cycle"] == "annual" else 1
    return add_months(inv["billing_period_start"], months) > as_of


DEFINITIONS = {
    "contracted_arr": "Sum of contracted_mrr x 12 over deals won on as_of_date.",
    "billed_arr": "Latest non-void invoice of each won deal, annualized (x12 if monthly, x1 if annual), counted "
    "only if its billing period is still running on as_of_date. Invoices whose currency differs from the "
    "contract are excluded.",
    "arr_gap": "contracted_arr - billed_arr.",
    "collected_cash": "Settled movements applied to a live invoice, by currency credited. Cash on a void or "
    "not-yet-issued invoice is unapplied cash (R7), not collected cash.",
    "billed_due_to_date": (
        "Totals incl. tax of non-void invoices due on or before as_of_date, in the contract currency. Duplicate "
        "copies (R8) and invoices without a won deal (R2) are excluded: the customer does not owe them."
    ),
    "collected_on_due_to_date": "Cash received on invoices due to date, by instructed amount in the invoice currency.",
    "collection_gap_to_date": "billed_due_to_date - collected_on_due_to_date.",
    "net_collection_rate_pct": "Cash received on those invoices (instructed amount, invoice currency) / "
    "billed_due_to_date x 100. Null when nothing is due.",
    "revenue_leakage_at_risk": "Findings with exposure revenue_leakage: money the company should have billed or "
    "collected (R1, R9, R3, R2 underbilled, R5 no_cash and partial, R6 below reference). To verify, not a loss.",
    "customer_liability_at_risk": "Findings with exposure customer_liability: money the company may owe back "
    "(R2 overbilled, or without obligation once cash came in, R5 overpaid, R6 above reference).",
    "to_verify_amount": "Findings with exposure to_verify: incomplete reconciliations whose direction is not known "
    "yet (R2 wrong currency, or without obligation before any cash, R5 pending or paid in another currency).",
    "collections_at_risk": "Findings with exposure collections: outstanding amounts of unpaid due invoices (R4).",
    "unapplied_cash_amount": "Findings with exposure unapplied_cash: settled cash not applied to a valid invoice (R7).",
    "billing_integrity_at_risk": "Findings with exposure duplicate_billing: periods billed twice (R8).",
    "consolidated_eur": "Each currency converted at the fx_rates closing rate on as_of_date, then summed. "
    "At-risk totals are the sum of the findings' own EUR amounts, so they match the register to the cent.",
}
