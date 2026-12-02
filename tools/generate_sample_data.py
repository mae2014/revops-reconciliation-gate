"""Deterministic generator for the synthetic sample dataset.

No randomness: every deal is written out as an explicit scenario, so the dataset and its
ground truth (`expected_findings.csv`) never drift. Re-running the script must produce
byte-identical files.

Usage:  python tools/generate_sample_data.py [output_dir]
"""

from __future__ import annotations

import csv
import json
import sys
from calendar import monthrange
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

AS_OF = date(2026, 11, 30)
CENT = Decimal("0.01")
TAX_RATE = {"EUR": Decimal("0.20"), "GBP": Decimal("0.20"), "USD": Decimal("0.00")}
DEFAULT_METHOD = {"EUR": "sepa_debit", "GBP": "card", "USD": "ach_debit"}

FX_START = date(2026, 8, 1)
SEVERITY_BANDS = ((Decimal("1000"), "High"), (Decimal("100"), "Medium"))
OWNERS = {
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


def fx_rate(ccy: str, on: date) -> Decimal:
    """Units of ccy for 1 EUR. Deterministic synthetic curve, 6 decimals."""
    if ccy == "EUR":
        return Decimal(1)
    i = (on - FX_START).days
    if ccy == "USD":
        return Decimal("1.080000") + Decimal("0.000250") * (((i * 7) % 29) - 14)
    return Decimal("0.850000") + Decimal("0.000200") * (((i * 5) % 23) - 11)


def to_eur(amount: Decimal, ccy: str) -> Decimal:
    return money(amount / fx_rate(ccy, AS_OF))


def band(eur: Decimal) -> str:
    return next((sev for floor, sev in SEVERITY_BANDS if eur >= floor), "Low")


POLICY = {
    "max_discount_pct_without_approval": Decimal("15"),
    "max_days_close_to_invoice": 3,
    "dunning_critical_attempts": 2,
    "dunning_critical_days_past_due": 7,
    "amount_tolerance": Decimal("0.01"),
    "fx_tolerance_pct": Decimal("1.00"),
}


def money(x: Decimal | int | str) -> Decimal:
    return Decimal(x).quantize(CENT, rounding=ROUND_HALF_UP)


def add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, monthrange(y, m)[1]))


@dataclass
class Deal:
    deal_id: str
    account_name: str
    close_date: date
    plan_tier: str
    billing_cycle: str
    currency: str
    contracted_mrr: Decimal
    discount_pct: Decimal = Decimal("0")
    payment_terms_days: int = 30
    approval_status: str = "not_required"
    owner: str = "A. Kamau"
    stage: str = "closed_won"

    @property
    def expected_amount(self) -> Decimal:
        return money(self.contracted_mrr * (12 if self.billing_cycle == "annual" else 1))


@dataclass
class Invoice:
    invoice_id: str
    deal: Deal
    period_start: date
    issue_date: date
    billed_amount: Decimal
    status: str
    attempt_count: int = 1
    last_failure_reason: str = ""
    currency: str | None = None
    account_name: str | None = None
    due_date: date | None = None

    def __post_init__(self) -> None:
        self.currency = self.currency or self.deal.currency
        self.account_name = self.account_name or self.deal.account_name
        self.due_date = self.due_date or self.issue_date + timedelta(days=self.deal.payment_terms_days)

    @property
    def tax_amount(self) -> Decimal:
        return money(self.billed_amount * TAX_RATE[self.currency])

    @property
    def total(self) -> Decimal:
        return self.billed_amount + self.tax_amount


@dataclass
class Settlement:
    settlement_id: str
    invoice_id: str
    settlement_date: date
    settled_amount: Decimal
    currency: str
    payment_method: str
    status: str = "settled"
    instructed_currency: str = ""
    instructed_amount: Decimal | None = None


@dataclass
class Book:
    deals: list[Deal] = field(default_factory=list)
    invoices: list[Invoice] = field(default_factory=list)
    settlements: list[Settlement] = field(default_factory=list)
    expected: list[dict] = field(default_factory=list)
    decoys_extra: dict = field(default_factory=dict)
    _inv: int = 10000
    _stl: int = 50000

    def next_inv(self) -> str:
        self._inv += 1
        return f"INV-{self._inv:05d}"

    def next_stl(self) -> str:
        self._stl += 1
        return f"STL-{self._stl:05d}"

    def expect(
        self, rule: str, entity_type: str, entity_id: str, *, severity: str, amount: Decimal, currency: str, note: str
    ) -> None:
        self.expected.append(
            {
                "rule_id": rule,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "expected_severity": severity,
                "owner": OWNERS[rule],
                "amount_at_risk": f"{money(amount)}",
                "currency": currency,
                "amount_at_risk_reporting_eur": f"{to_eur(money(amount), currency)}",
                "scenario": note,
            }
        )

    # -- builders ---------------------------------------------------------------------------
    def settle(
        self,
        inv: Invoice,
        amount: Decimal | None = None,
        when: date | None = None,
        status: str = "settled",
        method: str | None = None,
    ) -> None:
        self.settlements.append(
            Settlement(
                self.next_stl(),
                inv.invoice_id,
                when or min(inv.due_date - timedelta(days=2), AS_OF),
                money(amount if amount is not None else inv.total),
                inv.currency,
                method or DEFAULT_METHOD[inv.currency],
                status,
            )
        )

    def bill_clean(self, deal: Deal) -> list[Invoice]:
        """Issue every invoice the contract calls for up to AS_OF, paid when due date has passed."""
        self.deals.append(deal)
        step = 12 if deal.billing_cycle == "annual" else 1
        out, period = [], deal.close_date
        while period <= AS_OF:
            issue = deal.close_date + timedelta(days=1) if period == deal.close_date else period
            inv = Invoice(self.next_inv(), deal, period, issue, deal.expected_amount, "open", attempt_count=0)
            if inv.due_date <= AS_OF:
                inv.status, inv.attempt_count = "paid", 1
                self.invoices.append(inv)
                self.settle(inv)
            else:
                self.invoices.append(inv)
            out.append(inv)
            period = add_months(period, step)
        return out


def d(s: str) -> date:
    return date.fromisoformat(s)


def _clean_deals(b: Book) -> None:
    """Clean deals: invoiced on time, paid in full."""
    clean = [
        ("D-1001", "Atlas Freight SAS", "2026-08-18", "growth", "monthly", "EUR", "1450.00"),
        ("D-1002", "Brightline Health Ltd", "2026-08-21", "enterprise", "annual", "GBP", "4200.00"),
        ("D-1003", "Cobalt Analytics Inc", "2026-08-25", "starter", "monthly", "USD", "390.00"),
        ("D-1004", "Delta Agro Coop", "2026-08-29", "growth", "monthly", "EUR", "980.00"),
        ("D-1005", "Equinox Retail GmbH", "2026-09-02", "enterprise", "annual", "EUR", "6100.00"),
        ("D-1006", "Fable Learning Inc", "2026-09-04", "starter", "monthly", "USD", "290.00"),
        ("D-1007", "Granite Legal LLP", "2026-09-08", "growth", "annual", "GBP", "1250.00"),
        ("D-1008", "Harbor Logistics BV", "2026-09-10", "growth", "monthly", "EUR", "1120.00"),
        ("D-1009", "Ion Energy SA", "2026-09-15", "enterprise", "monthly", "EUR", "3800.00"),
        ("D-1010", "Juniper Clinics Inc", "2026-09-17", "growth", "monthly", "USD", "1340.00"),
        ("D-1011", "Kestrel Media Ltd", "2026-09-22", "starter", "annual", "GBP", "240.00"),
        ("D-1012", "Lumen Insurance SA", "2026-09-24", "enterprise", "annual", "EUR", "5200.00"),
        ("D-1013", "Meridian Foods Inc", "2026-09-29", "growth", "monthly", "USD", "860.00"),
        ("D-1014", "Northwind Mobility SAS", "2026-10-01", "starter", "monthly", "EUR", "410.00"),
        ("D-1015", "Orchid Pharma AG", "2026-10-03", "enterprise", "monthly", "EUR", "4400.00"),
        ("D-1016", "Pioneer Telecom Inc", "2026-10-06", "growth", "annual", "USD", "1780.00"),
        ("D-1017", "Quartz Payments Ltd", "2026-10-09", "growth", "monthly", "GBP", "1150.00"),
        ("D-1018", "Riverstone Capital SAS", "2026-10-13", "enterprise", "annual", "EUR", "7300.00"),
        ("D-1019", "Summit Hotels Inc", "2026-10-16", "starter", "monthly", "USD", "350.00"),
        ("D-1020", "Tidewater Shipping BV", "2026-10-20", "growth", "monthly", "EUR", "1270.00"),
        ("D-1021", "Umbra Security Ltd", "2026-10-22", "growth", "annual", "GBP", "1490.00"),
        ("D-1022", "Vertex Construction SA", "2026-10-27", "starter", "monthly", "EUR", "460.00"),
        ("D-1023", "Willow Care Inc", "2026-10-29", "growth", "monthly", "USD", "990.00"),
        ("D-1024", "Xenon Labs GmbH", "2026-11-02", "enterprise", "annual", "EUR", "3900.00"),
        ("D-1025", "Yarrow Farms Coop", "2026-11-04", "starter", "monthly", "EUR", "320.00"),
        ("D-1026", "Zephyr Airlines Ltd", "2026-11-06", "enterprise", "monthly", "GBP", "5600.00"),
        ("D-1027", "Amber Textiles SA", "2026-11-11", "growth", "monthly", "EUR", "1080.00"),
        ("D-1028", "Beacon Schools Inc", "2026-11-13", "starter", "annual", "USD", "270.00"),
        ("D-1029", "Cedar Utilities SAS", "2026-11-18", "growth", "monthly", "EUR", "1210.00"),
        ("D-1030", "Dune Robotics Inc", "2026-11-24", "enterprise", "monthly", "USD", "4100.00"),
    ]
    owners = ["A. Kamau", "L. Diallo", "S. Okafor", "M. Laurent"]
    for i, (did, name, cd, tier, cyc, cur, mrr) in enumerate(clean):
        b.bill_clean(
            Deal(
                did,
                name,
                d(cd),
                tier,
                cyc,
                cur,
                Decimal(mrr),
                Decimal("5") if i % 3 == 0 else Decimal("0"),
                30 if cur != "USD" else 15,
                owner=owners[i % 4],
            )
        )


def _r1_unbilled_won(b: Book) -> None:
    """R1 Unbilled won deals."""
    for did, name, cd, cyc, cur, mrr in [
        ("D-1031", "Ember Studios Ltd", "2026-11-10", "monthly", "GBP", "1680.00"),
        ("D-1032", "Fjord Maritime AS", "2026-10-20", "annual", "EUR", "2950.00"),
        ("D-1033", "Gale Wind Power Inc", "2026-11-20", "monthly", "USD", "2240.00"),
    ]:
        deal = Deal(
            did, name, d(cd), "growth" if cyc == "monthly" else "enterprise", cyc, cur, Decimal(mrr), owner="L. Diallo"
        )
        b.deals.append(deal)
        late = (AS_OF - deal.close_date).days
        b.expect(
            "R1_UNBILLED_WON",
            "deal",
            did,
            severity="High",
            amount=deal.expected_amount,
            currency=cur,
            note=f"closed_won {late} days ago, no invoice",
        )
    # decoys
    b.deals.append(Deal("D-1034", "Helix Bio SAS", d("2026-11-28"), "growth", "monthly", "EUR", Decimal("1300.00")))
    b.deals.append(
        Deal(
            "D-1035",
            "Indigo Travel Ltd",
            d("2026-10-02"),
            "growth",
            "monthly",
            "GBP",
            Decimal("900.00"),
            stage="closed_lost",
        )
    )
    b.deals.append(
        Deal(
            "D-1036",
            "Jade Mining Corp",
            d("2026-12-15"),
            "enterprise",
            "annual",
            "USD",
            Decimal("5000.00"),
            stage="negotiation",
        )
    )
    b.deals.append(
        Deal(
            "D-1037",
            "Koru Housing NZ",
            d("2026-11-27"),
            "starter",
            "monthly",
            "USD",
            Decimal("300.00"),
            payment_terms_days=15,
        )
    )  # exactly 3 days: boundary, no finding


def _r2_contract_mismatch(b: Book) -> None:
    """R2 Contract-to-invoice mismatch."""
    deal = Deal("D-1038", "Lagoon Water SA", d("2026-11-05"), "growth", "monthly", "EUR", Decimal("1200.00"))
    b.deals.append(deal)
    inv = Invoice(b.next_inv(), deal, deal.close_date, d("2026-11-06"), Decimal("1000.00"), "open", 0)
    b.invoices.append(inv)
    b.expect(
        "R2_CONTRACT_INVOICE_MISMATCH",
        "invoice",
        inv.invoice_id,
        severity="Medium",
        amount=Decimal("200.00"),
        currency="EUR",
        note="billed at the old price book rate (1,000 vs 1,200)",
    )

    deal = Deal(
        "D-1039",
        "Mosaic Retail Inc",
        d("2026-10-12"),
        "enterprise",
        "annual",
        "USD",
        Decimal("900.00"),
        payment_terms_days=15,
    )
    b.deals.append(deal)
    inv = Invoice(b.next_inv(), deal, deal.close_date, d("2026-10-13"), Decimal("900.00"), "paid", 1)
    b.invoices.append(inv)
    b.settle(inv)
    b.expect(
        "R2_CONTRACT_INVOICE_MISMATCH",
        "invoice",
        inv.invoice_id,
        severity="High",
        amount=Decimal("9900.00"),
        currency="USD",
        note="annual contract billed one month only (900 vs 10,800)",
    )

    deal = Deal("D-1040", "Nimbus Cloud Ltd", d("2026-10-26"), "starter", "monthly", "GBP", Decimal("450.00"))
    b.deals.append(deal)
    for period, status in [(d("2026-10-26"), "paid"), (d("2026-11-26"), "open")]:
        amount = Decimal("495.00") if status == "paid" else Decimal("450.00")
        inv = Invoice(
            b.next_inv(),
            deal,
            period,
            period + timedelta(days=1 if status == "paid" else 0),
            amount,
            status,
            1 if status == "paid" else 0,
        )
        b.invoices.append(inv)
        if status == "paid":
            b.settle(inv, when=d("2026-11-25"))
            b.expect(
                "R2_CONTRACT_INVOICE_MISMATCH",
                "invoice",
                inv.invoice_id,
                severity="Low",
                amount=Decimal("45.00"),
                currency="GBP",
                note="overbilled by 10% (495 vs 450)",
            )

    # decoy: annual price with cents, billed exactly
    b.bill_clean(
        Deal(
            "D-1041",
            "Orbit Dental Inc",
            d("2026-09-30"),
            "starter",
            "annual",
            "USD",
            Decimal("333.33"),
            payment_terms_days=15,
        )
    )
    # decoy: wrong invoice voided and reissued correctly
    deal = Deal("D-1042", "Prism Optics GmbH", d("2026-11-16"), "growth", "monthly", "EUR", Decimal("1500.00"))
    b.deals.append(deal)
    b.invoices.append(Invoice(b.next_inv(), deal, deal.close_date, d("2026-11-17"), Decimal("1050.00"), "void", 0))
    b.invoices.append(Invoice(b.next_inv(), deal, deal.close_date, d("2026-11-18"), Decimal("1500.00"), "open", 0))


def _r3_unauthorized_discount(b: Book) -> None:
    """R3 Unauthorized discount."""
    for did, name, disc, status, sev in [
        ("D-1043", "Quill Publishing Ltd", "20.00", "pending", "Medium"),
        ("D-1044", "Raven Defence SA", "25.00", "rejected", "High"),
        ("D-1045", "Sable Coffee Inc", "18.00", "not_required", "Medium"),
    ]:
        cur = "GBP" if did == "D-1043" else ("EUR" if did == "D-1044" else "USD")
        deal = Deal(
            did,
            name,
            d("2026-10-05"),
            "growth",
            "monthly",
            cur,
            Decimal("1600.00"),
            Decimal(disc),
            15 if cur == "USD" else 30,
            approval_status=status,
            owner="S. Okafor",
        )
        b.bill_clean(deal)
        list_mrr = deal.contracted_mrr / (1 - deal.discount_pct / 100)
        risk = 12 * list_mrr * (deal.discount_pct - POLICY["max_discount_pct_without_approval"]) / 100
        b.expect(
            "R3_UNAUTHORIZED_DISCOUNT",
            "deal",
            did,
            severity=sev,
            amount=risk,
            currency=cur,
            note=f"{disc}% discount, approval {status}, cap 15%",
        )
    # decoys
    b.bill_clean(
        Deal(
            "D-1046",
            "Tundra Outdoor AS",
            d("2026-10-07"),
            "growth",
            "monthly",
            "EUR",
            Decimal("1400.00"),
            Decimal("22.00"),
            approval_status="approved",
        )
    )
    b.bill_clean(
        Deal(
            "D-1047",
            "Umber Ceramics SA",
            d("2026-10-08"),
            "starter",
            "monthly",
            "EUR",
            Decimal("510.00"),
            Decimal("15.00"),
        )
    )  # exactly at cap
    b.deals.append(
        Deal(
            "D-1048",
            "Vale Minerals Inc",
            d("2026-10-30"),
            "enterprise",
            "annual",
            "USD",
            Decimal("4000.00"),
            Decimal("30.00"),
            approval_status="pending",
            stage="closed_lost",
        )
    )


def _r4_failed_payments(b: Book) -> None:
    """R4 Failed payment & dunning queue."""
    dunning = [
        # deal_id, name, cur, mrr, close, status, attempts, reason, due, severity, note
        (
            "D-1049",
            "Willow Spa Inc",
            "USD",
            "780.00",
            "2026-10-28",
            "failed",
            3,
            "card_declined",
            "2026-11-12",
            "High",
            "3 failed card attempts",
        ),
        (
            "D-1050",
            "Xylo Music Ltd",
            "GBP",
            "640.00",
            "2026-10-19",
            "past_due",
            1,
            "insufficient_funds",
            "2026-11-18",
            "High",
            "12 days past due",
        ),
        (
            "D-1051",
            "Yonder Travel SAS",
            "EUR",
            "880.00",
            "2026-10-27",
            "failed",
            1,
            "expired_card",
            "2026-11-27",
            "Medium",
            "expired card, 3 days past due, 1 attempt",
        ),
        (
            "D-1052",
            "Zinc Fabrication Inc",
            "USD",
            "1520.00",
            "2026-11-10",
            "past_due",
            0,
            "",
            "2026-11-26",
            "Medium",
            "bank transfer not received, 4 days past due",
        ),
    ]
    for did, name, cur, mrr, cd, status, attempts, reason, due, sev, note in dunning:
        cycle = "monthly" if d(cd).month == 11 else "annual"  # no missing recurring invoice
        deal = Deal(
            did,
            name,
            d(cd),
            "growth",
            cycle,
            cur,
            Decimal(mrr),
            owner="M. Laurent",
            payment_terms_days=(d(due) - (d(cd) + timedelta(days=1))).days,
        )
        b.deals.append(deal)
        inv = Invoice(
            b.next_inv(),
            deal,
            deal.close_date,
            deal.close_date + timedelta(days=1),
            deal.expected_amount,
            status,
            attempts,
            reason,
        )
        b.invoices.append(inv)
        b.expect(
            "R4_FAILED_PAYMENT_DUNNING",
            "invoice",
            inv.invoice_id,
            severity=sev,
            amount=inv.total,
            currency=cur,
            note=note,
        )
    # decoy: open, not yet due
    b.bill_clean(Deal("D-1053", "Acorn Pets Ltd", d("2026-11-25"), "starter", "monthly", "GBP", Decimal("260.00")))


def _r5_cash_gaps(b: Book) -> None:
    """R5 Invoice-to-cash reconciliation gap."""

    def paid_invoice(did: str, name: str, cur: str, mrr: str, cd: str) -> Invoice:
        cycle = "monthly" if d(cd).month == 11 else "annual"  # no missing recurring invoice
        deal = Deal(did, name, d(cd), "growth", cycle, cur, Decimal(mrr), owner="A. Kamau")
        b.deals.append(deal)
        inv = Invoice(
            b.next_inv(), deal, deal.close_date, deal.close_date + timedelta(days=1), deal.expected_amount, "paid", 1
        )
        b.invoices.append(inv)
        return inv

    inv = paid_invoice("D-1054", "Basil Kitchens SAS", "EUR", "1350.00", "2026-10-14")
    b.expect(
        "R5_INVOICE_CASH_GAP",
        "invoice",
        inv.invoice_id,
        severity="High",
        amount=inv.total,
        currency="EUR",
        note="marked paid, no settlement at the bank",
    )

    inv = paid_invoice("D-1055", "Coral Events Inc", "USD", "2000.00", "2026-11-02")
    b.settle(inv, amount=Decimal("1800.00"), when=d("2026-11-20"))
    b.expect(
        "R5_INVOICE_CASH_GAP",
        "invoice",
        inv.invoice_id,
        severity="Medium",
        amount=Decimal("200.00"),
        currency="USD",
        note="marked paid, only 1,800 of 2,000 received",
    )

    inv = paid_invoice("D-1056", "Dahlia Fashion Ltd", "GBP", "1100.00", "2026-10-09")
    b.settle(inv, when=d("2026-11-06"))
    b.settlements[-1].status = "reversed"
    b.settlements[-1].payment_method = "card"
    b.expect(
        "R5_INVOICE_CASH_GAP",
        "invoice",
        inv.invoice_id,
        severity="High",
        amount=inv.total,
        currency="GBP",
        note="card payment reversed (chargeback), invoice still paid",
    )

    # decoy: two partial settlements adding up exactly
    inv = paid_invoice("D-1057", "Elm Accounting SA", "EUR", "1000.00", "2026-11-03")
    b.settle(inv, amount=Decimal("700.00"), when=d("2026-11-10"), method="bank_transfer")
    b.settle(inv, amount=inv.total - Decimal("700.00"), when=d("2026-11-14"), method="bank_transfer")

    inv = paid_invoice("D-1058", "Fern Logistics Inc", "USD", "1250.00", "2026-11-12")
    b.settle(inv, when=d("2026-11-29"), status="pending")
    b.expect(
        "R5_INVOICE_CASH_GAP",
        "invoice",
        inv.invoice_id,
        severity="Low",
        amount=inv.total,
        currency="USD",
        note="marked paid, ACH debit still pending",
    )


def _r2_currency_edge(b: Book) -> None:
    """Edge: invoice currency differs from contract currency (R2)."""
    deal = Deal(
        "D-1059",
        "Garnet Mining Inc",
        d("2026-11-03"),
        "enterprise",
        "monthly",
        "USD",
        Decimal("3200.00"),
        payment_terms_days=30,
    )
    b.deals.append(deal)
    inv = Invoice(b.next_inv(), deal, deal.close_date, d("2026-11-04"), Decimal("3200.00"), "open", 0, currency="EUR")
    b.invoices.append(inv)
    b.expect(
        "R2_CONTRACT_INVOICE_MISMATCH",
        "invoice",
        inv.invoice_id,
        severity="High",
        amount=Decimal("3200.00"),
        currency="USD",
        note="invoiced in EUR on a USD contract",
    )


def _r7_unapplied_cash(b: Book) -> None:
    """R7 Unapplied cash."""
    for cur, amount, when in [("EUR", "1476.00", "2026-11-23"), ("USD", "85.00", "2026-11-26")]:
        stl = Settlement(b.next_stl(), "", d(when), Decimal(amount), cur, "bank_transfer")
        b.settlements.append(stl)
        b.expect(
            "R7_UNAPPLIED_CASH",
            "settlement",
            stl.settlement_id,
            severity=band(to_eur(Decimal(amount), cur)),
            amount=Decimal(amount),
            currency=cur,
            note="cash received with no invoice reference",
        )
    # decoy: unapplied but still pending, not cash yet
    b.settlements.append(
        Settlement(b.next_stl(), "", d("2026-11-29"), Decimal("300.00"), "GBP", "bank_transfer", status="pending")
    )
    b.decoys_extra[f"STL-{b._stl:05d}"] = "unapplied movement still pending: not cash yet"


def _r6_fx_discrepancy(b: Book) -> None:
    """R6 FX rate discrepancy (invoice paid in another currency)."""

    def cross_paid(
        *, did: str, name: str, cur: str, cycle: str, mrr: str, cd: str, terms: int, pay_day: str, deviation: Decimal
    ) -> tuple[Invoice, Settlement, Decimal]:
        deal = Deal(did, name, d(cd), "growth", cycle, cur, Decimal(mrr), payment_terms_days=terms, owner="S. Okafor")
        b.deals.append(deal)
        inv = Invoice(
            b.next_inv(), deal, deal.close_date, deal.close_date + timedelta(days=1), deal.expected_amount, "paid", 1
        )
        b.invoices.append(inv)
        when = d(pay_day)
        ref = fx_rate("EUR", when) / fx_rate(cur, when)  # EUR per 1 unit of invoice currency
        settled = money(inv.total * ref * (1 + deviation))
        stl = Settlement(
            b.next_stl(),
            inv.invoice_id,
            when,
            settled,
            "EUR",
            "bank_transfer",
            instructed_currency=cur,
            instructed_amount=inv.total,
        )
        b.settlements.append(stl)
        return inv, stl, ref

    inv, stl, ref = cross_paid(
        did="D-1060",
        name="Halo Analytics Inc",
        cur="USD",
        cycle="monthly",
        mrr="2400.00",
        cd="2026-11-03",
        terms=15,
        pay_day="2026-11-17",
        deviation=Decimal("-0.030"),
    )
    amt = abs(inv.total - stl.settled_amount / ref)
    b.expect(
        "R6_FX_RATE_DISCREPANCY",
        "settlement",
        stl.settlement_id,
        severity=band(to_eur(money(amt), "USD")),
        amount=amt,
        currency="USD",
        note="USD invoice paid in EUR at 3.0% below the reference rate",
    )
    inv, stl, ref = cross_paid(
        did="D-1061",
        name="Iris Hospitality Ltd",
        cur="GBP",
        cycle="annual",
        mrr="1500.00",
        cd="2026-10-07",
        terms=30,
        pay_day="2026-11-05",
        deviation=Decimal("-0.025"),
    )
    amt = abs(inv.total - stl.settled_amount / ref)
    b.expect(
        "R6_FX_RATE_DISCREPANCY",
        "settlement",
        stl.settlement_id,
        severity=band(to_eur(money(amt), "GBP")),
        amount=amt,
        currency="GBP",
        note="GBP annual invoice paid in EUR at 2.5% below the reference rate",
    )
    cross_paid(
        did="D-1062",
        name="Jasper Coffee Inc",
        cur="USD",
        cycle="monthly",
        mrr="1500.00",
        cd="2026-11-02",
        terms=15,
        pay_day="2026-11-16",
        deviation=Decimal("-0.004"),
    )  # decoy: inside tolerance, and fully covered for R5


def _r8_duplicate_invoices(b: Book) -> None:
    """R8 Duplicate invoices."""
    for did, name, mrr, cd in [
        ("D-1063", "Kite Robotics GmbH", "960.00", "2026-11-09"),
        ("D-1064", "Lotus Yoga SAS", "320.00", "2026-11-14"),
    ]:
        deal = Deal(did, name, d(cd), "growth", "monthly", "EUR", Decimal(mrr), owner="M. Laurent")
        b.deals.append(deal)
        first = Invoice(
            b.next_inv(), deal, deal.close_date, deal.close_date + timedelta(days=1), deal.expected_amount, "open", 0
        )
        dup = Invoice(
            b.next_inv(), deal, deal.close_date, deal.close_date + timedelta(days=3), deal.expected_amount, "open", 0
        )
        b.invoices += [first, dup]
        b.expect(
            "R8_DUPLICATE_INVOICE",
            "invoice",
            dup.invoice_id,
            severity=band(to_eur(dup.total, "EUR")),
            amount=dup.total,
            currency="EUR",
            note="second invoice for the same period and amount, issued 2 days later",
        )


# Scenario order matters: invoice and settlement ids are assigned in creation order.
def _invoice(b: Book, deal: Deal, period: date, status: str, *, issue: date | None = None, **kw: object) -> Invoice:
    inv = Invoice(
        b.next_inv(), deal, period, issue or period, deal.expected_amount, status, 1 if status == "paid" else 0, **kw
    )  # type: ignore[arg-type]
    b.invoices.append(inv)
    return inv


def _v2_billing_gaps(b: Book) -> None:
    """R9 Billing gap: billing that stopped, a skipped month, an annual contract not renewed."""
    deal = Deal("D-1070", "Copper Sails Ltd", d("2026-08-05"), "growth", "monthly", "EUR", Decimal("850.00"))
    b.deals.append(deal)
    b.settle(_invoice(b, deal, deal.close_date, "paid", issue=d("2026-08-06")))
    b.expect(
        "R9_BILLING_GAP",
        "deal",
        "D-1070",
        severity="High",
        amount=Decimal("2550.00"),
        currency="EUR",
        note="billed for August only; September to November periods never invoiced",
    )

    deal = Deal(
        "D-1071",
        "Delta Ferries Inc",
        d("2026-08-12"),
        "growth",
        "monthly",
        "USD",
        Decimal("600.00"),
        payment_terms_days=15,
    )
    b.deals.append(deal)
    for period in ("2026-08-12", "2026-10-12", "2026-11-12"):
        b.settle(_invoice(b, deal, d(period), "paid"))
    b.expect(
        "R9_BILLING_GAP",
        "deal",
        "D-1071",
        severity="High",
        amount=Decimal("600.00"),
        currency="USD",
        note="September period skipped between two billed months",
    )

    deal = Deal("D-1072", "Elder Archives Ltd", d("2025-11-20"), "enterprise", "annual", "GBP", Decimal("500.00"))
    b.deals.append(deal)
    b.settle(_invoice(b, deal, deal.close_date, "paid"), when=d("2025-12-10"))
    b.expect(
        "R9_BILLING_GAP",
        "deal",
        "D-1072",
        severity="High",
        amount=Decimal("6000.00"),
        currency="GBP",
        note="annual contract renewal (2026-11-20) never invoiced",
    )

    # decoy: one invoice dated on another day of the same month still bills that period
    deal = Deal("D-1082", "Fennel Bakeries SAS", d("2026-08-31"), "starter", "monthly", "EUR", Decimal("650.00"))
    b.deals.append(deal)
    for period in ("2026-08-31", "2026-09-29", "2026-10-31"):
        b.settle(_invoice(b, deal, d(period), "paid"))
    b.decoys_extra["D-1082"] = "September period invoiced on the 29th instead of the 30th: still billed"


def _v2_collections(b: Book) -> None:
    """R4 from the due date and the cash: open but overdue, and a partial payment."""
    deal = Deal(
        "D-1073",
        "Garnet Studios SAS",
        d("2026-10-20"),
        "growth",
        "monthly",
        "EUR",
        Decimal("700.00"),
        payment_terms_days=14,
    )
    b.deals.append(deal)
    inv = _invoice(b, deal, deal.close_date, "open", issue=d("2026-10-21"))
    _invoice(b, deal, d("2026-11-20"), "open")  # not due yet
    b.expect(
        "R4_FAILED_PAYMENT_DUNNING",
        "invoice",
        inv.invoice_id,
        severity="High",
        amount=inv.total,
        currency="EUR",
        note="status still open, 26 days after its due date, no cash",
    )

    deal = Deal(
        "D-1074",
        "Hazel Opticians Ltd",
        d("2026-11-02"),
        "growth",
        "monthly",
        "GBP",
        Decimal("1000.00"),
        payment_terms_days=22,
    )
    b.deals.append(deal)
    inv = _invoice(b, deal, deal.close_date, "failed", issue=d("2026-11-03"), last_failure_reason="card_declined")
    inv.attempt_count = 1
    b.settle(inv, amount=Decimal("700.00"), when=d("2026-11-24"))
    b.expect(
        "R4_FAILED_PAYMENT_DUNNING",
        "invoice",
        inv.invoice_id,
        severity="Medium",
        amount=inv.total - Decimal("700.00"),
        currency="GBP",
        note="card retry failed after a 700 GBP partial transfer: 500 still due, 5 days late",
    )

    # decoy: status left at failed although the customer paid in full by transfer
    deal = Deal(
        "D-1075",
        "Iris Florists SAS",
        d("2026-11-09"),
        "starter",
        "monthly",
        "EUR",
        Decimal("400.00"),
        payment_terms_days=10,
    )
    b.deals.append(deal)
    inv = _invoice(b, deal, deal.close_date, "failed", issue=d("2026-11-10"), last_failure_reason="expired_card")
    inv.attempt_count = 2
    b.settle(inv, when=d("2026-11-21"), method="bank_transfer")
    b.decoys_extra["D-1075"] = "status failed but paid in full by transfer: nothing outstanding"


def _v2_obligations_and_cash(b: Book) -> None:
    """R2 without obligation, R5 paid in another currency, R7 cash on a void invoice."""
    deal = Deal(
        "D-1076",
        "Jasper Outdoor Inc",
        d("2026-10-15"),
        "growth",
        "monthly",
        "USD",
        Decimal("750.00"),
        payment_terms_days=15,
        stage="closed_lost",
    )
    b.deals.append(deal)
    inv = _invoice(b, deal, deal.close_date, "paid", issue=d("2026-10-16"))
    b.settle(inv)
    b.expect(
        "R2_CONTRACT_INVOICE_MISMATCH",
        "invoice",
        inv.invoice_id,
        severity=band(to_eur(inv.total, "USD")),
        amount=inv.total,
        currency="USD",
        note="invoice issued and paid on a lost deal",
    )

    deal = Deal(
        "D-1077",
        "Kelp Aquaculture AS",
        d("2026-11-03"),
        "growth",
        "monthly",
        "EUR",
        Decimal("1500.00"),
        payment_terms_days=10,
    )
    b.deals.append(deal)
    inv = _invoice(b, deal, deal.close_date, "paid", issue=d("2026-11-04"))
    when = d("2026-11-13")
    b.settlements.append(
        Settlement(b.next_stl(), inv.invoice_id, when, money(inv.total * fx_rate("USD", when)), "USD", "ach_debit")
    )
    b.expect(
        "R5_INVOICE_CASH_GAP",
        "invoice",
        inv.invoice_id,
        severity="Low",
        amount=inv.total,
        currency="EUR",
        note="paid in USD at the reference rate, without the instructed currency recorded",
    )

    deal = Deal("D-1078", "Lark Bookshops Ltd", d("2026-11-06"), "starter", "monthly", "GBP", Decimal("300.00"))
    b.deals.append(deal)
    wrong = _invoice(b, deal, deal.close_date, "void", issue=d("2026-11-07"))
    right = _invoice(b, deal, deal.close_date, "paid", issue=d("2026-11-08"))
    b.settle(right)
    b.settle(wrong, when=d("2026-11-15"))
    stl = b.settlements[-1].settlement_id
    b.expect(
        "R7_UNAPPLIED_CASH",
        "settlement",
        stl,
        severity=band(to_eur(wrong.total, "GBP")),
        amount=wrong.total,
        currency="GBP",
        note="customer paid the voided invoice; cash sits on a void document",
    )


def _v2_point_in_time(b: Book) -> None:
    """Rows dated after as_of do not exist yet on as_of."""
    deal = Deal("D-1079", "Maple Analytics SAS", d("2026-11-10"), "growth", "monthly", "EUR", Decimal("900.00"))
    b.deals.append(deal)
    _invoice(b, deal, deal.close_date, "open", issue=d("2026-12-02"))
    b.expect(
        "R1_UNBILLED_WON",
        "deal",
        "D-1079",
        severity="High",
        amount=Decimal("900.00"),
        currency="EUR",
        note="first invoice issued on 2 December, after the reference date",
    )

    deal = Deal(
        "D-1080",
        "Nectar Juices SAS",
        d("2026-11-05"),
        "starter",
        "monthly",
        "EUR",
        Decimal("500.00"),
        payment_terms_days=20,
    )
    b.deals.append(deal)
    inv = _invoice(b, deal, deal.close_date, "paid", issue=d("2026-11-06"))
    b.settle(inv, when=d("2026-12-01"))
    b.expect(
        "R5_INVOICE_CASH_GAP",
        "invoice",
        inv.invoice_id,
        severity="High",
        amount=inv.total,
        currency="EUR",
        note="marked paid, but the cash arrives on 1 December, after the reference date",
    )

    b.deals.append(
        Deal("D-1081", "Onyx Freight Inc", d("2026-12-03"), "enterprise", "monthly", "USD", Decimal("2000.00"))
    )
    b.decoys_extra["D-1081"] = "won on 3 December, after the reference date: no billing obligation yet"


SCENARIOS = (
    _clean_deals,
    _r1_unbilled_won,
    _r2_contract_mismatch,
    _r3_unauthorized_discount,
    _r4_failed_payments,
    _r5_cash_gaps,
    _r2_currency_edge,
    _r7_unapplied_cash,
    _r6_fx_discrepancy,
    _r8_duplicate_invoices,
    _v2_billing_gaps,
    _v2_collections,
    _v2_obligations_and_cash,
    _v2_point_in_time,
)


def build() -> Book:
    b = Book()
    for scenario in SCENARIOS:
        scenario(b)
    return b


def write(book: Book, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)

    def dump(name: str, header: list[str], rows: list[list]) -> None:
        with (out / name).open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(header)
            w.writerows(rows)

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
                x.deal_id,
                x.account_name,
                x.stage,
                x.close_date,
                x.plan_tier,
                x.billing_cycle,
                x.currency,
                money(x.contracted_mrr),
                money(x.discount_pct),
                x.payment_terms_days,
                x.approval_status,
                x.owner,
            ]
            for x in sorted(book.deals, key=lambda x: x.deal_id)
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
                i.invoice_id,
                i.deal.deal_id,
                i.account_name,
                i.period_start,
                i.issue_date,
                i.due_date,
                i.currency,
                money(i.billed_amount),
                i.tax_amount,
                i.status,
                i.attempt_count,
                i.last_failure_reason,
            ]
            for i in book.invoices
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
                s.settlement_id,
                s.invoice_id,
                s.settlement_date,
                money(s.settled_amount),
                s.currency,
                s.payment_method,
                s.status,
                s.instructed_currency,
                "" if s.instructed_amount is None else money(s.instructed_amount),
            ]
            for s in book.settlements
        ],
    )
    rates, day = [], FX_START
    while day <= AS_OF:
        for ccy, source in (("USD", "SYNTHETIC_REF"), ("GBP", "SYNTHETIC_REF")):
            rates.append([day, "EUR", ccy, f"{fx_rate(ccy, day):.6f}", source])
        day += timedelta(days=1)
    dump("fx_rates.csv", ["rate_date", "base_currency", "quote_currency", "fx_rate", "source"], rates)
    dump(
        "revops_policy.csv",
        ["policy_key", "value", "unit", "owner", "description"],
        [
            [
                "max_discount_pct_without_approval",
                "15",
                "percent",
                "VP Sales",
                "Highest discount a deal may carry without an approved exception",
            ],
            [
                "max_days_close_to_invoice",
                "3",
                "days",
                "Billing Lead",
                "Maximum days between close_date and the first invoice",
            ],
            [
                "dunning_critical_attempts",
                "2",
                "attempts",
                "Billing Lead",
                "Failed collection attempts from which a dunning ticket becomes critical",
            ],
            [
                "dunning_critical_days_past_due",
                "7",
                "days",
                "Billing Lead",
                "Days past due from which a dunning ticket becomes critical",
            ],
            [
                "amount_tolerance",
                "0.01",
                "currency_amount",
                "Finance Controller",
                "Absolute difference tolerated when comparing two amounts in the same currency",
            ],
            [
                "fx_tolerance_pct",
                "1.00",
                "percent",
                "Treasury",
                "Deviation tolerated between an implicit conversion rate and the reference rate",
            ],
        ],
    )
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
        [list(r.values()) for r in sorted(book.expected, key=lambda r: (r["rule_id"], r["entity_id"]))],
    )

    manifest = {
        "dataset": "sample_data",
        "description": "Synthetic B2B SaaS company. All names and figures are fictitious.",
        "as_of_date": AS_OF.isoformat(),
        "generator": "tools/generate_sample_data.py (deterministic, no randomness)",
        "counts": {
            "deals": len(book.deals),
            "invoices": len(book.invoices),
            "settlements": len(book.settlements),
            "fx_rates": (AS_OF - FX_START).days * 2 + 2,
            "expected_findings": len(book.expected),
        },
        "expected_findings_by_rule": {
            r: sum(1 for e in book.expected if e["rule_id"] == r) for r in sorted({e["rule_id"] for e in book.expected})
        },
        "decoys": {
            "D-1034": "closed 2 days ago, no invoice yet: within the 3-day limit",
            "D-1035": "closed_lost: no billing obligation",
            "D-1036": "still in negotiation",
            "D-1037": "closed exactly 3 days ago: boundary, not late",
            "D-1041": "annual price with cents (333.33 x 12 = 3,999.96) billed exactly",
            "D-1042": "wrong invoice voided, then reissued at the right amount (not a duplicate for R8)",
            "D-1046": "22% discount with an approved exception",
            "D-1047": "15% discount, exactly at the cap",
            "D-1048": "30% discount pending, but the deal was lost",
            "D-1053": "invoice open, not yet due",
            "D-1057": "paid with two bank transfers that add up exactly",
            "D-1062": "USD invoice paid in EUR at 0.4% from reference: inside FX tolerance, fully covered for R5",
            **book.decoys_extra,
        },
        "reporting_currency": "EUR",
        "fx_closing_rates_as_of": {c: f"{fx_rate(c, AS_OF):.6f}" for c in ("USD", "GBP")},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "sample_data"
    write(build(), target)
    print(f"written to {target}")
