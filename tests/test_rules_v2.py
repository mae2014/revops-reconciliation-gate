"""Rules v2 (step 7, part B): point in time, R9 billing gap, R1 over every due period, R4 from the due
date and cash, R5 other-currency cash, R2 without obligation, R7 on void invoices, exposures.

Each case is the smallest dataset that shows one behaviour of contracts/README.md.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from engine.kpis import EXPOSURE_KPIS
from engine.report import build
from engine.rules.common import EXPOSURES, add_months, due_periods

from .conftest import AS_OF, findings, fx_rows, make_dataset

R1, R2, R4, R5, R7, R9 = (
    "R1_UNBILLED_WON",
    "R2_CONTRACT_INVOICE_MISMATCH",
    "R4_FAILED_PAYMENT_DUNNING",
    "R5_INVOICE_CASH_GAP",
    "R7_UNAPPLIED_CASH",
    "R9_BILLING_GAP",
)


def paid(**kw: str) -> dict[str, str]:
    return {"status": "paid", "attempt_count": "1", **kw}


# ---- billing periods ----------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("start", "months", "expected"),
    [
        (date(2026, 1, 31), 1, date(2026, 2, 28)),  # day missing in February: last day
        (date(2028, 1, 31), 1, date(2028, 2, 29)),  # leap year
        (date(2026, 1, 31), 2, date(2026, 3, 31)),  # back to the 31st: anchored on the close date
        (date(2026, 11, 15), 2, date(2027, 1, 15)),  # across a year
        (date(2025, 6, 1), 12, date(2026, 6, 1)),
    ],
)
def test_add_months(start: date, months: int, expected: date) -> None:
    assert add_months(start, months) == expected


def test_a_period_is_due_only_after_the_grace_days() -> None:
    deal = {"close_date": date(2026, 9, 27), "billing_cycle": "monthly"}
    # 2026-11-27 is 3 days before as_of: not due with 3 grace days, due with 2.
    assert due_periods(deal, AS_OF, 3) == [date(2026, 9, 27), date(2026, 10, 27)]
    assert due_periods(deal, AS_OF, 2)[-1] == date(2026, 11, 27)


# ---- R9 billing gap -----------------------------------------------------------------------------
def test_r9_billing_that_stopped_after_the_first_invoice(tmp_path) -> None:
    folder = make_dataset(
        tmp_path,
        deals=[{"close_date": "2026-06-01"}],
        invoices=[paid(billing_period_start="2026-06-01", issue_date="2026-06-02", due_date="2026-07-02")],
        settlements=[{"settlement_date": "2026-06-20"}],
    )
    doc = build(folder, AS_OF)
    (f,) = [f for f in doc["findings"] if f["rule_id"] == R9]
    assert (f["severity"], f["amount_at_risk"], f["exposure"]) == ("High", "5000.00", "revenue_leakage")
    assert f["evidence"]["compared"]["unbilled_periods"] == 5  # July to November
    assert f["evidence"]["compared"]["unbilled_period_starts"][0] == "2026-07-01"
    assert not [x for x in doc["findings"] if x["rule_id"] == R1], "never both R1 and R9"
    # The June invoice no longer runs on 2026-11-30: billed ARR does not pretend the deal is billed.
    eur = doc["kpis"]["by_currency"]["EUR"]
    assert (eur["contracted_arr"], eur["billed_arr"], eur["arr_gap"]) == ("12000.00", "0.00", "12000.00")


def test_r9_a_skipped_month_in_the_middle(tmp_path) -> None:
    invoices = [
        paid(invoice_id=f"INV-0000{n}", billing_period_start=start, issue_date=start, due_date=start)
        for n, start in ((1, "2026-08-01"), (2, "2026-10-01"), (3, "2026-11-01"))
    ]
    folder = make_dataset(tmp_path, deals=[{"close_date": "2026-08-01"}], invoices=invoices)
    (f,) = findings(folder, R9)
    assert f["evidence"]["compared"]["unbilled_period_starts"] == ["2026-09-01"]
    assert f["amount_at_risk"] == "1000.00"


def test_r9_annual_contract_not_renewed(tmp_path) -> None:
    folder = make_dataset(
        tmp_path,
        deals=[{"close_date": "2025-06-10", "billing_cycle": "annual"}],
        invoices=[
            paid(
                billing_period_start="2025-06-10",
                issue_date="2025-06-10",
                due_date="2025-07-10",
                billed_amount="12000.00",
            )
        ],
    )
    (f,) = findings(folder, R9)
    assert f["evidence"]["compared"]["unbilled_period_starts"] == ["2026-06-10"]
    assert f["amount_at_risk"] == "12000.00"


def test_r9_invoice_on_another_day_of_the_same_month_counts_as_billed(tmp_path) -> None:
    folder = make_dataset(
        tmp_path,
        deals=[{"close_date": "2026-10-31"}],
        invoices=[
            {"invoice_id": "INV-00001", "billing_period_start": "2026-10-31", "issue_date": "2026-10-31"},
            {"invoice_id": "INV-00002", "billing_period_start": "2026-11-28", "issue_date": "2026-11-28"},
        ],
    )
    assert findings(folder, R9) == []  # the November period starts on the 30th; billed on the 28th


def test_r9_a_void_invoice_does_not_bill_its_period(tmp_path) -> None:
    folder = make_dataset(
        tmp_path,
        deals=[{"close_date": "2026-10-01"}],
        invoices=[
            {"invoice_id": "INV-00001", "billing_period_start": "2026-10-01", "issue_date": "2026-10-01"},
            {"invoice_id": "INV-00002", "billing_period_start": "2026-11-01", "status": "void"},
        ],
    )
    (f,) = findings(folder, R9)
    assert f["evidence"]["compared"]["unbilled_period_starts"] == ["2026-11-01"]


# ---- point in time ------------------------------------------------------------------------------
def test_rows_dated_after_as_of_are_left_out_and_counted(tmp_path) -> None:
    folder = make_dataset(
        tmp_path,
        deals=[{"close_date": "2026-10-01"}, {"deal_id": "D-0002", "close_date": "2026-12-05"}],
        invoices=[
            {
                "invoice_id": "INV-00001",
                "billing_period_start": "2026-10-01",
                "issue_date": "2026-12-03",
                "due_date": "2027-01-02",
            },
            {
                "invoice_id": "INV-00002",
                "deal_id": "D-0002",
                "billing_period_start": "2026-11-20",
                "issue_date": "2026-11-21",
                "due_date": "2026-12-21",
            },
        ],
        settlements=[{"settlement_id": "STL-00001", "invoice_id": "", "settlement_date": "2026-12-01"}],
    )
    doc = build(folder, AS_OF)
    assert doc["data_checks"]["point_in_time"] == {
        "invoices_issued_after_as_of": 1,
        "settlements_after_as_of": 1,
        "deals_won_after_as_of": 1,
    }
    got = {(f["rule_id"], f["entity_id"]): f for f in doc["findings"]}
    # INV-00001 does not exist yet on 2026-11-30: D-0001 has never been billed.
    assert got[(R1, "D-0001")]["evidence"]["compared"]["due_periods"] == 2
    # D-0002 is not won yet on 2026-11-30: its invoice has no billing obligation. No cash came in,
    # so nothing is owed back yet: the invoice must be cancelled (to_verify).
    f = got[(R2, "INV-00002")]
    assert (f["evidence"]["compared"]["issue"], f["exposure"]) == ("no_billing_obligation", "to_verify")
    # The December settlement is not unapplied cash on 2026-11-30.
    assert not [k for k in got if k[0] == R7]


def test_cash_settled_after_as_of_does_not_pay_an_invoice(tmp_path) -> None:
    folder = make_dataset(tmp_path, deals=[{}], invoices=[paid()], settlements=[{"settlement_date": "2026-12-15"}])
    (f,) = findings(folder, R5)
    assert f["evidence"]["compared"]["situation"] == "no_cash"


# ---- R4 from the due date and the cash ----------------------------------------------------------
def test_r4_nets_a_partial_payment(tmp_path) -> None:
    folder = make_dataset(
        tmp_path,
        deals=[{}],
        invoices=[
            {"status": "failed", "attempt_count": "1", "last_failure_reason": "card_declined", "due_date": "2026-11-28"}
        ],
        settlements=[{"settled_amount": "1100.00"}],
    )
    (f,) = findings(folder, R4)
    assert f["amount_at_risk"] == "100.00"
    assert f["evidence"]["compared"]["cash_received"] == "1100.00"
    assert f["exposure"] == "collections"


def test_r4_ignores_a_failed_invoice_that_was_paid_in_full(tmp_path) -> None:
    folder = make_dataset(
        tmp_path,
        deals=[{}],
        invoices=[{"status": "failed", "attempt_count": "3", "last_failure_reason": "card_declined"}],
        settlements=[{}],
    )
    assert findings(folder, R4) == []


# ---- R2, R5, R7 additions -----------------------------------------------------------------------
def test_r2_invoice_on_a_lost_deal(tmp_path) -> None:
    folder = make_dataset(tmp_path, deals=[{"stage": "closed_lost"}], invoices=[paid()], settlements=[{}])
    (f,) = findings(folder, R2)
    assert (f["evidence"]["compared"]["issue"], f["amount_at_risk"], f["severity"]) == (
        "no_billing_obligation",
        "1200.00",
        "High",
    )


def test_r5_paid_in_another_currency_at_the_right_rate(tmp_path) -> None:
    # 1,500 USD at 1.25 = 1,200 EUR: the invoice is paid, but not reconciled in its own currency.
    folder = make_dataset(
        tmp_path, deals=[{}], invoices=[paid()], settlements=[{"currency": "USD", "settled_amount": "1500.00"}]
    )
    (f,) = findings(folder, R5)
    assert (f["severity"], f["amount_at_risk"], f["exposure"]) == ("Low", "1200.00", "to_verify")
    assert f["evidence"]["compared"]["situation"] == "paid_in_other_currency"


def test_r5_other_currency_cash_needs_a_rate_on_its_settlement_date(tmp_path) -> None:
    rates = [r for r in fx_rows() if r["rate_date"] != "2026-11-20"]
    folder = make_dataset(
        tmp_path,
        deals=[{}],
        invoices=[paid()],
        settlements=[{"currency": "USD", "settled_amount": "1500.00"}],
        fx=rates,
    )
    doc = build(folder, AS_OF)
    assert doc["status"] == "blocked"
    assert any("FX-R2" in a["expected"] for a in doc["data_checks"]["anomalies"])


@pytest.mark.parametrize(
    ("invoice", "reason"),
    [
        ({"status": "void"}, "void_invoice"),
        ({"issue_date": "2026-12-01", "due_date": "2026-12-31"}, "invoice_not_issued"),
    ],
)
def test_r7_cash_not_applied_to_a_valid_invoice(tmp_path, invoice: dict[str, str], reason: str) -> None:
    folder = make_dataset(tmp_path, deals=[{}], invoices=[invoice], settlements=[{}])
    (f,) = findings(folder, R7)
    assert (f["evidence"]["compared"]["reason"], f["amount_at_risk"]) == (reason, "1200.00")


# ---- exposures ----------------------------------------------------------------------------------
def test_money_owed_back_is_never_added_to_leakage(tmp_path) -> None:
    folder = make_dataset(tmp_path, deals=[{}], invoices=[paid()], settlements=[{"settled_amount": "5000.00"}])
    doc = build(folder, AS_OF)
    (f,) = [f for f in doc["findings"] if f["rule_id"] == R5]
    assert (f["evidence"]["compared"]["situation"], f["exposure"]) == ("overpaid", "customer_liability")
    eur = doc["kpis"]["consolidated_eur"]
    assert eur["revenue_leakage_at_risk"] == "0.00"
    assert eur["customer_liability_at_risk"] == "3800.00"


def test_every_finding_has_a_known_exposure_and_totals_add_up() -> None:
    from .conftest import ROOT  # noqa: PLC0415

    doc = build(ROOT / "sample_data", AS_OF)
    assert {f["exposure"] for f in doc["findings"]} <= set(EXPOSURES)
    by_exposure = doc["summary"]["at_risk_eur_by_exposure"]
    for exposure, kpi in EXPOSURE_KPIS.items():
        assert doc["kpis"]["consolidated_eur"][kpi] == by_exposure[exposure]
    total = sum(Decimal(f["amount_at_risk_reporting_eur"]) for f in doc["findings"])
    assert sum(Decimal(v) for v in by_exposure.values()) == total
