"""Per-currency KPIs, from reconciled rows only. No FX conversion in v1."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from .rules.common import Finding, money
from .schema import Dataset

CURRENCIES = ("EUR", "USD", "GBP")
LEAKAGE_RULES = {"R1_UNBILLED_WON", "R2_CONTRACT_INVOICE_MISMATCH", "R3_UNAUTHORIZED_DISCOUNT",
                 "R5_INVOICE_CASH_GAP"}
COLLECTION_RULES = {"R4_FAILED_PAYMENT_DUNNING"}
ZERO = Decimal(0)


def compute(ds: Dataset, findings: list[Finding], as_of: date) -> dict[str, dict[str, str | int | None]]:
    deals = ds.deals_by_id
    invoices = {i["invoice_id"]: i for i in ds.invoices.rows}
    won = [d for d in ds.deals.rows if d["stage"] == "closed_won"]

    latest: dict[str, dict] = {}
    mismatched: dict[str, int] = {c: 0 for c in CURRENCIES}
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

    out: dict[str, dict] = {}
    for c in CURRENCIES:
        contracted = sum((d["contracted_mrr"] * 12 for d in won if d["currency"] == c), ZERO)
        billed_arr = sum((inv["billed_amount"] * (12 if deals[did]["billing_cycle"] == "monthly" else 1)
                          for did, inv in latest.items()
                          if deals[did]["stage"] == "closed_won" and inv["currency"] == c), ZERO)
        reconciled = [s for s in ds.settlements.rows
                      if s["status"] == "settled" and s["invoice_id"] and s["currency"] == c
                      and invoices[s["invoice_id"]]["currency"] == c]
        collected = sum((s["settled_amount"] for s in reconciled), ZERO)
        due_invoices = {i["invoice_id"] for i in ds.invoices.rows
                        if i["status"] != "void" and i["currency"] == c and i["due_date"] <= as_of
                        and deals[i["deal_id"]]["currency"] == c}
        billed_due = sum((invoices[k]["billed_amount"] + invoices[k]["tax_amount"] for k in due_invoices), ZERO)
        collected_due = sum((s["settled_amount"] for s in reconciled if s["invoice_id"] in due_invoices), ZERO)
        unapplied = [s for s in ds.settlements.rows
                     if s["status"] == "settled" and not s["invoice_id"] and s["currency"] == c]
        leakage = sum((f.amount_at_risk for f in findings if f.currency == c and f.rule_id in LEAKAGE_RULES), ZERO)
        collections = sum((f.amount_at_risk for f in findings
                           if f.currency == c and f.rule_id in COLLECTION_RULES), ZERO)
        out[c] = {
            "contracted_arr": str(money(contracted)),
            "billed_arr": str(money(billed_arr)),
            "arr_gap": str(money(contracted - billed_arr)),
            "collected_cash": str(money(collected)),
            "billed_due_to_date": str(money(billed_due)),
            "net_collection_rate_pct": (str(money(collected_due / billed_due * 100)) if billed_due else None),
            "revenue_leakage_at_risk": str(money(leakage)),
            "collections_at_risk": str(money(collections)),
            "unapplied_cash_amount": str(money(sum((s["settled_amount"] for s in unapplied), ZERO))),
            "unapplied_cash_count": len(unapplied),
            "invoices_excluded_currency_mismatch": mismatched[c],
        }
    return out


DEFINITIONS = {
    "contracted_arr": "Sum of contracted_mrr x 12 over closed_won deals in this currency.",
    "billed_arr": "Latest non-void invoice of each closed_won deal, annualized (x12 if monthly, x1 if annual). "
                  "Invoices whose currency differs from the contract are excluded.",
    "arr_gap": "contracted_arr - billed_arr.",
    "collected_cash": "Settled movements tied to an invoice of the same currency.",
    "billed_due_to_date": "Totals incl. tax of non-void invoices due on or before as_of_date, in the contract currency.",
    "net_collection_rate_pct": "Collected cash on those invoices / billed_due_to_date x 100. Null when nothing is due.",
    "revenue_leakage_at_risk": "Sum of amount_at_risk for R1, R2, R3 and R5. An exposure to verify, not a loss.",
    "collections_at_risk": "Sum of amount_at_risk for R4 (failed or past-due invoices).",
    "unapplied_cash_amount": "Settled movements with no invoice_id. Known gap: no rule covers them in v1.",
    "unapplied_cash_count": "Number of those movements.",
    "invoices_excluded_currency_mismatch": "Non-void invoices issued in this currency on a contract in another one.",
}
