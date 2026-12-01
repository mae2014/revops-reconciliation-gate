"""Independent generator for the blind validation set (`blind_test_data/`).

Written from `contracts/README.md` only, without reusing `generate_sample_data.py` or any engine
code. It differs from the sample on purpose:

* another as-of date (2026-12-31) and other policy thresholds (cap 12 %, 5 days, 3 attempts,
  10 days, FX tolerance 1.50 %), so hard-coded values would fail;
* a seeded random mix of clean activity, planted cases and decoys, with shuffled identifiers;
* edge cases absent from the sample: non-EUR cross conversion (USD paid in GBP), favourable FX
  deviation, triplicate invoices, partial payment plus reversal, mixed settled + pending cover.

The engine must never read `expected_findings.csv`; only `engine/benchmark.py` does.

Usage:  python tools/generate_blind_test.py [output_dir]
"""

from __future__ import annotations

import csv
import json
import random
import sys
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

SEED = 20270101
AS_OF = date(2026, 12, 31)
FX_FROM = date(2026, 5, 1)
CAP, MAX_DAYS, CRIT_ATTEMPTS, CRIT_DAYS = Decimal("12"), 5, 3, 10
TOL, FX_TOL = Decimal("0.01"), Decimal("1.50")
TAX = {"EUR": Decimal("0.21"), "GBP": Decimal("0.20"), "USD": Decimal("0.085")}
OWNER = {
    "R1": "Billing Lead",
    "R2": "Billing Lead",
    "R3": "VP Sales",
    "R4": "Billing Support",
    "R5": "AR / Billing Ops",
    "R6": "Treasury",
    "R7": "AR / Billing Ops",
    "R8": "Billing Lead",
}
RULE = {
    "R1": "R1_UNBILLED_WON",
    "R2": "R2_CONTRACT_INVOICE_MISMATCH",
    "R3": "R3_UNAUTHORIZED_DISCOUNT",
    "R4": "R4_FAILED_PAYMENT_DUNNING",
    "R5": "R5_INVOICE_CASH_GAP",
    "R6": "R6_FX_RATE_DISCREPANCY",
    "R7": "R7_UNAPPLIED_CASH",
    "R8": "R8_DUPLICATE_INVOICE",
}
D = Decimal


def c2(x) -> Decimal:
    return D(x).quantize(D("0.01"), rounding=ROUND_HALF_UP)


def next_month(d: date) -> date:
    y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    for day in (d.day, 30, 29, 28):
        try:
            return date(y, m, day)
        except ValueError:
            continue
    raise AssertionError


@dataclass
class World:
    rng: random.Random
    rates: dict = field(default_factory=dict)
    deals: list = field(default_factory=list)
    invoices: list = field(default_factory=list)
    stls: list = field(default_factory=list)
    truth: list = field(default_factory=list)
    decoys: dict = field(default_factory=dict)
    names: set = field(default_factory=set)

    # ---- reference data ---------------------------------------------------------------------
    def build_rates(self) -> None:
        for ccy, start in (("USD", 1085000), ("GBP", 855000)):  # micro-units
            level, day = start, FX_FROM
            while day <= AS_OF:
                self.rates[(day, ccy)] = D(level).scaleb(-6)
                level += self.rng.randint(-2500, 2500)
                day += timedelta(days=1)

    def per_eur(self, ccy: str, day: date) -> Decimal:
        return D(1) if ccy == "EUR" else self.rates[(day, ccy)]

    def eur_at_close(self, amount: Decimal, ccy: str) -> Decimal:
        return c2(c2(amount) / self.per_eur(ccy, AS_OF))

    def band(self, amount: Decimal, ccy: str) -> str:
        eur = self.eur_at_close(amount, ccy)
        return "High" if eur >= 1000 else "Medium" if eur >= 100 else "Low"

    # ---- builders ---------------------------------------------------------------------------
    def name(self) -> str:
        a = [
            "Northgate",
            "Saffron",
            "Quayside",
            "Bramble",
            "Cobalt",
            "Fennel",
            "Harrow",
            "Juniper",
            "Kestrel",
            "Larch",
            "Marlow",
            "Nettle",
            "Oriel",
            "Pewter",
            "Quince",
            "Rowan",
            "Sorrel",
            "Thistle",
            "Umber",
            "Vellum",
            "Wren",
            "Yarrow",
            "Alder",
            "Birch",
            "Cinder",
            "Dover",
            "Ember",
            "Flint",
            "Garnet",
            "Heron",
        ]
        b = [
            "Analytics",
            "Freight",
            "Clinics",
            "Studios",
            "Robotics",
            "Insurance",
            "Foods",
            "Energy",
            "Legal",
            "Media",
            "Labs",
            "Retail",
            "Hotels",
            "Mobility",
            "Security",
            "Schools",
        ]
        sfx = ["Ltd", "PLC", "GmbH", "SAS", "BV", "Inc", "LLC", "AB"]
        while True:
            n = f"{self.rng.choice(a)} {self.rng.choice(b)} {self.rng.choice(sfx)}"
            if n not in self.names:
                self.names.add(n)
                return n

    def deal(
        self,
        *,
        ccy=None,
        cycle=None,
        mrr=None,
        disc=None,
        approval="not_required",
        stage="closed_won",
        close=None,
        terms=None,
    ) -> dict:
        r = self.rng
        d = {
            "deal_id": None,
            "account_name": self.name(),
            "stage": stage,
            "close_date": close or (date(2026, 6, 1) + timedelta(days=r.randint(0, 170))),
            "plan_tier": r.choice(["starter", "growth", "enterprise"]),
            "billing_cycle": cycle or r.choices(["monthly", "annual"], [4, 1])[0],
            "currency": ccy or r.choices(["EUR", "GBP", "USD"], [4, 3, 3])[0],
            "contracted_mrr": D(mrr) if mrr is not None else c2(D(r.randint(150, 6000)) + D(r.randint(0, 99)) / 100),
            "discount_pct": D(disc) if disc is not None else r.choice([D(0), D(5), D(10), CAP]),
            "payment_terms_days": terms if terms is not None else r.choice([7, 14, 30, 45, 60]),
            "approval_status": approval,
            "owner": r.choice(["T. Brandt", "N. Achieng", "C. Moreau", "P. Hughes", "Y. Sato"]),
        }
        self.deals.append(d)
        return d

    def amount(self, d: dict) -> Decimal:
        return c2(d["contracted_mrr"] * (12 if d["billing_cycle"] == "annual" else 1))

    def invoice(
        self,
        d: dict,
        period: date,
        *,
        billed=None,
        ccy=None,
        status=None,
        attempts=None,
        reason="",
        issue=None,
        due=None,
    ) -> dict:
        ccy = ccy or d["currency"]
        billed = c2(billed if billed is not None else self.amount(d))
        issue = issue or period
        due = due or issue + timedelta(days=d["payment_terms_days"])
        inv = {
            "invoice_id": None,
            "deal": d,
            "account_name": d["account_name"],
            "billing_period_start": period,
            "issue_date": issue,
            "due_date": due,
            "currency": ccy,
            "billed_amount": billed,
            "tax_amount": c2(billed * TAX[ccy]),
            "status": status or ("paid" if due <= AS_OF else "open"),
            "attempt_count": attempts
            if attempts is not None
            else (1 if (status or "") == "paid" or due <= AS_OF else 0),
            "last_failure_reason": reason,
        }
        self.invoices.append(inv)
        return inv

    def total(self, inv: dict) -> Decimal:
        return inv["billed_amount"] + inv["tax_amount"]

    def settle(
        self,
        inv: dict | None,
        amount: Decimal,
        ccy: str,
        day: date,
        *,
        status="settled",
        instructed: tuple[str, Decimal] | None = None,
    ) -> dict:
        s = {
            "settlement_id": None,
            "invoice": inv,
            "settlement_date": day,
            "settled_amount": c2(amount),
            "currency": ccy,
            "payment_method": self.rng.choice(["card", "sepa_debit", "ach_debit", "bank_transfer"]),
            "status": status,
            "instructed_currency": instructed[0] if instructed else "",
            "instructed_amount": c2(instructed[1]) if instructed else "",
        }
        self.stls.append(s)
        return s

    def pay_clean(self, inv: dict) -> None:
        """Full payment: same currency, split in parts, or converted within tolerance."""
        r, tot = self.rng, self.total(inv)
        day = min(AS_OF, inv["due_date"] - timedelta(days=r.randint(0, 5)))
        day = max(day, inv["issue_date"])
        mode = r.choices(["single", "split", "fx"], [7, 2, 2])[0]
        if mode == "split":
            n = r.choice([2, 3])
            parts = [c2(tot * D(r.randint(20, 40)) / 100) for _ in range(n - 1)]
            parts.append(tot - sum(parts))
            for i, p in enumerate(parts):
                self.settle(inv, p, inv["currency"], max(inv["issue_date"], day - timedelta(days=n - 1 - i)))
        elif mode == "fx":
            credited = r.choice([c for c in ("EUR", "GBP", "USD") if c != inv["currency"]])
            ref = self.per_eur(credited, day) / self.per_eur(inv["currency"], day)
            dev = D(r.randint(-60, 60)) / 10000  # within +/- 0.60 %
            self.settle(inv, tot * ref * (1 + dev), credited, day, instructed=(inv["currency"], tot))
        else:
            self.settle(inv, tot, inv["currency"], day)

    def bill_clean(self, d: dict, *, pay=True) -> list[dict]:
        out, period = [], d["close_date"]
        step_annual = d["billing_cycle"] == "annual"
        while period <= AS_OF:
            inv = self.invoice(d, period, issue=period + timedelta(days=self.rng.randint(0, 2)))
            if inv["status"] == "paid" and pay:
                self.pay_clean(inv)
            out.append(inv)
            if step_annual:
                break
            period = next_month(period)
        return out

    def expect(
        self, code: str, etype: str, entity: dict, *, severity: str, amount: Decimal, ccy: str, why: str
    ) -> None:
        self.truth.append(
            {
                "code": code,
                "etype": etype,
                "entity": entity,
                "severity": severity,
                "amount": c2(amount),
                "ccy": ccy,
                "why": why,
            }
        )

    def decoy(self, entity: dict, why: str) -> None:
        self.decoys[id(entity)] = (entity, why)


# -------------------------------------------------------------------------------------------------
def _count(w: World) -> int:
    """How many planted cases of one kind (2 to 4), drawn from the seeded generator."""
    return w.rng.randint(2, 4)


def _clean_activity(w: World) -> None:
    """Clean activity: billed and paid as contracted."""
    for _ in range(70):
        w.bill_clean(w.deal())


def _r1_unbilled_won(w: World) -> None:
    """R1 unbilled."""
    r = w.rng
    for i in range(_count(w)):
        d = w.deal(close=AS_OF - timedelta(days=r.randint(MAX_DAYS + 1, 80)))
        if i == 0:  # a voided invoice does not count as billing
            w.invoice(d, d["close_date"], status="void", attempts=0)
        w.expect(
            "R1",
            "deal",
            d,
            severity="High",
            amount=w.amount(d),
            ccy=d["currency"],
            why=f"won {(AS_OF - d['close_date']).days} days ago, never invoiced",
        )
    w.decoy(w.deal(close=AS_OF - timedelta(days=MAX_DAYS)), f"closed exactly {MAX_DAYS} days ago")
    w.decoy(w.deal(stage="proposal", close=AS_OF - timedelta(days=40)), "still a proposal")
    w.decoy(w.deal(stage="closed_lost", close=AS_OF - timedelta(days=40)), "lost deal")


def _r2_contract_mismatch(w: World) -> None:
    """R2 contract vs invoice."""
    r = w.rng
    variants = ["low", "hundred", "high", "currency"]
    r.shuffle(variants)
    for v in variants[: _count(w)]:
        d = w.deal(cycle="monthly", close=date(2026, 12, r.randint(1, 20)), terms=30)
        exp = w.amount(d)
        if v == "currency":
            other = r.choice([c for c in ("EUR", "GBP", "USD") if c != d["currency"]])
            w.invoice(d, d["close_date"], ccy=other, status="open", attempts=0)
            w.expect(
                "R2",
                "invoice",
                w.invoices[-1],
                severity="High",
                amount=exp,
                ccy=d["currency"],
                why=f"invoiced in {other}",
            )
            continue
        diff = {
            "low": D("0.02") + D(r.randint(0, 9000)) / 100,
            "hundred": D("100.00"),
            "high": D(r.randint(1000, 4000)),
        }[v]
        billed = exp - diff if exp - diff > 0 and r.random() < 0.6 else exp + diff
        inv = w.invoice(d, d["close_date"], billed=billed, status="open", attempts=0)
        sev = "High" if diff >= 1000 else "Medium" if diff >= 100 else "Low"
        w.expect(
            "R2",
            "invoice",
            inv,
            severity=sev,
            amount=abs(billed - exp),
            ccy=d["currency"],
            why=f"{v}: billed {billed} vs {exp}",
        )
    d = w.deal(cycle="monthly", close=date(2026, 12, 3), terms=30)
    w.invoice(d, d["close_date"], billed=w.amount(d) + TOL, status="open", attempts=0)
    w.decoy(d, "billed 0.01 above contract: inside tolerance")


def _r3_unauthorized_discount(w: World) -> None:
    """R3 discounts."""
    r = w.rng
    for disc, status, sev in r.sample(
        [
            ("12.01", "pending", "Medium"),
            ("35.00", "rejected", "High"),
            ("20.00", "not_required", "Medium"),
            ("18.50", "pending", "Medium"),
        ],
        _count(w),
    ):
        d = w.deal(disc=disc, approval=status)
        w.bill_clean(d)
        dd = D(disc)
        amt = 12 * d["contracted_mrr"] / (1 - dd / 100) * (dd - CAP) / 100
        w.expect("R3", "deal", d, severity=sev, amount=amt, ccy=d["currency"], why=f"{disc}% {status}")
    d = w.deal(disc="50.00", approval="approved")
    w.bill_clean(d)
    w.decoy(d, "50% with approval")
    d = w.deal(disc=str(CAP))
    w.bill_clean(d)
    w.decoy(d, "exactly at the cap")
    w.decoy(w.deal(disc="40.00", approval="pending", stage="closed_lost"), "lost deal")


def _r4_failed_payments(w: World) -> None:
    """R4 dunning."""
    r = w.rng
    cases = [
        ("failed", CRIT_ATTEMPTS, 2, "card_declined", "High"),
        ("past_due", 0, CRIT_DAYS, "", "High"),
        ("failed", CRIT_ATTEMPTS - 1, CRIT_DAYS - 1, "insufficient_funds", "Medium"),
        ("past_due", 1, 0, "", "Medium"),
        ("failed", 1, 4, "expired_card", "Medium"),
    ]
    for status, attempts, days, reason, sev in r.sample(cases, _count(w) + 1):
        d = w.deal(cycle="annual", close=AS_OF - timedelta(days=60), terms=30)
        due = AS_OF - timedelta(days=days)
        inv = w.invoice(
            d, d["close_date"], status=status, attempts=attempts, reason=reason, issue=due - timedelta(days=30), due=due
        )
        w.expect(
            "R4",
            "invoice",
            inv,
            severity=sev,
            amount=w.total(inv),
            ccy=d["currency"],
            why=f"{status}, {attempts} attempts, {days} days",
        )
    d = w.deal(cycle="annual", close=AS_OF - timedelta(days=90), terms=30)
    inv = w.invoice(d, d["close_date"], status="open", attempts=0, issue=d["close_date"])
    w.decoy(d, "open and overdue, but not failed or past_due")


def _r5_cash_gaps(w: World) -> None:
    """R5 invoice-to-cash."""
    r = w.rng

    def paid_inv() -> dict:
        d = w.deal(cycle="annual", close=date(2026, 10, r.randint(1, 28)), terms=14)
        return w.invoice(d, d["close_date"], status="paid", attempts=1)

    cases = ["none", "overpaid", "partial_reversed", "pending_partial", "pending_full", "mixed_cover"]
    for case in r.sample(cases, _count(w) + 2):
        inv = paid_inv()
        tot, ccy, day = w.total(inv), inv["currency"], inv["due_date"]
        if case == "none":
            sev, gap = "High", tot
        elif case == "overpaid":
            extra = D(r.randint(50, 300))
            w.settle(inv, tot + extra, ccy, day)
            sev, gap = "Medium", extra
        elif case == "partial_reversed":
            part = c2(tot * D(r.randint(60, 90)) / 100)
            w.settle(inv, tot, ccy, day - timedelta(days=3), status="reversed")
            w.settle(inv, part, ccy, day)
            sev, gap = "Medium", tot - part
        elif case == "pending_partial":
            w.settle(inv, c2(tot / 2), ccy, day)
            w.settle(inv, c2(tot / 5), ccy, day, status="pending")
            sev, gap = "Medium", tot - c2(tot / 2)
        elif case == "pending_full":
            w.settle(inv, tot, ccy, day, status="pending")
            sev, gap = "Low", tot
        else:  # settled part + pending remainder: the gap is covered by pending cash
            part = c2(tot * D("0.4"))
            w.settle(inv, part, ccy, day)
            w.settle(inv, tot - part, ccy, day, status="pending")
            sev, gap = "Low", tot - part
        w.expect("R5", "invoice", inv, severity=sev, amount=gap, ccy=ccy, why=case)
    inv = paid_inv()
    tot = w.total(inv)
    for p in (c2(tot / 3), c2(tot / 3), tot - 2 * c2(tot / 3)):
        w.settle(inv, p, inv["currency"], inv["due_date"])
    w.decoy(inv["deal"], "paid in three exact parts")


def _r6_fx_discrepancy(w: World) -> None:
    """R6 FX."""
    r = w.rng
    fx_cases = [
        ("USD", "GBP", D("-0.022")),
        ("GBP", "EUR", D("0.018")),
        ("EUR", "USD", D("-0.040")),
        ("USD", "EUR", D("-0.031")),
    ]
    for inv_ccy, credited, dev in r.sample(fx_cases, _count(w)):
        d = w.deal(ccy=inv_ccy, cycle="annual", close=date(2026, 11, r.randint(1, 25)), terms=14)
        inv = w.invoice(d, d["close_date"], status="paid", attempts=1)
        day = inv["due_date"]
        ref = w.per_eur(credited, day) / w.per_eur(inv_ccy, day)
        tot = w.total(inv)
        s = w.settle(inv, tot * ref * (1 + dev), credited, day, instructed=(inv_ccy, tot))
        amt = abs(tot - s["settled_amount"] / ref)
        w.expect(
            "R6",
            "settlement",
            s,
            severity=w.band(amt, inv_ccy),
            amount=amt,
            ccy=inv_ccy,
            why=f"{inv_ccy} paid in {credited}, {dev * 100}% vs reference",
        )
    d = w.deal(ccy="USD", cycle="annual", close=date(2026, 11, 9), terms=14)
    inv = w.invoice(d, d["close_date"], status="paid", attempts=1)
    ref = w.per_eur("GBP", inv["due_date"]) / w.per_eur("USD", inv["due_date"])
    w.settle(inv, w.total(inv) * ref * D("0.991"), "GBP", inv["due_date"], instructed=("USD", w.total(inv)))
    w.decoy(d, "converted 0.9% below reference: inside the 1.50% tolerance")


def _r7_unapplied_cash(w: World) -> None:
    """R7 unapplied."""
    r = w.rng
    for ccy, amt in r.sample(
        [("GBP", D("2500.00")), ("USD", D("40.00")), ("EUR", D("450.00")), ("USD", D("1999.99"))], _count(w)
    ):
        s = w.settle(None, amt, ccy, AS_OF - timedelta(days=r.randint(1, 40)))
        w.expect("R7", "settlement", s, severity=w.band(amt, ccy), amount=amt, ccy=ccy, why="no invoice reference")
    w.decoy(w.settle(None, D("820.00"), "EUR", AS_OF - timedelta(days=2), status="pending"), "pending, not cash yet")
    w.decoy(w.settle(None, D("310.00"), "GBP", AS_OF - timedelta(days=9), status="reversed"), "reversed")


def _r8_duplicate_invoices(w: World) -> None:
    """R8 duplicates."""
    r = w.rng
    d = w.deal(cycle="monthly", close=date(2026, 12, 2), terms=30)
    copies = [
        w.invoice(d, d["close_date"], status="open", attempts=0, issue=d["close_date"] + timedelta(days=i))
        for i in range(3)
    ]
    for c in copies[1:]:
        w.expect(
            "R8",
            "invoice",
            c,
            severity=w.band(w.total(c), c["currency"]),
            amount=w.total(c),
            ccy=c["currency"],
            why="triplicate",
        )
    for _ in range(_count(w) - 1):
        d = w.deal(cycle=r.choice(["monthly", "annual"]), close=date(2026, 12, r.randint(1, 15)), terms=45)
        w.invoice(d, d["close_date"], status="open", attempts=0, issue=d["close_date"])  # the original
        dup = w.invoice(d, d["close_date"], status="open", attempts=0, issue=d["close_date"] + timedelta(days=4))
        w.expect(
            "R8",
            "invoice",
            dup,
            severity=w.band(w.total(dup), dup["currency"]),
            amount=w.total(dup),
            ccy=dup["currency"],
            why="duplicate 4 days later",
        )
    d = w.deal(cycle="monthly", close=date(2026, 12, 5), terms=30)
    w.invoice(d, d["close_date"], status="void", attempts=0)
    w.invoice(d, d["close_date"], status="open", attempts=0, issue=d["close_date"] + timedelta(days=1))
    w.decoy(d, "void copy then a single live invoice")


# Scenario order matters: every random draw and every id depends on it.
SCENARIOS = (
    _clean_activity,
    _r1_unbilled_won,
    _r2_contract_mismatch,
    _r3_unauthorized_discount,
    _r4_failed_payments,
    _r5_cash_gaps,
    _r6_fx_discrepancy,
    _r7_unapplied_cash,
    _r8_duplicate_invoices,
)


def build() -> World:
    w = World(random.Random(SEED))
    w.build_rates()
    for scenario in SCENARIOS:
        scenario(w)
    return w


# -------------------------------------------------------------------------------------------------
def write(w: World, out: Path) -> None:
    r = w.rng
    deals = list(w.deals)
    r.shuffle(deals)
    for n, d in enumerate(deals, 2001):
        d["deal_id"] = f"D-{n:04d}"
    for n, inv in enumerate(sorted(w.invoices, key=lambda i: (i["issue_date"], i["deal"]["deal_id"])), 20001):
        inv["invoice_id"] = f"INV-{n:05d}"
    for n, s in enumerate(sorted(w.stls, key=lambda s: (s["settlement_date"], str(s["settled_amount"]))), 60001):
        s["settlement_id"] = f"STL-{n:05d}"
    out.mkdir(parents=True, exist_ok=True)

    def dump(name, header, rows):
        with (out / name).open("w", newline="", encoding="utf-8") as f:
            wr = csv.writer(f, lineterminator="\n")
            wr.writerow(header)
            wr.writerows(rows)

    dump(
        "crm_deals.csv",
        [
            "deal_id",
            "account_name",
            "stage",
            "close_date",
            "plan_tier",
            "billing_cycle",
            "currency",
            "contracted_mrr",
            "discount_pct",
            "payment_terms_days",
            "approval_status",
            "owner",
        ],
        [
            [
                d["deal_id"],
                d["account_name"],
                d["stage"],
                d["close_date"],
                d["plan_tier"],
                d["billing_cycle"],
                d["currency"],
                c2(d["contracted_mrr"]),
                c2(d["discount_pct"]),
                d["payment_terms_days"],
                d["approval_status"],
                d["owner"],
            ]
            for d in sorted(w.deals, key=lambda d: d["deal_id"])
        ],
    )
    dump(
        "billing_invoices.csv",
        [
            "invoice_id",
            "deal_id",
            "account_name",
            "billing_period_start",
            "issue_date",
            "due_date",
            "currency",
            "billed_amount",
            "tax_amount",
            "status",
            "attempt_count",
            "last_failure_reason",
        ],
        [
            [
                i["invoice_id"],
                i["deal"]["deal_id"],
                i["account_name"],
                i["billing_period_start"],
                i["issue_date"],
                i["due_date"],
                i["currency"],
                i["billed_amount"],
                i["tax_amount"],
                i["status"],
                i["attempt_count"],
                i["last_failure_reason"],
            ]
            for i in sorted(w.invoices, key=lambda i: i["invoice_id"])
        ],
    )
    dump(
        "bank_settlements.csv",
        [
            "settlement_id",
            "invoice_id",
            "settlement_date",
            "settled_amount",
            "currency",
            "payment_method",
            "status",
            "instructed_currency",
            "instructed_amount",
        ],
        [
            [
                s["settlement_id"],
                s["invoice"]["invoice_id"] if s["invoice"] else "",
                s["settlement_date"],
                s["settled_amount"],
                s["currency"],
                s["payment_method"],
                s["status"],
                s["instructed_currency"],
                s["instructed_amount"],
            ]
            for s in sorted(w.stls, key=lambda s: s["settlement_id"])
        ],
    )
    dump(
        "revops_policy.csv",
        ["policy_key", "value", "unit", "owner", "description"],
        [
            ["max_discount_pct_without_approval", str(CAP), "percent", "VP Sales", "blind policy"],
            ["max_days_close_to_invoice", str(MAX_DAYS), "days", "Billing Lead", "blind policy"],
            ["dunning_critical_attempts", str(CRIT_ATTEMPTS), "attempts", "Billing Lead", "blind policy"],
            ["dunning_critical_days_past_due", str(CRIT_DAYS), "days", "Billing Lead", "blind policy"],
            ["amount_tolerance", str(TOL), "currency_amount", "Finance Controller", "blind policy"],
            ["fx_tolerance_pct", str(FX_TOL), "percent", "Treasury", "blind policy"],
        ],
    )
    dump(
        "fx_rates.csv",
        ["rate_date", "base_currency", "quote_currency", "fx_rate", "source"],
        [[day, "EUR", ccy, f"{rate:.6f}", "SYNTHETIC_REF"] for (day, ccy), rate in sorted(w.rates.items())],
    )

    def ident(e):
        return e.get("deal_id") or e.get("invoice_id") or e.get("settlement_id")

    dump(
        "expected_findings.csv",
        [
            "rule_id",
            "entity_type",
            "entity_id",
            "expected_severity",
            "owner",
            "amount_at_risk",
            "currency",
            "amount_at_risk_reporting_eur",
            "scenario",
        ],
        sorted(
            [
                [
                    RULE[t["code"]],
                    t["etype"],
                    ident(t["entity"]),
                    t["severity"],
                    OWNER[t["code"]],
                    t["amount"],
                    t["ccy"],
                    w.eur_at_close(t["amount"], t["ccy"]),
                    t["why"],
                ]
                for t in w.truth
            ],
            key=lambda x: (x[0], x[2]),
        ),
    )
    manifest = {
        "dataset": "blind_test_data",
        "description": "Independent blind validation set. Synthetic; every name and figure is fictitious.",
        "as_of_date": AS_OF.isoformat(),
        "generator": "tools/generate_blind_test.py (seeded, independent of generate_sample_data.py)",
        "seed": SEED,
        "decoys": {ident(e): why for e, why in sorted(w.decoys.values(), key=lambda x: ident(x[0]))},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "blind_test_data"
    write(build(), target)
    print(f"written to {target}")
