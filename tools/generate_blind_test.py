#!/usr/bin/env python3
"""Blind validation dataset generator for the RevOps Reconciliation Gate.

Independent author, written from contracts/README.md and the *.contract.json files only.
No engine code is imported or executed. Ground truth is computed here, from the README's
definitions, by an independent reference evaluator (`evaluate`) and cross-checked against
the hand-written expectations attached to every scenario (`G.expect`).

Usage: python generate_blind_test.py [OUTPUT_DIR]
Default OUTPUT_DIR: <parent of this script's folder>/blind_test_data

Deterministic: no randomness, no clock, stdlib only. CSV: UTF-8 without BOM, "\n" endings.
"""
from __future__ import annotations

import calendar
import csv
import hashlib
import json
import re
import sys
from math import gcd
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, getcontext
from pathlib import Path

getcontext().prec = 50

AS_OF = date(2027, 1, 31)
CENT = Decimal("0.01")
ZERO = Decimal("0")

POLICY = [
    # policy_key, value, unit, owner, description
    ("max_discount_pct_without_approval", "18", "percent", "VP Sales",
     "Highest discount a deal may carry without an approved discount request"),
    ("max_days_close_to_invoice", "5", "days", "Billing Lead",
     "Days allowed to invoice a billing period after it starts"),
    ("dunning_critical_attempts", "3", "attempts", "Billing Support",
     "Collection attempts from which a dunning case is critical"),
    ("dunning_critical_days_past_due", "10", "days", "Billing Support",
     "Days past due from which a dunning case is critical"),
    ("amount_tolerance", "0.05", "currency_amount", "AR / Billing Ops",
     "Absolute tolerance for amount comparisons in the invoice currency"),
    ("fx_tolerance_pct", "0.75", "percent", "Treasury",
     "Allowed deviation of an implicit FX rate from the reference cross rate"),
]
POL = {k: Decimal(v) for k, v, *_ in POLICY}
TOL = POL["amount_tolerance"]
FXPCT = POL["fx_tolerance_pct"]
GRACE = int(POL["max_days_close_to_invoice"])
DISC_CAP = POL["max_discount_pct_without_approval"]
DUN_ATT = int(POL["dunning_critical_attempts"])
DUN_DAYS = int(POL["dunning_critical_days_past_due"])

RULE_OWNER = {
    "R1_UNBILLED_WON": "Billing Lead",
    "R2_CONTRACT_INVOICE_MISMATCH": "Billing Lead",
    "R3_UNAUTHORIZED_DISCOUNT": "VP Sales",
    "R4_FAILED_PAYMENT_DUNNING": "Billing Support",
    "R5_INVOICE_CASH_GAP": "AR / Billing Ops",
    "R6_FX_RATE_DISCREPANCY": "Treasury",
    "R7_UNAPPLIED_CASH": "AR / Billing Ops",
    "R8_DUPLICATE_INVOICE": "Billing Lead",
    "R9_BILLING_GAP": "Billing Lead",
}
RULE_ENTITY = {
    "R1_UNBILLED_WON": "deal", "R3_UNAUTHORIZED_DISCOUNT": "deal", "R9_BILLING_GAP": "deal",
    "R2_CONTRACT_INVOICE_MISMATCH": "invoice", "R4_FAILED_PAYMENT_DUNNING": "invoice",
    "R5_INVOICE_CASH_GAP": "invoice", "R8_DUPLICATE_INVOICE": "invoice",
    "R6_FX_RATE_DISCREPANCY": "settlement", "R7_UNAPPLIED_CASH": "settlement",
}
SHORT = {k.split("_")[0]: k for k in RULE_OWNER}

DEAL_COLS = ["deal_id", "account_name", "stage", "close_date", "plan_tier", "billing_cycle",
             "currency", "contracted_mrr", "discount_pct", "payment_terms_days",
             "approval_status", "owner"]
INV_COLS = ["invoice_id", "deal_id", "account_name", "billing_period_start", "issue_date",
            "due_date", "currency", "billed_amount", "tax_amount", "status", "attempt_count",
            "last_failure_reason"]
STL_COLS = ["settlement_id", "invoice_id", "settlement_date", "settled_amount", "currency",
            "payment_method", "status", "instructed_currency", "instructed_amount"]
POL_COLS = ["policy_key", "value", "unit", "owner", "description"]
FX_COLS = ["rate_date", "base_currency", "quote_currency", "fx_rate", "source"]
FINDING_COLS = ["rule_id", "entity_type", "entity_id", "expected_severity", "owner",
                "amount_at_risk", "currency", "amount_at_risk_reporting_eur", "scenario"]


def q2(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def s2(x: Decimal) -> str:
    return str(q2(x))


def d(s: str) -> date:
    return date.fromisoformat(s)


def add_months(start: date, k: int) -> date:
    idx = start.month - 1 + k
    y, m = start.year + idx // 12, idx % 12 + 1
    return date(y, m, min(start.day, calendar.monthrange(y, m)[1]))


# --------------------------------------------------------------------------------------
# Synthetic FX curve: EUR-based, 4 significant decimals written with 6 decimals.
# --------------------------------------------------------------------------------------
def fx_units(ccy: str, day: date) -> int:
    """Rate in 1e-4 units."""
    n = (day - date(2024, 1, 1)).days
    if ccy == "USD":
        return 11200 + ((n * 37) % 61 - 30) + 4 * (((n // 29) % 9) - 4) + 10 * ((n // 90) % 5)
    if ccy == "GBP":
        return 8700 + ((n * 23) % 41 - 20) + 3 * (((n // 31) % 7) - 3)
    raise ValueError(ccy)


def fx_rate(ccy: str, day: date) -> Decimal:
    if ccy == "EUR":
        return Decimal(1)
    return (Decimal(fx_units(ccy, day)) / Decimal(10000)).quantize(Decimal("0.000001"))


# --------------------------------------------------------------------------------------
# Builder
# --------------------------------------------------------------------------------------
SYL_A = ["Vel", "Tor", "Bran", "Cas", "Dor", "Fen", "Gal", "Hes", "Ild", "Kor", "Lun",
         "Mar", "Nev", "Ost", "Pra", "Quel", "Riv", "Sol", "Tam", "Vor", "Wyn", "Zel"]
SYL_B = ["ora", "enn", "ix", "andra", "ume", "esta", "orin", "aly", "iko", "ent"]
SUFFIX = ["Analytics", "Logistics", "Labs", "Robotics", "Health", "Freight", "Studios",
          "Software", "Energy", "Retail", "Media", "Foods"]
AES = ["Ines Valtorre", "Tomas Brekkel", "Anouk Pelissan", "Ravi Okonmere", "Lise Damarin",
       "Jonah Strelitz", "Mira Castellane", "Odile Faraway"]
TIERS = ["starter", "growth", "enterprise"]
TAX = {"EUR": Decimal("0.20"), "GBP": Decimal("0.20"), "USD": ZERO}
METHOD = {"EUR": "sepa_debit", "USD": "ach_debit", "GBP": "bank_transfer"}


class G:
    def __init__(self) -> None:
        self.deals: list[dict] = []
        self.invoices: list[dict] = []
        self.settlements: list[dict] = []
        self.expects: list[tuple] = []   # (rule, entity_id, amount or None, note)
        self.decoys: dict[str, str] = {}
        self.n_deal = 3000
        self.n_inv = 30000
        self.n_stl = 30000
        self.n_name = 0

    # -- entities ------------------------------------------------------------------
    def deal(self, close, mrr, cur="EUR", cycle="monthly", stage="closed_won", disc="0.00",
             approval="not_required", terms=30, taxrate=None, name=None):
        self.n_deal += 1
        if name is None:
            i = self.n_name
            self.n_name += 1
            name = f"{SYL_A[i % 22]}{SYL_B[(i // 22) % 10]} {SUFFIX[(i * 5) % 12]}"
        row = {
            "deal_id": f"D-{self.n_deal}", "account_name": name, "stage": stage,
            "close_date": close, "plan_tier": TIERS[self.n_deal % 3], "billing_cycle": cycle,
            "currency": cur, "contracted_mrr": s2(Decimal(mrr)), "discount_pct": s2(Decimal(disc)),
            "payment_terms_days": str(terms), "approval_status": approval,
            "owner": AES[self.n_deal % len(AES)],
            "_tax": TAX[cur] if taxrate is None else Decimal(taxrate),
        }
        self.deals.append(row)
        return row

    @staticmethod
    def expected(deal) -> Decimal:
        m = Decimal(deal["contracted_mrr"])
        return m if deal["billing_cycle"] == "monthly" else m * 12

    @staticmethod
    def periods(deal) -> list[date]:
        step = 1 if deal["billing_cycle"] == "monthly" else 12
        c = d(deal["close_date"])
        out, k = [], 0
        while True:
            p = add_months(c, k * step)
            if p > AS_OF:
                return out
            out.append(p)
            k += 1

    def invoice(self, deal, bps, issue=None, due=None, billed=None, tax=None, status=None,
                attempts=None, reason="", cur=None, name=None, settle=True, settle_date=None):
        bps = bps if isinstance(bps, date) else d(bps)
        issue = bps if issue is None else (issue if isinstance(issue, date) else d(issue))
        due = issue + timedelta(days=int(deal["payment_terms_days"])) if due is None else (
            due if isinstance(due, date) else d(due))
        billed = self.expected(deal) if billed is None else Decimal(billed)
        tax = q2(billed * deal["_tax"]) if tax is None else Decimal(tax)
        if status is None:
            status = "paid" if due < AS_OF and issue <= AS_OF else "open"
        if attempts is None:
            attempts = 1 if status == "paid" else 0
        self.n_inv += 1
        row = {
            "invoice_id": f"INV-{self.n_inv}", "deal_id": deal["deal_id"],
            "account_name": name or deal["account_name"], "billing_period_start": bps.isoformat(),
            "issue_date": issue.isoformat(), "due_date": due.isoformat(),
            "currency": cur or deal["currency"], "billed_amount": s2(billed), "tax_amount": s2(tax),
            "status": status, "attempt_count": str(attempts), "last_failure_reason": reason,
        }
        self.invoices.append(row)
        if status == "paid" and settle:
            sd = settle_date or min(issue + timedelta(days=max(1, (due - issue).days // 2)), AS_OF)
            self.settle(row, sd, billed + tax)
        return row

    def settle(self, inv, sdate, amount, cur=None, status="settled", method=None,
               instr_cur="", instr_amt=None):
        sdate = sdate if isinstance(sdate, date) else d(sdate)
        cur = cur or (inv["currency"] if inv else "EUR")
        self.n_stl += 1
        row = {
            "settlement_id": f"STL-{self.n_stl}", "invoice_id": inv["invoice_id"] if inv else "",
            "settlement_date": sdate.isoformat(), "settled_amount": s2(Decimal(amount)),
            "currency": cur, "payment_method": method or METHOD[cur], "status": status,
            "instructed_currency": instr_cur,
            "instructed_amount": "" if instr_amt is None else s2(Decimal(instr_amt)),
        }
        self.settlements.append(row)
        return row

    def bill_all(self, deal, skip=(), upto=None, **kw):
        """Standard invoice (+ settlement when due) for every period started by as_of."""
        out = []
        for p in self.periods(deal):
            if (p.year, p.month) in skip:
                continue
            if upto and p > d(upto):
                break
            out.append(self.invoice(deal, p, **kw))
        return out

    # -- ground-truth annotations ---------------------------------------------------
    def expect(self, rule, entity, amount=None, note=""):
        self.expects.append((SHORT[rule], entity["deal_id"] if "invoice_id" not in entity and
                             "settlement_id" not in entity else
                             entity.get("settlement_id") or entity["invoice_id"],
                             None if amount is None else Decimal(amount), note))

    def decoy(self, key, why):
        self.decoys[key] = why


# --------------------------------------------------------------------------------------
# Scenarios. Each builder creates its own rows; builders run in a fixed shuffled order so
# that ids do not reveal the scenario family.
# --------------------------------------------------------------------------------------
B = []


def builder(fn):
    B.append(fn)
    return fn


# ---- R1 unbilled won -----------------------------------------------------------------
@builder
def r1_monthly_five(g):
    dl = g.deal("2026-09-15", "2400.00", "USD", disc="10.00")
    g.expect("R1", dl, "12000.00", "Won monthly deal never invoiced; five due periods")


@builder
def r1_annual_two(g):
    dl = g.deal("2025-06-10", "850.00", "EUR", cycle="annual")
    g.expect("R1", dl, "20400.00", "Won annual deal never invoiced; two due annual periods")


@builder
def r1_void_only(g):
    dl = g.deal("2026-12-03", "1100.00", "GBP")
    g.invoice(dl, "2026-12-03", status="void", attempts=0)
    g.expect("R1", dl, "2200.00", "Only invoice of the deal is void; two due periods")


@builder
def r1_invoice_after_asof(g):
    dl = g.deal("2026-12-29", "640.00", "EUR")
    g.invoice(dl, "2026-12-29", issue="2027-02-02")
    g.expect("R1", dl, "640.00", "Only invoice issued after as_of; Jan 29 period not yet due")


@builder
def r1_grace_boundary(g):
    dl = g.deal("2027-01-25", "990.00", "EUR")
    g.expect("R1", dl, "990.00", "Won 6 days before as_of with grace 5; one due period")


@builder
def r1_month_end(g):
    dl = g.deal("2026-10-31", "500.00", "GBP")
    g.expect("R1", dl, "1500.00", "Closed on the 31st; Oct 31 Nov 30 Dec 31 due and Jan 31 not")


# ---- R9 billing gap -------------------------------------------------------------------
@builder
def r9_stopped(g):
    dl = g.deal("2026-06-05", "1800.00", "EUR")
    g.bill_all(dl, upto="2026-09-30")
    g.expect("R9", dl, "7200.00", "Billing stopped after September; Oct to Jan unbilled")


@builder
def r9_skipped(g):
    dl = g.deal("2026-08-20", "760.00", "USD")
    g.bill_all(dl, skip={(2026, 11)})
    g.expect("R9", dl, "760.00", "November period skipped")


@builder
def r9_annual_not_renewed(g):
    dl = g.deal("2025-11-10", "1250.00", "GBP", cycle="annual")
    g.bill_all(dl, upto="2025-12-31")
    g.expect("R9", dl, "15000.00", "Annual contract not renewed in Nov 2026")


@builder
def r9_late_invoice(g):
    dl = g.deal("2026-09-12", "430.00", "EUR")
    g.bill_all(dl, skip={(2026, 12)})
    g.invoice(dl, "2026-12-12", issue="2027-02-01")
    g.expect("R9", dl, "430.00", "December invoice issued after as_of so December is unbilled")


@builder
def r9_month_shift(g):
    dl = g.deal("2026-10-31", "1500.00", "EUR")
    g.invoice(dl, "2026-10-31")
    g.invoice(dl, "2026-12-01")  # meant for the Nov 30 period but dated in December
    g.invoice(dl, "2026-12-31")
    g.expect("R9", dl, "1500.00", "Nov 30 period invoiced with a December period start")


@builder
def r9_grace_boundary(g):
    dl = g.deal("2026-10-25", "300.00", "USD")
    g.bill_all(dl, upto="2026-12-31")
    g.expect("R9", dl, "300.00", "Jan 25 period is 6 days old with grace 5 and unbilled")


@builder
def r9_void_period(g):
    dl = g.deal("2026-11-08", "880.00", "GBP")
    g.invoice(dl, "2026-11-08")
    g.invoice(dl, "2026-12-08", status="void", attempts=0)
    g.invoice(dl, "2027-01-08")
    g.expect("R9", dl, "880.00", "December invoice voided and never replaced")


# ---- R3 unauthorized discount ---------------------------------------------------------
@builder
def r3_rejected(g):
    dl = g.deal("2026-11-18", "800.00", "EUR", disc="20.00", approval="rejected")
    g.bill_all(dl)
    g.expect("R3", dl, "240.00", "20% discount rejected; list MRR 1000")


@builder
def r3_pending_annual(g):
    dl = g.deal("2026-07-01", "750.00", "USD", cycle="annual", disc="25.00", approval="pending")
    g.bill_all(dl)
    g.expect("R3", dl, "840.00", "25% discount pending on annual deal; list MRR 1000")


@builder
def r3_not_required(g):
    dl = g.deal("2026-12-01", "1520.00", "GBP", disc="24.00", approval="not_required")
    g.bill_all(dl)
    g.expect("R3", dl, "1440.00", "24% discount flagged not_required; list MRR 2000")


@builder
def r3_just_over(g):
    dl = g.deal("2026-10-19", "810.00", "EUR", disc="19.00", approval="pending")
    g.bill_all(dl)
    g.expect("R3", dl, "120.00", "19% discount one point over the cap; list MRR 1000")


# ---- R2 contract / invoice mismatch -------------------------------------------------
@builder
def r2_lost_paid(g):
    dl = g.deal("2026-10-14", "600.00", "EUR", stage="closed_lost")
    inv = g.invoice(dl, "2026-10-14")
    g.expect("R2", inv, "720.00", "Paid invoice on a closed_lost deal")


@builder
def r2_not_yet_won(g):
    dl = g.deal("2027-02-03", "950.00", "GBP")
    inv = g.invoice(dl, "2027-02-03", issue="2027-01-28")
    g.expect("R2", inv, "1140.00", "Invoice issued before the deal closes on Feb 3")


@builder
def r2_proposal(g):
    dl = g.deal("2027-02-20", "3000.00", "USD", stage="proposal")
    inv = g.invoice(dl, "2026-12-15", due="2027-02-13")
    g.expect("R2", inv, "3000.00", "Invoice on a deal still in proposal")


@builder
def r2_currency_monthly(g):
    dl = g.deal("2026-12-10", "2000.00", "EUR")
    g.invoice(dl, "2026-12-10")
    inv = g.invoice(dl, "2027-01-10", billed="2240.00", tax="0.00", cur="USD")
    g.expect("R2", inv, "2000.00", "EUR contract invoiced in USD")


@builder
def r2_currency_annual(g):
    dl = g.deal("2026-09-01", "400.00", "GBP", cycle="annual")
    inv = g.invoice(dl, "2026-09-01", billed="5520.00", tax="1104.00", cur="EUR")
    g.expect("R2", inv, "4800.00", "GBP annual contract invoiced and paid in EUR")


@builder
def r2_under_cents(g):
    dl = g.deal("2026-12-07", "1000.00", "EUR")
    inv = g.invoice(dl, "2026-12-07", billed="999.94")
    g.invoice(dl, "2027-01-07")
    g.expect("R2", inv, "0.06", "Underbilled by 0.06 with tolerance 0.05")


@builder
def r2_under(g):
    dl = g.deal("2026-11-21", "2500.00", "USD")
    inv = g.invoice(dl, "2026-11-21", billed="2250.00")
    g.invoice(dl, "2026-12-21")
    g.invoice(dl, "2027-01-21")
    g.expect("R2", inv, "250.00", "Extra 10% discount applied on the invoice only")


@builder
def r2_over_usd(g):
    dl = g.deal("2026-04-15", "1000.00", "USD", cycle="annual")
    inv = g.invoice(dl, "2026-04-15", billed="13050.00")
    g.expect("R2", inv, "1050.00", "Annual overbilled by 1050 USD: High in contract currency")


# ---- R4 failed payment / dunning -----------------------------------------------------
@builder
def r4_failed_attempts(g):
    dl = g.deal("2026-12-14", "700.00", "EUR", terms=14)
    g.invoice(dl, "2026-12-14")
    inv = g.invoice(dl, "2027-01-14", status="failed", attempts=3, reason="card_declined")
    g.expect("R4", inv, "840.00", "Failed after 3 attempts; only 3 days past due")


@builder
def r4_failed_not_due(g):
    dl = g.deal("2026-12-20", "450.00", "GBP")
    g.invoice(dl, "2026-12-20")
    inv = g.invoice(dl, "2027-01-20", status="failed", attempts=1, reason="insufficient_funds")
    g.expect("R4", inv, "540.00", "Failed once; due date still in the future")


@builder
def r4_past_due_10(g):
    dl = g.deal("2026-11-22", "1300.00", "USD")
    g.invoice(dl, "2026-11-22")
    inv = g.invoice(dl, "2026-12-22", status="past_due", attempts=2, reason="expired_card")
    g.invoice(dl, "2027-01-22")
    g.expect("R4", inv, "1300.00", "Past due exactly 10 days")


@builder
def r4_past_due_9(g):
    dl = g.deal("2026-11-23", "520.00", "EUR")
    g.invoice(dl, "2026-11-23")
    inv = g.invoice(dl, "2026-12-23", status="past_due", attempts=2)
    g.invoice(dl, "2027-01-23")
    g.expect("R4", inv, "624.00", "Past due 9 days with 2 attempts")


@builder
def r4_open_overdue(g):
    dl = g.deal("2026-10-16", "2100.00", "GBP")
    g.invoice(dl, "2026-10-16")
    inv = g.invoice(dl, "2026-11-16", status="open", attempts=0)
    g.invoice(dl, "2026-12-16")
    g.invoice(dl, "2027-01-16")
    g.expect("R4", inv, "2520.00", "Open invoice 46 days past due")


@builder
def r4_partial_cash(g):
    dl = g.deal("2026-12-02", "1500.00", "EUR", terms=14)
    inv = g.invoice(dl, "2026-12-02", status="past_due", attempts=1, reason="insufficient_funds")
    g.settle(inv, "2026-12-20", "800.00")
    g.invoice(dl, "2027-01-02")
    g.expect("R4", inv, "1000.00", "Past due with 800 of 1800 received")


@builder
def r4_pending_not_cash(g):
    dl = g.deal("2026-12-27", "600.00", "USD")
    inv = g.invoice(dl, "2026-12-27", status="past_due", attempts=1, reason="card_declined")
    g.settle(inv, "2027-01-30", "600.00", status="pending", method="card")
    g.invoice(dl, "2027-01-27")
    g.expect("R4", inv, "600.00", "Past due 5 days; pending payment is not cash yet")


@builder
def r4_reversed(g):
    dl = g.deal("2026-12-11", "300.00", "GBP", terms=7)
    inv = g.invoice(dl, "2026-12-11", status="failed", attempts=2, reason="card_declined")
    g.settle(inv, "2026-12-15", "360.00", status="reversed", method="card")
    g.invoice(dl, "2027-01-11")
    g.expect("R4", inv, "360.00", "Card payment reversed; invoice failed 44 days past due")


# ---- R5 invoice cash gap --------------------------------------------------------------
@builder
def r5_other_ccy_usd(g):
    dl = g.deal("2026-12-04", "1000.00", "EUR")
    inv = g.invoice(dl, "2026-12-04", settle=False)
    sd = date(2026, 12, 18)
    g.settle(inv, sd, q2(Decimal("1200.00") * fx_rate("USD", sd)), cur="USD")
    g.invoice(dl, "2027-01-04")
    g.expect("R5", inv, "1200.00", "EUR invoice paid in USD at the reference rate")


@builder
def r5_other_ccy_gbp(g):
    dl = g.deal("2026-11-26", "2000.00", "GBP")
    inv = g.invoice(dl, "2026-11-26", settle=False)
    sd = date(2026, 12, 9)
    g.settle(inv, sd, q2(Decimal("2400.00") / fx_rate("GBP", sd)), cur="EUR")
    g.invoice(dl, "2026-12-26")
    g.invoice(dl, "2027-01-26")
    g.expect("R5", inv, "2400.00", "GBP invoice paid in EUR at the reference rate")


@builder
def r5_overpaid_double(g):
    dl = g.deal("2026-11-30", "500.00", "EUR")
    inv = g.invoice(dl, "2026-11-30")
    g.settle(inv, "2026-12-29", "600.00", method="bank_transfer")
    g.invoice(dl, "2026-12-30")
    g.invoice(dl, "2027-01-30")
    g.expect("R5", inv, "600.00", "Customer paid the November invoice twice")


@builder
def r5_overpaid_small(g):
    dl = g.deal("2026-12-17", "1450.00", "USD")
    inv = g.invoice(dl, "2026-12-17", settle=False)
    g.settle(inv, "2026-12-30", "1460.00")
    g.invoice(dl, "2027-01-17")
    g.expect("R5", inv, "10.00", "Overpaid by 10 USD")


@builder
def r5_no_cash(g):
    dl = g.deal("2026-12-06", "800.00", "GBP")
    inv = g.invoice(dl, "2026-12-06", settle=False)
    g.invoice(dl, "2027-01-06")
    g.expect("R5", inv, "960.00", "Marked paid with no cash at all")


@builder
def r5_cash_after_asof(g):
    dl = g.deal("2026-12-09", "1500.00", "EUR")
    inv = g.invoice(dl, "2026-12-09", settle=False)
    g.settle(inv, "2027-02-02", "1800.00")
    g.invoice(dl, "2027-01-09")
    g.expect("R5", inv, "1800.00", "Marked paid but the only settlement is dated after as_of")


@builder
def r5_pending_full(g):
    dl = g.deal("2026-12-13", "900.00", "USD")
    inv = g.invoice(dl, "2026-12-13", settle=False)
    g.settle(inv, "2027-01-29", "900.00", status="pending")
    g.invoice(dl, "2027-01-13")
    g.expect("R5", inv, "900.00", "Marked paid; full amount still pending")


@builder
def r5_pending_rest(g):
    dl = g.deal("2026-11-24", "2000.00", "EUR")
    g.invoice(dl, "2026-11-24")
    inv = g.invoice(dl, "2026-12-24", settle=False)
    g.settle(inv, "2027-01-10", "1400.00")
    g.settle(inv, "2027-01-28", "1000.00", status="pending")
    g.invoice(dl, "2027-01-24")
    g.expect("R5", inv, "1000.00", "1400 settled and the remaining 1000 pending")


@builder
def r5_partial(g):
    dl = g.deal("2026-12-15", "1000.00", "GBP")
    inv = g.invoice(dl, "2026-12-15", settle=False)
    g.settle(inv, "2027-01-05", "700.00")
    g.invoice(dl, "2027-01-15")
    g.expect("R5", inv, "500.00", "Paid 700 of 1200")


@builder
def r5_partial_reversal(g):
    dl = g.deal("2026-12-18", "1200.00", "EUR")
    inv = g.invoice(dl, "2026-12-18", settle=False)
    g.settle(inv, "2027-01-04", "720.00", method="card")
    g.settle(inv, "2027-01-06", "720.00", status="reversed", method="card")
    g.invoice(dl, "2027-01-18")
    g.expect("R5", inv, "720.00", "Two card payments of 720 on 1440; the second reversed")


# ---- R6 FX discrepancy ---------------------------------------------------------------
@builder
def r6_below(g):
    dl = g.deal("2026-12-21", "5000.00", "EUR", taxrate="0")
    inv = g.invoice(dl, "2026-12-21", settle=False)
    sd = date(2027, 1, 8)
    s = g.settle(inv, sd, q2(Decimal("5000") * fx_rate("USD", sd) * Decimal("0.97")), cur="USD",
                 method="bank_transfer", instr_cur="EUR", instr_amt="5000.00")
    g.invoice(dl, "2027-01-21")
    g.expect("R6", s, None, "EUR 5000 credited in USD 3% below reference")


@builder
def r6_above(g):
    dl = g.deal("2026-11-27", "2000.00", "EUR")
    g.invoice(dl, "2026-11-27")
    inv = g.invoice(dl, "2026-12-27", settle=False)
    sd = date(2027, 1, 12)
    s = g.settle(inv, sd, q2(Decimal("2400") * fx_rate("GBP", sd) * Decimal("1.012")), cur="GBP",
                 method="bank_transfer", instr_cur="EUR", instr_amt="2400.00")
    g.invoice(dl, "2027-01-27")
    g.expect("R6", s, None, "EUR 2400 credited in GBP 1.2% above reference")


@builder
def r6_big_below(g):
    dl = g.deal("2026-03-03", "2500.00", "USD", cycle="annual")
    inv = g.invoice(dl, "2026-03-03", settle=False)
    sd = date(2026, 3, 20)
    s = g.settle(inv, sd, q2(Decimal("30000") / fx_rate("USD", sd) * Decimal("0.96")), cur="EUR",
                 method="bank_transfer", instr_cur="USD", instr_amt="30000.00")
    g.expect("R6", s, None, "USD 30000 annual invoice credited in EUR 4% below reference")


@builder
def r6_cross(g):
    dl = g.deal("2026-12-22", "3000.00", "GBP")
    inv = g.invoice(dl, "2026-12-22", settle=False)
    sd = date(2027, 1, 14)
    ref = fx_rate("USD", sd) / fx_rate("GBP", sd)
    s = g.settle(inv, sd, q2(Decimal("3600") * ref * Decimal("1.015")), cur="USD",
                 method="bank_transfer", instr_cur="GBP", instr_amt="3600.00")
    g.invoice(dl, "2027-01-22")
    g.expect("R6", s, None, "GBP 3600 credited in USD 1.5% above the cross rate")


@builder
def r6_boundary_decoy(g):
    # Find a date in January 2027 and an instructed EUR amount whose USD credit is exactly
    # 0.75% above the reference, representable to the cent.
    best = None
    for day in range(5, 26):
        sd = date(2027, 1, day)
        m = int(fx_rate("USD", sd) * 1000000)
        step = 400_000_000 // gcd(400_000_000, m * 403)
        k = -(-100_000 // step)  # at least 1000.00
        cents = step * k
        if cents <= 2_000_000 and (best is None or cents < best[1]):
            best = (sd, cents)
    assert best, "no exact FX boundary found"
    sd, cents = best
    inst = Decimal(cents) / 100
    settled = inst * fx_rate("USD", sd) * Decimal(403) / Decimal(400)
    assert settled == q2(settled)
    dl = g.deal(add_months(sd, -1).isoformat(), s2(inst), "EUR", taxrate="0")
    g.invoice(dl, add_months(sd, -1))
    inv = g.invoice(dl, sd, issue=sd - timedelta(days=3), due=sd, status="paid", settle=False)
    s = g.settle(inv, sd, settled, cur="USD", method="bank_transfer", instr_cur="EUR",
                 instr_amt=s2(inst))
    g.decoy(s["settlement_id"], "USD credit deviates exactly 0.75% from the reference rate, "
            "which is not more than fx_tolerance_pct")
    g.decoy(dl["deal_id"], "Deal paid in USD at exactly the FX tolerance; no rule fires")


# ---- R7 unapplied cash ---------------------------------------------------------------
@builder
def r7_no_invoice_eur(g):
    s = g.settle(None, "2027-01-12", "1000.00", cur="EUR", method="bank_transfer")
    g.expect("R7", s, "1000.00", "Unreferenced EUR transfer of exactly 1000.00")


@builder
def r7_no_invoice_usd(g):
    s = g.settle(None, "2026-12-03", "450.00", cur="USD", method="ach_debit")
    g.expect("R7", s, "450.00", "Unreferenced USD ACH credit")


@builder
def r7_no_invoice_gbp(g):
    s = g.settle(None, "2027-01-30", "75.00", cur="GBP", method="card")
    g.expect("R7", s, "75.00", "Unreferenced GBP card credit")


@builder
def r7_void(g):
    dl = g.deal("2026-11-09", "650.00", "EUR")
    bad = g.invoice(dl, "2026-11-09", status="void", attempts=0)
    g.invoice(dl, "2026-11-09", issue="2026-11-11")
    s = g.settle(bad, "2026-11-20", "780.00")
    g.invoice(dl, "2026-12-09")
    g.invoice(dl, "2027-01-09")
    g.expect("R7", s, "780.00", "Cash received on a voided invoice")


@builder
def r7_not_issued(g):
    dl = g.deal("2026-11-01", "1200.00", "USD")
    g.bill_all(dl)  # Jan 1 invoice is open and due exactly on as_of
    feb = g.invoice(dl, "2027-02-01")
    s = g.settle(feb, "2027-01-29", "1200.00")
    g.expect("R7", s, "1200.00", "Prepayment received for the Feb invoice not issued by as_of")


# ---- R8 duplicates -------------------------------------------------------------------
@builder
def r8_duplicate(g):
    dl = g.deal("2026-11-16", "900.00", "EUR")
    g.invoice(dl, "2026-11-16")
    g.invoice(dl, "2026-12-16")
    cp = g.invoice(dl, "2026-12-16", issue="2026-12-18")
    g.invoice(dl, "2027-01-16")
    g.expect("R8", cp, "1080.00", "December billed twice, both paid")


@builder
def r8_triplicate(g):
    dl = g.deal("2026-12-05", "1750.00", "USD")
    g.invoice(dl, "2026-12-05")
    c1 = g.invoice(dl, "2026-12-05")  # same issue date, higher id
    c2 = g.invoice(dl, "2026-12-05", issue="2027-01-03")
    g.invoice(dl, "2027-01-05")
    g.expect("R8", c1, "1750.00", "Triplicate: second copy same issue date higher id")
    g.expect("R8", c2, "1750.00", "Triplicate: third copy issued in January")


@builder
def r8_inverted_ids(g):
    dl = g.deal("2026-12-12", "640.00", "GBP", terms=45)
    late = g.invoice(dl, "2026-12-12", issue="2026-12-20")  # lower id, issued later
    g.invoice(dl, "2026-12-12")
    g.invoice(dl, "2027-01-12")
    g.expect("R8", late, "768.00", "Copy has the lower invoice id but was issued later")


@builder
def r8_overbilled_original(g):
    dl = g.deal("2026-12-08", "1100.00", "EUR", taxrate="0")
    orig = g.invoice(dl, "2026-12-08", billed="1650.00")
    cp = g.invoice(dl, "2026-12-08", issue="2026-12-09", billed="1650.00", due="2027-02-08")
    g.invoice(dl, "2027-01-08")
    g.expect("R2", orig, "550.00", "Original overbilled by 550")
    g.expect("R8", cp, "1650.00", "Copy of an overbilled invoice: R8 only, not R2")


# ---- Decoys --------------------------------------------------------------------------
@builder
def dc_grace_r1(g):
    dl = g.deal("2027-01-26", "1400.00", "EUR")
    g.decoy(dl["deal_id"], "Won 5 days before as_of with grace 5: no period is due yet")


@builder
def dc_recent_won(g):
    dl = g.deal("2027-01-28", "350.00", "GBP")
    g.decoy(dl["deal_id"], "Won 3 days before as_of and not yet invoiced, within grace")


@builder
def dc_won_after_asof(g):
    dl = g.deal("2027-02-05", "780.00", "USD", disc="25.00", approval="rejected")
    g.invoice(dl, "2027-02-05")
    g.decoy(dl["deal_id"], "Closes and is invoiced after as_of, so it is not won and its "
            "rejected discount is not yet a control failure")


@builder
def dc_discount_at_cap(g):
    dl = g.deal("2026-09-28", "820.00", "EUR", disc="18.00", approval="pending")
    g.bill_all(dl)
    g.decoy(dl["deal_id"], "Discount exactly at the 18% cap with approval pending")


@builder
def dc_discount_approved(g):
    dl = g.deal("2026-08-29", "1050.00", "USD", disc="30.00", approval="approved")
    g.bill_all(dl)
    g.decoy(dl["deal_id"], "30% discount but approved; billed and paid every period")


@builder
def dc_lost_void(g):
    dl = g.deal("2026-10-05", "2200.00", "EUR", stage="closed_lost", disc="40.00",
                approval="rejected")
    g.invoice(dl, "2026-10-05", status="void", attempts=0)
    g.decoy(dl["deal_id"], "Lost deal with a rejected discount and only a void invoice")


@builder
def dc_negotiation(g):
    g_ = g.deal("2027-01-10", "990.00", "GBP", stage="negotiation", disc="35.00",
                approval="pending")
    g.decoy(g_["deal_id"], "Open-stage deal with a large pending discount: not won")


@builder
def dc_r2_tolerance(g):
    dl = g.deal("2026-12-11", "1200.00", "EUR")
    g.invoice(dl, "2026-12-11", billed="1199.95")
    g.invoice(dl, "2027-01-11")
    g.decoy(dl["deal_id"], "Invoice 0.05 below MRR, exactly at amount_tolerance")


@builder
def dc_r5_tolerance(g):
    dl = g.deal("2026-12-03", "1000.00", "EUR")
    inv = g.invoice(dl, "2026-12-03", settle=False)
    g.settle(inv, "2026-12-20", "1199.95")
    g.invoice(dl, "2027-01-03")
    g.decoy(dl["deal_id"], "Paid invoice short by exactly 0.05, not more than tolerance")


@builder
def dc_r4_tolerance(g):
    dl = g.deal("2026-12-01", "250.00", "USD")
    inv = g.invoice(dl, "2026-12-01", status="past_due", attempts=3, reason="card_declined")
    g.settle(inv, "2027-01-03", "249.95")
    g.invoice(dl, "2027-01-01", due="2027-02-01")
    g.decoy(dl["deal_id"], "Past-due invoice with only 0.05 outstanding")


@builder
def dc_due_on_asof(g):
    dl = g.deal("2026-12-17", "640.00", "GBP", terms=45)
    g.invoice(dl, "2026-12-17")  # due Jan 31 = as_of, open
    g.invoice(dl, "2027-01-17")
    g.decoy(dl["deal_id"], "Open invoice due exactly on as_of is not yet past due")


@builder
def dc_failed_but_paid(g):
    dl = g.deal("2026-12-19", "420.00", "EUR")
    inv = g.invoice(dl, "2026-12-19", status="failed", attempts=3, reason="expired_card")
    g.settle(inv, "2027-01-15", "504.00", method="bank_transfer")
    g.invoice(dl, "2027-01-19")
    g.decoy(dl["deal_id"], "Status failed after 3 attempts but settled in full by transfer")


@builder
def dc_dup_void(g):
    dl = g.deal("2026-11-04", "560.00", "EUR")
    g.invoice(dl, "2026-11-04")
    g.invoice(dl, "2026-12-04")
    g.invoice(dl, "2026-12-04", issue="2026-12-05", status="void", attempts=0)
    g.invoice(dl, "2027-01-04")
    g.decoy(dl["deal_id"], "December billed twice but the second invoice is void")


@builder
def dc_dup_after_asof(g):
    dl = g.deal("2026-11-02", "1300.00", "GBP")
    g.bill_all(dl)
    g.invoice(dl, "2027-01-02", issue="2027-02-03")
    g.decoy(dl["deal_id"], "Duplicate of the January invoice is issued after as_of")


@builder
def dc_grace_r9(g):
    dl = g.deal("2026-10-26", "720.00", "USD")
    g.bill_all(dl, upto="2026-12-31")
    g.decoy(dl["deal_id"], "Jan 26 period is 5 days old with grace 5, not yet due")


@builder
def dc_leap_annual(g):
    dl = g.deal("2024-02-29", "450.00", "EUR", cycle="annual")
    g.bill_all(dl)
    g.decoy(dl["deal_id"], "Annual from Feb 29 2024 billed Feb 2024, Feb 28 2025 and "
            "Feb 28 2026: every due period billed")


@builder
def dc_calendar_month_bps(g):
    dl = g.deal("2026-10-14", "980.00", "GBP")
    for p in g.periods(dl):
        g.invoice(dl, date(p.year, p.month, 1), issue=p)
    g.decoy(dl["deal_id"], "Invoices use the 1st of the month as period start; same "
            "calendar month as each period so every period is billed")


@builder
def dc_name_spelling(g):
    dl = g.deal("2026-11-12", "1150.00", "EUR", name="Brindlecourt Hosting SAS")
    g.bill_all(dl, name="BRINDLECOURT HOSTING")
    g.decoy(dl["deal_id"], "Billing account name spelled differently from the CRM")


@builder
def dc_split_payment(g):
    dl = g.deal("2026-10-22", "1600.00", "EUR")
    for p in g.periods(dl):
        inv = g.invoice(dl, p, settle=False)
        if inv["status"] == "paid":
            g.settle(inv, p + timedelta(days=5), "1000.00")
            g.settle(inv, p + timedelta(days=9), "920.00", method="card")
    g.decoy(dl["deal_id"], "Every invoice paid in two instalments summing exactly to the total")


@builder
def dc_stl_same_ccy_instructed(g):
    dl = g.deal("2026-12-23", "880.00", "USD")
    inv = g.invoice(dl, "2026-12-23", settle=False)
    s = g.settle(inv, "2027-01-08", "880.00", instr_cur="USD", instr_amt="880.00")
    g.invoice(dl, "2027-01-23")
    g.decoy(s["settlement_id"], "Instructed currency filled but equal to the settled currency")


@builder
def dc_stl_pending_unapplied(g):
    s = g.settle(None, "2027-01-27", "3100.00", cur="EUR", status="pending")
    g.decoy(s["settlement_id"], "Unreferenced movement still pending, not settled cash")


@builder
def dc_stl_reversed_unapplied(g):
    s = g.settle(None, "2027-01-14", "640.00", cur="GBP", status="reversed", method="card")
    g.decoy(s["settlement_id"], "Unreferenced movement that was reversed")


@builder
def dc_stl_after_asof(g):
    s = g.settle(None, "2027-02-04", "2750.00", cur="USD")
    g.decoy(s["settlement_id"], "Unreferenced settled cash dated after as_of")


# ---- Clean deals ---------------------------------------------------------------------
CLEAN_DAYS = [1, 5, 9, 12, 15, 18, 22, 28, 29, 30, 31, 3, 7, 20, 25]
CLEAN_DISC = [("0.00", "not_required"), ("5.00", "not_required"), ("10.00", "not_required"),
              ("12.50", "pending"), ("15.00", "not_required"), ("17.99", "rejected"),
              ("22.00", "approved"), ("8.00", "not_required")]
CLEAN_MRR = ["450.00", "1200.00", "2750.00", "699.00", "3500.00", "980.50", "1890.00",
             "520.00", "4100.00", "1333.33"]


def make_clean(i):
    def fn(g):
        cur = ["EUR", "USD", "GBP", "EUR", "USD"][i % 5]
        annual = i % 5 == 4 or i % 7 == 3
        day = CLEAN_DAYS[i % len(CLEAN_DAYS)]
        if annual:
            y, m = (2025, 3 + (i * 5) % 10) if i % 2 else (2026, 1 + (i * 3) % 12)
        else:
            y, m = 2026, 1 + (i * 7) % 12
        close = date(y, m, min(day, calendar.monthrange(y, m)[1]))
        disc, appr = CLEAN_DISC[i % len(CLEAN_DISC)]
        terms = [30, 14, 45, 0, 60, 30][i % 6]
        taxrate = "0" if (cur == "EUR" and i % 3 == 0) else None
        dl = g.deal(close.isoformat(), CLEAN_MRR[i % len(CLEAN_MRR)], cur,
                    cycle="annual" if annual else "monthly", disc=disc, approval=appr,
                    terms=terms, taxrate=taxrate)
        if i % 9 == 4:
            for p in g.periods(dl):
                g.invoice(dl, p, issue=p + timedelta(days=2) if p + timedelta(days=2) <= AS_OF
                          else p, )
        else:
            g.bill_all(dl)
        if i % 6 == 3:
            # upcoming invoice issued in advance (before its period starts) and not yet due
            nxt = add_months(d(dl["close_date"]), (len(g.periods(dl))) *
                             (1 if dl["billing_cycle"] == "monthly" else 12))
            if nxt <= date(2027, 2, 28):
                g.invoice(dl, nxt, issue=min(nxt - timedelta(days=3), AS_OF) if
                          nxt - timedelta(days=3) <= AS_OF else nxt)
    fn.__name__ = f"clean_{i:02d}"
    return fn


for _i in range(46):
    B.append(make_clean(_i))


# --------------------------------------------------------------------------------------
# Reference evaluator: works on the written row dicts only (strings), from the README.
# --------------------------------------------------------------------------------------
def evaluate(deals, invoices, settlements, rates):
    rate = lambda ccy, day: Decimal(1) if ccy == "EUR" else rates[(day, ccy)]  # noqa: E731
    D = {r["deal_id"]: r for r in deals}
    vis_inv = [r for r in invoices if d(r["issue_date"]) <= AS_OF]
    vis_stl = [r for r in settlements if d(r["settlement_date"]) <= AS_OF]
    inv_all = {r["invoice_id"]: r for r in invoices}

    def won(dl):
        return dl["stage"] == "closed_won" and d(dl["close_date"]) <= AS_OF

    def expected(dl):
        m = Decimal(dl["contracted_mrr"])
        return m if dl["billing_cycle"] == "monthly" else m * 12

    def eff(s):
        if s["instructed_currency"]:
            return s["instructed_currency"], Decimal(s["instructed_amount"])
        return s["currency"], Decimal(s["settled_amount"])

    out = []  # (rule, entity_id, amount(unrounded), ccy, sev or None (=EUR band), note, extra)

    def add(rule, eid, amount, ccy, sev, note, deal_id):
        out.append({"rule": rule, "eid": eid, "amount": amount, "ccy": ccy, "sev": sev,
                    "note": note, "deal_id": deal_id})

    nonvoid = [r for r in vis_inv if r["status"] != "void"]
    by_deal = {}
    for r in nonvoid:
        by_deal.setdefault(r["deal_id"], []).append(r)

    # R1 / R9
    for dl in deals:
        if not won(dl):
            continue
        due = [p for p in G.periods(dl) if (AS_OF - p).days > GRACE]
        invs = by_deal.get(dl["deal_id"], [])
        if not invs:
            if due:
                add("R1_UNBILLED_WON", dl["deal_id"], len(due) * expected(dl), dl["currency"],
                    "High", "", dl["deal_id"])
        else:
            months = {(d(r["billing_period_start"]).year, d(r["billing_period_start"]).month)
                      for r in invs}
            unb = [p for p in due if (p.year, p.month) not in months]
            if unb:
                add("R9_BILLING_GAP", dl["deal_id"], len(unb) * expected(dl), dl["currency"],
                    "High", "", dl["deal_id"])
    # R3
    for dl in deals:
        disc = Decimal(dl["discount_pct"])
        if won(dl) and disc > DISC_CAP and dl["approval_status"] != "approved":
            lst = Decimal(dl["contracted_mrr"]) / (1 - disc / 100)
            add("R3_UNAUTHORIZED_DISCOUNT", dl["deal_id"], 12 * lst * (disc - DISC_CAP) / 100,
                dl["currency"], "High" if dl["approval_status"] == "rejected" else "Medium", "",
                dl["deal_id"])
    # R8
    copies = set()
    groups = {}
    for r in nonvoid:
        groups.setdefault((r["deal_id"], r["billing_period_start"], Decimal(r["billed_amount"])),
                          []).append(r)
    for grp in groups.values():
        grp.sort(key=lambda r: (r["issue_date"], r["invoice_id"]))
        for r in grp[1:]:
            copies.add(r["invoice_id"])
            add("R8_DUPLICATE_INVOICE", r["invoice_id"],
                Decimal(r["billed_amount"]) + Decimal(r["tax_amount"]), r["currency"], None, "",
                r["deal_id"])
    # R2
    for r in nonvoid:
        if r["invoice_id"] in copies:
            continue
        dl = D[r["deal_id"]]
        billed, tax = Decimal(r["billed_amount"]), Decimal(r["tax_amount"])
        if not won(dl):
            add("R2_CONTRACT_INVOICE_MISMATCH", r["invoice_id"], billed + tax, r["currency"], None,
                "no_billing_obligation", dl["deal_id"])
        elif r["currency"] != dl["currency"]:
            add("R2_CONTRACT_INVOICE_MISMATCH", r["invoice_id"], expected(dl), dl["currency"],
                "High", "currency", dl["deal_id"])
        else:
            diff = abs(billed - expected(dl))
            if diff > TOL:
                sev = "High" if diff >= 1000 else "Medium" if diff >= 100 else "Low"
                add("R2_CONTRACT_INVOICE_MISMATCH", r["invoice_id"], diff, dl["currency"], sev,
                    "underbilled" if billed < expected(dl) else "overbilled", dl["deal_id"])
    # cash per invoice
    stl_by_inv = {}
    for s in vis_stl:
        if s["invoice_id"]:
            stl_by_inv.setdefault(s["invoice_id"], []).append(s)

    def cash(r):
        return sum((eff(s)[1] for s in stl_by_inv.get(r["invoice_id"], [])
                    if s["status"] == "settled" and eff(s)[0] == r["currency"]), ZERO)

    # R4
    for r in nonvoid:
        if r["status"] == "paid":
            continue
        out_amt = Decimal(r["billed_amount"]) + Decimal(r["tax_amount"]) - cash(r)
        overdue = d(r["due_date"]) < AS_OF
        if out_amt > TOL and (r["status"] in ("failed", "past_due") or
                              (r["status"] == "open" and overdue)):
            dpd = (AS_OF - d(r["due_date"])).days
            sev = "High" if int(r["attempt_count"]) >= DUN_ATT or dpd >= DUN_DAYS else "Medium"
            add("R4_FAILED_PAYMENT_DUNNING", r["invoice_id"], out_amt, r["currency"], sev, "",
                r["deal_id"])
    # R5
    for r in nonvoid:
        if r["status"] != "paid":
            continue
        total = Decimal(r["billed_amount"]) + Decimal(r["tax_amount"])
        gap = total - cash(r)
        if abs(gap) <= TOL:
            continue
        mv = stl_by_inv.get(r["invoice_id"], [])
        other = [s for s in mv if s["status"] == "settled" and eff(s)[0] != r["currency"]]
        conv = sum((eff(s)[1] * rate(r["currency"], d(s["settlement_date"])) /
                    rate(eff(s)[0], d(s["settlement_date"])) for s in other), ZERO)
        pend = sum((eff(s)[1] for s in mv if s["status"] == "pending" and
                    eff(s)[0] == r["currency"]), ZERO)
        any_settled = any(s["status"] == "settled" for s in mv)
        any_pending = any(s["status"] == "pending" for s in mv)
        rem = gap - conv
        band = max(TOL, total * FXPCT / 100)
        if other and abs(rem) <= band:
            sit, amt, sev = "paid_in_other_currency", abs(gap), "Low"
        elif rem < -TOL:
            sit, amt, sev = "overpaid", abs(rem), "Medium"
        elif not any_settled and not any_pending and not other:
            sit, amt, sev = "no_cash", gap, "High"
        elif pend >= rem - TOL:
            sit, amt, sev = "pending_only", rem, "Low"
        else:
            sit, amt, sev = "partial", rem, "Medium"
        add("R5_INVOICE_CASH_GAP", r["invoice_id"], amt, r["currency"], sev, sit, r["deal_id"])
    # R6 / R7
    for s in vis_stl:
        if s["status"] != "settled":
            continue
        did = inv_all[s["invoice_id"]]["deal_id"] if s["invoice_id"] else ""
        if s["instructed_currency"] and s["instructed_currency"] != s["currency"]:
            sd = d(s["settlement_date"])
            S, I = Decimal(s["settled_amount"]), Decimal(s["instructed_amount"])
            ref = rate(s["currency"], sd) / rate(s["instructed_currency"], sd)
            impl = S / I
            dev = abs(impl - ref) / ref * 100
            dev_alt = abs(impl - ref) / impl * 100
            assert (dev > FXPCT) == (dev_alt > FXPCT), ("R6 normalisation-dependent", s)
            if dev > FXPCT:
                add("R6_FX_RATE_DISCREPANCY", s["settlement_id"], abs(I - S / ref),
                    s["instructed_currency"], None,
                    "below_reference" if impl < ref else "above_reference", did)
        if not s["invoice_id"]:
            sit = "no_invoice"
        elif inv_all[s["invoice_id"]]["status"] == "void":
            sit = "void_invoice"
        elif d(inv_all[s["invoice_id"]]["issue_date"]) > AS_OF:
            sit = "invoice_not_issued"
        else:
            continue
        add("R7_UNAPPLIED_CASH", s["settlement_id"], Decimal(s["settled_amount"]), s["currency"],
            None, sit, did)

    # finalise amounts, EUR, severity
    for f in out:
        f["amount_raw"] = f["amount"]
        f["amount"] = q2(f["amount"])
        r_asof = rate(f["ccy"], AS_OF)
        f["eur"] = q2(f["amount"] / r_asof)
        eur_unrounded = q2(f["amount_raw"] / r_asof)
        assert eur_unrounded == f["eur"], ("EUR rounding path-dependent", f)
        if f["sev"] is None:
            f["sev"] = "High" if f["eur"] >= 1000 else "Medium" if f["eur"] >= 100 else "Low"
            if f["ccy"] != "EUR" or f["amount_raw"] != f["amount"]:
                for b in (Decimal(100), Decimal(1000)):
                    assert abs(f["eur"] - b) > 1, ("non-EUR amount too close to a band", f)
    sev_rank = {"High": 0, "Medium": 1, "Low": 2}
    out.sort(key=lambda f: (sev_rank[f["sev"]], -f["eur"], f["rule"], f["eid"]))
    return out


# --------------------------------------------------------------------------------------
# Contract self-check (contract content embedded from the *.contract.json files)
# --------------------------------------------------------------------------------------
CUR = ["EUR", "USD", "GBP"]
CONTRACTS = {
    "crm_deals": {"pk": ["deal_id"], "cols": {
        "deal_id": ("string", True, {"pattern": r"^D-[0-9]{4}$"}),
        "account_name": ("string", True, {"max_length": 120, "formula_safe": True}),
        "stage": ("enum", True, {"values": ["prospecting", "qualified", "proposal", "negotiation",
                                            "closed_won", "closed_lost"]}),
        "close_date": ("date", True, {}),
        "plan_tier": ("enum", True, {"values": TIERS}),
        "billing_cycle": ("enum", True, {"values": ["monthly", "annual"]}),
        "currency": ("enum", True, {"values": CUR}),
        "contracted_mrr": ("decimal", True, {"scale": 2, "min": 0}),
        "discount_pct": ("decimal", True, {"scale": 2, "min": 0, "max": 100}),
        "payment_terms_days": ("integer", True, {"min": 0, "max": 180}),
        "approval_status": ("enum", True, {"values": ["not_required", "pending", "approved",
                                                      "rejected"]}),
        "owner": ("string", True, {"formula_safe": True}),
    }},
    "billing_invoices": {"pk": ["invoice_id"], "cols": {
        "invoice_id": ("string", True, {"pattern": r"^INV-[0-9]{5}$"}),
        "deal_id": ("string", True, {"pattern": r"^D-[0-9]{4}$"}),
        "account_name": ("string", True, {"formula_safe": True}),
        "billing_period_start": ("date", True, {}),
        "issue_date": ("date", True, {}),
        "due_date": ("date", True, {}),
        "currency": ("enum", True, {"values": CUR}),
        "billed_amount": ("decimal", True, {"scale": 2, "min": 0}),
        "tax_amount": ("decimal", True, {"scale": 2, "min": 0}),
        "status": ("enum", True, {"values": ["paid", "open", "past_due", "failed", "void"]}),
        "attempt_count": ("integer", True, {"min": 0}),
        "last_failure_reason": ("enum", False, {"values": ["card_declined", "insufficient_funds",
                                                           "expired_card"]}),
    }},
    "bank_settlements": {"pk": ["settlement_id"], "cols": {
        "settlement_id": ("string", True, {"pattern": r"^STL-[0-9]{5}$"}),
        "invoice_id": ("string", False, {"pattern": r"^INV-[0-9]{5}$"}),
        "settlement_date": ("date", True, {}),
        "settled_amount": ("decimal", True, {"scale": 2, "min": 0}),
        "currency": ("enum", True, {"values": CUR}),
        "payment_method": ("enum", True, {"values": ["card", "sepa_debit", "ach_debit",
                                                     "bank_transfer"]}),
        "status": ("enum", True, {"values": ["settled", "pending", "reversed"]}),
        "instructed_currency": ("enum", False, {"values": CUR}),
        "instructed_amount": ("decimal", False, {"scale": 2, "min": 0}),
    }},
    "revops_policy": {"pk": ["policy_key"], "cols": {
        "policy_key": ("enum", True, {"values": [p[0] for p in POLICY]}),
        "value": ("decimal", True, {"min": 0}),
        "unit": ("enum", True, {"values": ["percent", "days", "attempts", "currency_amount"]}),
        "owner": ("string", True, {}),
        "description": ("string", True, {}),
    }},
    "fx_rates": {"pk": ["rate_date", "base_currency", "quote_currency"], "cols": {
        "rate_date": ("date", True, {}),
        "base_currency": ("enum", True, {"values": ["EUR"]}),
        "quote_currency": ("enum", True, {"values": ["USD", "GBP"]}),
        "fx_rate": ("decimal", True, {"scale": 6, "min": Decimal("0.000001")}),
        "source": ("enum", True, {"values": ["ECB_REF", "FED_REF", "BOE_REF", "SYNTHETIC_REF"]}),
    }},
}


def check_contract(name, header, rows):
    c = CONTRACTS[name]
    errs = []
    if list(header) != list(c["cols"]) and set(header) != set(c["cols"]):
        errs.append(f"{name}: header mismatch")
    seen = set()
    for i, r in enumerate(rows, start=2):
        if set(r) != set(header):
            errs.append(f"{name}:{i} ragged")
        for col, (typ, req, opt) in c["cols"].items():
            v = r[col]
            if v == "":
                if req:
                    errs.append(f"{name}:{i}:{col} required")
                continue
            if v != v.strip() or "\n" in v or "\r" in v:
                errs.append(f"{name}:{i}:{col} whitespace")
            if opt.get("formula_safe") and v[0] in "=+-@\t\r":
                errs.append(f"{name}:{i}:{col} formula")
            if "pattern" in opt and not re.fullmatch(opt["pattern"], v):
                errs.append(f"{name}:{i}:{col} pattern {v}")
            if "max_length" in opt and len(v) > opt["max_length"]:
                errs.append(f"{name}:{i}:{col} too long")
            if typ == "enum" and v not in opt["values"]:
                errs.append(f"{name}:{i}:{col} enum {v}")
            if typ == "date":
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
                    errs.append(f"{name}:{i}:{col} date {v}")
                else:
                    try:
                        d(v)
                    except ValueError:
                        errs.append(f"{name}:{i}:{col} date {v}")
            if typ == "integer":
                if not re.fullmatch(r"[0-9]+", v):
                    errs.append(f"{name}:{i}:{col} int {v}")
                else:
                    n = int(v)
                    if n < opt.get("min", n) or n > opt.get("max", n):
                        errs.append(f"{name}:{i}:{col} int range {v}")
            if typ == "decimal":
                sc = opt.get("scale")
                pat = r"[0-9]+(\.[0-9]+)?" if sc is None else r"[0-9]+(\.[0-9]{1,%d})?" % sc
                if not re.fullmatch(pat, v):
                    errs.append(f"{name}:{i}:{col} decimal {v}")
                else:
                    x = Decimal(v)
                    if "min" in opt and x < Decimal(opt["min"]):
                        errs.append(f"{name}:{i}:{col} below min {v}")
                    if "max" in opt and x > Decimal(opt["max"]):
                        errs.append(f"{name}:{i}:{col} above max {v}")
        key = tuple(r[k] for k in c["pk"])
        if key in seen:
            errs.append(f"{name}:{i} duplicate key {key}")
        seen.add(key)
    return errs


def check_all(deals, invoices, settlements, policy_rows, fx_rows):
    errs = []
    errs += check_contract("crm_deals", DEAL_COLS, deals)
    errs += check_contract("billing_invoices", INV_COLS, invoices)
    errs += check_contract("bank_settlements", STL_COLS, settlements)
    errs += check_contract("revops_policy", POL_COLS, policy_rows)
    errs += check_contract("fx_rates", FX_COLS, fx_rows)
    deal_ids = {r["deal_id"] for r in deals}
    inv_ids = {r["invoice_id"] for r in invoices}
    for r in deals:
        if r["stage"] == "closed_won" and Decimal(r["contracted_mrr"]) <= 0:
            errs.append(f"DEAL-R1 {r['deal_id']}")
    for r in invoices:
        if r["deal_id"] not in deal_ids:
            errs.append(f"FK invoice {r['invoice_id']}")
        if d(r["due_date"]) < d(r["issue_date"]):
            errs.append(f"INV-R1 {r['invoice_id']}")
        if r["status"] == "failed" and not r["last_failure_reason"]:
            errs.append(f"INV-R2 {r['invoice_id']}")
    for r in settlements:
        if r["invoice_id"] and r["invoice_id"] not in inv_ids:
            errs.append(f"FK settlement {r['settlement_id']}")
        if bool(r["instructed_currency"]) != bool(r["instructed_amount"]):
            errs.append(f"STL-R1 {r['settlement_id']}")
        if r["instructed_currency"] and r["instructed_currency"] == r["currency"] and \
                Decimal(r["instructed_amount"]) != Decimal(r["settled_amount"]):
            errs.append(f"STL-R2 {r['settlement_id']}")
    keys = [r["policy_key"] for r in policy_rows]
    for k, *_ in POLICY:
        if keys.count(k) != 1:
            errs.append(f"POL-R1 {k}")
    # FX-R1 / FX-R2
    have = {(r["rate_date"], r["quote_currency"]) for r in fx_rows}
    used = {r["currency"] for r in deals} | {r["currency"] for r in invoices} | \
        {r["currency"] for r in settlements} | {r["instructed_currency"] for r in settlements}
    for c in used - {"", "EUR"}:
        if (AS_OF.isoformat(), c) not in have:
            errs.append(f"FX-R1 {c}")
    for s in settlements:
        for c in (s["currency"], s["instructed_currency"]):
            if c and c != "EUR" and (s["settlement_date"], c) not in have:
                errs.append(f"FX-R2 {s['settlement_id']} {c}")
    if errs:
        raise SystemExit("CONTRACT SELF-CHECK FAILED:\n" + "\n".join(errs[:50]))


# --------------------------------------------------------------------------------------
def write_csv(path: Path, cols, rows):
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in cols})


def main(argv):
    out_dir = Path(argv[1]) if len(argv) > 1 else \
        Path(__file__).resolve().parent.parent / "blind_test_data"
    out_dir.mkdir(parents=True, exist_ok=True)

    g = G()
    order = sorted(B, key=lambda f: hashlib.sha256(f.__name__.encode()).hexdigest())
    for fn in order:
        fn(g)

    deals = [{k: r[k] for k in DEAL_COLS} for r in g.deals]
    invoices, settlements = g.invoices, g.settlements

    # FX: every day from the earliest date in the data through the latest (>= as_of)
    all_dates = [d(r["close_date"]) for r in deals] + \
        [d(r[c]) for r in invoices for c in ("billing_period_start", "issue_date", "due_date")] + \
        [d(r["settlement_date"]) for r in settlements] + [AS_OF]
    start, end = min(all_dates), max(all_dates)
    fx_rows, rates = [], {}
    day = start
    while day <= end:
        for c in ("USD", "GBP"):
            v = fx_rate(c, day)
            rates[(day, c)] = v
            fx_rows.append({"rate_date": day.isoformat(), "base_currency": "EUR",
                            "quote_currency": c, "fx_rate": f"{v:.6f}", "source": "SYNTHETIC_REF"})
        day += timedelta(days=1)
    policy_rows = [dict(zip(POL_COLS, p)) for p in POLICY]

    check_all(deals, invoices, settlements, policy_rows, fx_rows)

    findings = evaluate(deals, invoices, settlements, rates)

    # Cross-check the evaluator against the hand-written expectations.
    got = {(f["rule"], f["eid"]): f for f in findings}
    want = {(SHORT_R, eid): (amt, note) for SHORT_R, eid, amt, note in g.expects}
    if set(got) != set(want):
        raise SystemExit(f"EXPECTATION MISMATCH\n missing: {sorted(set(want) - set(got))}\n"
                         f" unexpected: {sorted(set(got) - set(want))}")
    for k, (amt, note) in want.items():
        if amt is not None and got[k]["amount"] != amt:
            raise SystemExit(f"AMOUNT MISMATCH {k}: evaluator {got[k]['amount']} hand {amt}")
        got[k]["scenario"] = note
    # Decoys: never in any finding's entity_id or deal_id
    for key in g.decoys:
        for f in findings:
            if key in (f["eid"], f["deal_id"]):
                raise SystemExit(f"DECOY {key} appears in finding {f['rule']} {f['eid']}")
    # coverage requirements
    by_rule = {r: 0 for r in RULE_OWNER}
    for f in findings:
        by_rule[f["rule"]] += 1
    assert all(v >= 3 for v in by_rule.values()), by_rule
    sits = {(f["rule"], f["note"]) for f in findings}
    for need in [("R2_CONTRACT_INVOICE_MISMATCH", s) for s in
                 ("no_billing_obligation", "currency", "underbilled", "overbilled")] + \
            [("R5_INVOICE_CASH_GAP", s) for s in
             ("paid_in_other_currency", "overpaid", "no_cash", "pending_only", "partial")] + \
            [("R7_UNAPPLIED_CASH", s) for s in ("no_invoice", "void_invoice",
                                                 "invoice_not_issued")] + \
            [("R6_FX_RATE_DISCREPANCY", s) for s in ("below_reference", "above_reference")]:
        assert need in sits, need
    assert len(g.decoys) >= 12
    assert 90 <= len(deals) <= 130, len(deals)

    fin_rows = []
    for f in findings:
        sc = f["scenario"]
        if f["note"]:
            sc = f"{f['note']}: {sc}"
        fin_rows.append({
            "rule_id": f["rule"], "entity_type": RULE_ENTITY[f["rule"]], "entity_id": f["eid"],
            "expected_severity": f["sev"], "owner": RULE_OWNER[f["rule"]],
            "amount_at_risk": str(f["amount"]), "currency": f["ccy"],
            "amount_at_risk_reporting_eur": str(f["eur"]), "scenario": sc,
        })

    write_csv(out_dir / "crm_deals.csv", DEAL_COLS, deals)
    write_csv(out_dir / "billing_invoices.csv", INV_COLS, invoices)
    write_csv(out_dir / "bank_settlements.csv", STL_COLS, settlements)
    write_csv(out_dir / "revops_policy.csv", POL_COLS, policy_rows)
    write_csv(out_dir / "fx_rates.csv", FX_COLS, fx_rows)
    write_csv(out_dir / "expected_findings.csv", FINDING_COLS, fin_rows)

    manifest = {
        "dataset": "blind_test_data",
        "description": ("Blind validation set for the RevOps Reconciliation Gate: synthetic B2B "
                        "SaaS books (EUR/USD/GBP) crossing the 2026 year end, with clean deals, "
                        "scenario deals for R1-R9 and decoys. Ground truth computed independently "
                        "from contracts/README.md."),
        "as_of_date": AS_OF.isoformat(),
        "generator": "tools/generate_blind_test.py (independent author, written from "
                     "contracts/README.md only)",
        "counts": {"deals": len(deals), "invoices": len(invoices),
                   "settlements": len(settlements), "fx_rates": len(fx_rows),
                   "expected_findings": len(fin_rows)},
        "expected_findings_by_rule": by_rule,
        "decoys": dict(sorted(g.decoys.items())),
        "reporting_currency": "EUR",
        "fx_closing_rates_as_of": {"USD": f"{rates[(AS_OF, 'USD')]:.6f}",
                                   "GBP": f"{rates[(AS_OF, 'GBP')]:.6f}"},
    }
    with (out_dir / "manifest.json").open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {out_dir}: {manifest['counts']}")
    print(json.dumps(by_rule))


if __name__ == "__main__":
    main(sys.argv)
