"""Each rule in isolation, on minimal datasets, with its boundaries."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from engine.rules.common import jsonable

from .conftest import findings, make_dataset

R1, R2, R3, R4, R5 = (
    "R1_UNBILLED_WON",
    "R2_CONTRACT_INVOICE_MISMATCH",
    "R3_UNAUTHORIZED_DISCOUNT",
    "R4_FAILED_PAYMENT_DUNNING",
    "R5_INVOICE_CASH_GAP",
)


# ---------------------------------------------------------------------------------------------- R1
@pytest.mark.parametrize(("close", "expected"), [("2026-11-27", 0), ("2026-11-26", 1)])
def test_r1_boundary_on_max_days(tmp_path, close, expected):
    folder = make_dataset(tmp_path, deals=[{"close_date": close}])
    assert len(findings(folder, R1)) == expected


def test_r1_amount_covers_every_due_period_and_severity_high(tmp_path):
    folder = make_dataset(
        tmp_path,
        deals=[
            {"deal_id": "D-0001", "close_date": "2026-10-01", "billing_cycle": "annual", "contracted_mrr": "2950.00"},
            {"deal_id": "D-0002", "close_date": "2026-10-01", "contracted_mrr": "1680.50"},
        ],
    )
    got = {f["entity_id"]: f for f in findings(folder, R1)}
    assert got["D-0001"]["amount_at_risk"] == "35400.00"
    # Monthly, closed 2026-10-01: the October and November periods are both due on 2026-11-30.
    assert got["D-0002"]["amount_at_risk"] == "3361.00"
    assert got["D-0002"]["evidence"]["compared"]["due_periods"] == 2
    assert got["D-0001"]["evidence"]["compared"]["due_periods"] == 1  # annual: one period
    assert {f["severity"] for f in got.values()} == {"High"}
    assert got["D-0001"]["evidence"]["compared"]["days_since_close"] == 60


def test_r1_void_invoice_does_not_count_as_billed(tmp_path):
    folder = make_dataset(tmp_path, deals=[{"close_date": "2026-10-01"}], invoices=[{"status": "void"}])
    assert len(findings(folder, R1)) == 1


def test_r1_ignores_deals_not_won(tmp_path):
    folder = make_dataset(
        tmp_path,
        deals=[
            {"deal_id": "D-0001", "stage": "closed_lost", "close_date": "2026-01-01"},
            {"deal_id": "D-0002", "stage": "negotiation", "close_date": "2026-01-01"},
        ],
    )
    assert findings(folder, R1) == []


def test_r1_threshold_comes_from_policy(tmp_path):
    folder = make_dataset(tmp_path, deals=[{"close_date": "2026-11-20"}], policy={"max_days_close_to_invoice": "15"})
    assert findings(folder, R1) == []


# ---------------------------------------------------------------------------------------------- R2
@pytest.mark.parametrize(
    ("billed", "severity"),
    [
        ("1000.01", None),
        ("999.99", None),
        ("1000.02", "Low"),
        ("900.01", "Low"),
        ("900.00", "Medium"),
        ("1999.99", "Medium"),
        ("2000.00", "High"),
        ("0.00", "High"),
    ],
)
def test_r2_tolerance_and_severity_bands(tmp_path, billed, severity):
    folder = make_dataset(tmp_path, deals=[{}], invoices=[{"billed_amount": billed}])
    got = findings(folder, R2)
    assert [f["severity"] for f in got] == ([severity] if severity else [])


def test_r2_amount_is_absolute_difference_and_direction(tmp_path):
    folder = make_dataset(
        tmp_path,
        deals=[{"contracted_mrr": "450.00", "currency": "GBP"}],
        invoices=[{"billed_amount": "495.00", "currency": "GBP", "tax_amount": "99.00"}],
        settlements=[{"settled_amount": "594.00", "currency": "GBP"}],
    )
    (f,) = findings(folder, R2)
    assert f["amount_at_risk"] == "45.00"
    assert f["evidence"]["compared"]["issue"] == "overbilled"


def test_r2_annual_contract_expects_twelve_months(tmp_path):
    folder = make_dataset(
        tmp_path,
        deals=[{"billing_cycle": "annual", "contracted_mrr": "333.33"}],
        invoices=[{"billed_amount": "3999.96"}],
    )
    assert findings(folder, R2) == []


def test_r2_currency_mismatch_is_high_for_full_expected_amount(tmp_path):
    folder = make_dataset(
        tmp_path,
        deals=[{"currency": "USD", "contracted_mrr": "3200.00"}],
        invoices=[{"currency": "EUR", "billed_amount": "3200.00"}],
        settlements=[],
    )
    (f,) = findings(folder, R2)
    assert (f["severity"], f["amount_at_risk"], f["currency"]) == ("High", "3200.00", "USD")


def test_r2_void_invoices_are_ignored(tmp_path):
    folder = make_dataset(
        tmp_path,
        deals=[{}],
        invoices=[
            {"invoice_id": "INV-00001", "billed_amount": "700.00", "status": "void"},
            {"invoice_id": "INV-00002", "billed_amount": "1000.00"},
        ],
        settlements=[],
    )
    assert findings(folder, R2) == []


# ---------------------------------------------------------------------------------------------- R3
@pytest.mark.parametrize(
    ("disc", "status", "severity"),
    [
        ("15.00", "not_required", None),
        ("15.01", "not_required", "Medium"),
        ("20.00", "pending", "Medium"),
        ("25.00", "rejected", "High"),
        ("40.00", "approved", None),
    ],
)
def test_r3_cap_and_approval(tmp_path, disc, status, severity):
    folder = make_dataset(tmp_path, deals=[{"discount_pct": disc, "approval_status": status}], invoices=[{}])
    assert [f["severity"] for f in findings(folder, R3)] == ([severity] if severity else [])


def test_r3_amount_is_annual_excess_on_list_price(tmp_path):
    folder = make_dataset(
        tmp_path,
        deals=[{"contracted_mrr": "1600.00", "discount_pct": "18.00"}],
        invoices=[{"billed_amount": "1600.00"}],
    )
    (f,) = findings(folder, R3)
    # list = 1600 / 0.82 = 1951.2195... ; 12 x list x 3 % = 702.439...
    assert f["amount_at_risk"] == "702.44"


def test_r3_ignores_lost_deals(tmp_path):
    folder = make_dataset(
        tmp_path, deals=[{"stage": "closed_lost", "discount_pct": "30.00", "approval_status": "pending"}]
    )
    assert findings(folder, R3) == []


def test_r3_full_discount_does_not_divide_by_zero(tmp_path):
    folder = make_dataset(tmp_path, deals=[{"discount_pct": "100.00", "approval_status": "pending"}], invoices=[{}])
    (f,) = findings(folder, R3)
    assert f["amount_at_risk"] == "0.00"
    assert f["evidence"]["compared"]["derived_list_mrr"].startswith("undefined")


# ---------------------------------------------------------------------------------------------- R4
@pytest.mark.parametrize(
    ("status", "attempts", "due", "severity"),
    [
        ("failed", "2", "2026-11-29", "High"),  # attempts reach the critical count
        ("failed", "1", "2026-11-24", "Medium"),  # 6 days past due
        ("past_due", "0", "2026-11-23", "High"),  # exactly 7 days past due
        ("past_due", "0", "2026-12-15", "Medium"),  # not yet due (days past due floored at 0)
        ("open", "0", "2026-11-01", "High"),  # open but 29 days past its due date: caught from the due date
        ("open", "0", "2026-11-30", None),  # open and due today: not overdue yet
        ("paid", "1", "2026-11-01", None),
    ],
)
def test_r4_queue_and_severity(tmp_path, status, attempts, due, severity):
    reason = "card_declined" if status == "failed" else ""
    folder = make_dataset(
        tmp_path,
        deals=[{}],
        invoices=[
            {
                "status": status,
                "attempt_count": attempts,
                "issue_date": "2026-10-01",
                "due_date": due,
                "last_failure_reason": reason,
            }
        ],
    )
    assert [f["severity"] for f in findings(folder, R4)] == ([severity] if severity else [])


def test_r4_amount_includes_tax_and_action_follows_reason(tmp_path):
    folder = make_dataset(
        tmp_path,
        deals=[{}],
        invoices=[{"status": "failed", "attempt_count": "1", "last_failure_reason": "expired_card"}],
    )
    (f,) = findings(folder, R4)
    assert f["amount_at_risk"] == "1200.00"
    assert "update-payment-method" in f["recommended_action"]
    assert f["ticket"] == {"queue": "billing_support", "failure_reason": "expired_card", "mrr_impact": "1000.00"}


# ---------------------------------------------------------------------------------------------- R5
def paid(**kw):
    return {"status": "paid", "attempt_count": "1", **kw}


def test_r5_exact_match_passes(tmp_path):
    folder = make_dataset(tmp_path, deals=[{}], invoices=[paid()], settlements=[{}])
    assert findings(folder, R5) == []


def test_r5_split_settlements_adding_up_pass(tmp_path):
    folder = make_dataset(
        tmp_path,
        deals=[{}],
        invoices=[paid()],
        settlements=[
            {"settlement_id": "STL-00001", "settled_amount": "700.00"},
            {"settlement_id": "STL-00002", "settled_amount": "500.00"},
        ],
    )
    assert findings(folder, R5) == []


@pytest.mark.parametrize(
    ("settlements", "severity", "amount", "situation"),
    [
        ([], "High", "1200.00", "no_cash"),
        ([{"settled_amount": "1080.00"}], "Medium", "120.00", "partial"),
        ([{"status": "pending"}], "Low", "1200.00", "pending_only"),
        ([{"status": "reversed"}], "High", "1200.00", "no_cash"),
        ([{"settled_amount": "1300.00"}], "Medium", "100.00", "overpaid"),
        ([{"settled_amount": "1199.99"}], None, None, None),  # inside the 0.01 tolerance
    ],
)
def test_r5_gap_situations(tmp_path, settlements, severity, amount, situation):
    folder = make_dataset(tmp_path, deals=[{}], invoices=[paid()], settlements=settlements)
    got = findings(folder, R5)
    if severity is None:
        assert got == []
    else:
        (f,) = got
        assert (f["severity"], f["amount_at_risk"], f["evidence"]["compared"]["situation"]) == (
            severity,
            amount,
            situation,
        )


def test_r5_converts_other_currency_cash_instead_of_reporting_no_cash(tmp_path):
    # 1,200 USD at 1.25 USD per EUR covers 960 EUR of a 1,200 EUR invoice: 240 EUR still missing.
    folder = make_dataset(
        tmp_path, deals=[{}], invoices=[paid()], settlements=[{"currency": "USD", "settled_amount": "1200.00"}]
    )
    (f,) = findings(folder, R5)
    assert (f["severity"], f["amount_at_risk"], f["exposure"]) == ("Medium", "240.00", "revenue_leakage")
    compared = f["evidence"]["compared"]
    assert (compared["situation"], compared["other_currency_cash_converted"]) == ("partial", "960.00")
    assert compared["other_currency_movements"] == 1


def test_r5_ignores_invoices_not_marked_paid(tmp_path):
    folder = make_dataset(tmp_path, deals=[{}], invoices=[{"status": "open"}], settlements=[])
    assert findings(folder, R5) == []


# ---------------------------------------------------------------------------------------- ordering
def test_findings_sorted_by_severity_amount_rule_entity(tmp_path):
    folder = make_dataset(
        tmp_path,
        deals=[
            {"deal_id": "D-0001", "close_date": "2026-10-01", "contracted_mrr": "500.00"},  # R1 High 2 x 500
            {"deal_id": "D-0002", "close_date": "2026-10-01", "contracted_mrr": "900.00"},  # R1 High 2 x 900
            {"deal_id": "D-0003", "discount_pct": "20.00", "approval_status": "pending"},  # R3 Medium
            {"deal_id": "D-0004"},
        ],
        invoices=[
            {"invoice_id": "INV-00003", "deal_id": "D-0003"},
            {"invoice_id": "INV-00004", "deal_id": "D-0004", "billed_amount": "1050.00"},  # R2 Low 50
            {
                "invoice_id": "INV-00005",
                "deal_id": "D-0004",
                "billed_amount": "1050.00",
                "billing_period_start": "2026-10-01",
            },  # R2 Low 50
        ],
        settlements=[],
    )
    order = [(f["severity"], f["amount_at_risk"], f["rule_id"], f["entity_id"]) for f in findings(folder)]
    assert order == [
        ("High", "1800.00", R1, "D-0002"),
        ("High", "1000.00", R1, "D-0001"),
        ("Medium", "750.00", R3, "D-0003"),  # list 1250 x 12 x 5 %
        ("Low", "50.00", R2, "INV-00004"),
        ("Low", "50.00", R2, "INV-00005"),
    ]


def test_finding_carries_every_required_field(tmp_path):
    folder = make_dataset(tmp_path, deals=[{"close_date": "2026-10-01"}])
    (f,) = findings(folder)
    for key in (
        "rule_id",
        "entity_type",
        "entity_id",
        "deal_id",
        "account_name",
        "owner",
        "severity",
        "amount_at_risk",
        "currency",
        "evidence",
        "recommended_action",
    ):
        assert key in f
    assert f["evidence"]["sources"] == [{"file": "crm_deals.csv", "key": "D-0001", "line": 2}]
    assert date.fromisoformat(f["evidence"]["compared"]["close_date"]) == date(2026, 10, 1)


# -------------------------------------------------------------------------- R5 with instructed amounts
def test_r5_cross_currency_payment_covers_invoice_through_instructed_amount(tmp_path):
    folder = make_dataset(
        tmp_path,
        deals=[{"currency": "USD"}],
        invoices=[paid(currency="USD", tax_amount="0.00")],
        settlements=[
            {
                "currency": "EUR",
                "settled_amount": "780.00",
                "instructed_currency": "USD",
                "instructed_amount": "1000.00",
            }
        ],
    )
    assert findings(folder, R5) == []  # the conversion loss (if any) is R6's, never counted twice


# ---------------------------------------------------------------------------------------------- R6
R6, R7, R8 = "R6_FX_RATE_DISCREPANCY", "R7_UNAPPLIED_CASH", "R8_DUPLICATE_INVOICE"


@pytest.mark.parametrize(
    ("credited", "expected"),
    [
        ("800.00", None),  # reference: 1000 USD = 800 EUR (1.25 USD per EUR)
        ("792.00", None),  # -1.00 %: exactly at tolerance
        ("791.92", "Low"),  # -1.01 %: 10.10 USD at risk = 8.08 EUR -> Low
        ("700.00", "Medium"),  # -12.5 %: 125 USD = 100 EUR -> Medium
        ("880.00", "Low"),  # +10 % above reference: flagged in either direction; 100 USD = 80 EUR
    ],
)
def test_r6_deviation_against_reference(tmp_path, credited, expected):
    folder = make_dataset(
        tmp_path,
        deals=[{"currency": "USD"}],
        invoices=[paid(currency="USD", tax_amount="0.00")],
        settlements=[
            {
                "currency": "EUR",
                "settled_amount": credited,
                "instructed_currency": "USD",
                "instructed_amount": "1000.00",
            }
        ],
    )
    got = findings(folder, R6)
    assert [f["severity"] for f in got] == ([expected] if expected else [])
    # Credited below the reference: the company lost money. Above: the customer may have overpaid.
    direction = "revenue_leakage" if Decimal(credited) < Decimal("800.00") else "customer_liability"
    assert [f["exposure"] for f in got] == ([direction] if expected else [])


def test_r6_amount_evidence_and_cross_rate_between_two_non_eur_currencies(tmp_path):
    # USD invoice credited in GBP. Reference GBP per USD = 0.80 / 1.25 = 0.64; 1000 USD -> 640 GBP.
    folder = make_dataset(
        tmp_path,
        deals=[{"currency": "USD"}],
        invoices=[paid(currency="USD", tax_amount="0.00")],
        settlements=[
            {
                "currency": "GBP",
                "settled_amount": "608.00",
                "instructed_currency": "USD",
                "instructed_amount": "1000.00",
            }
        ],
    )
    (f,) = findings(folder, R6)
    assert (f["amount_at_risk"], f["currency"], f["owner"]) == ("50.00", "USD", "Treasury")
    c = f["evidence"]["compared"]
    assert (c["reference_rate"], c["implicit_rate"], c["deviation_pct"], c["direction"]) == (
        "0.640000",
        "0.608000",
        "-5.0000",
        "below_reference",
    )
    assert {s["file"] for s in f["evidence"]["sources"]} == {
        "bank_settlements.csv",
        "billing_invoices.csv",
        "fx_rates.csv",
    }
    assert f["amount_at_risk_reporting_eur"] == "40.00"  # 50 USD / 1.25


def test_r6_ignores_pending_and_same_currency(tmp_path):
    folder = make_dataset(
        tmp_path,
        deals=[{}],
        invoices=[paid()],
        settlements=[
            {
                "settlement_id": "STL-00001",
                "currency": "USD",
                "settled_amount": "1.00",
                "instructed_currency": "EUR",
                "instructed_amount": "1200.00",
                "status": "pending",
            },
            {"settlement_id": "STL-00002"},
        ],
    )
    assert findings(folder, R6) == []


# ---------------------------------------------------------------------------------------------- R7
@pytest.mark.parametrize(
    ("amount", "ccy", "status", "expected"),
    [
        ("1250.00", "USD", "settled", "High"),  # 1250 / 1.25 = 1000.00 EUR: High band starts here
        ("124.99", "USD", "settled", "Low"),  # 99.99 EUR
        ("80.00", "GBP", "settled", "Medium"),  # 100 EUR
        ("5000.00", "EUR", "pending", None),
        ("5000.00", "EUR", "reversed", None),
    ],
)
def test_r7_unapplied_cash(tmp_path, amount, ccy, status, expected):
    folder = make_dataset(
        tmp_path, settlements=[{"invoice_id": "", "settled_amount": amount, "currency": ccy, "status": status}]
    )
    got = findings(folder, R7)
    assert [f["severity"] for f in got] == ([expected] if expected else [])
    if got:
        assert got[0]["deal_id"] is None
        assert got[0]["owner"] == "AR / Billing Ops"


# ---------------------------------------------------------------------------------------------- R8
def test_r8_flags_every_copy_after_the_first(tmp_path):
    folder = make_dataset(
        tmp_path,
        deals=[{}],
        invoices=[
            {"invoice_id": "INV-00003", "issue_date": "2026-11-02"},
            {"invoice_id": "INV-00001", "issue_date": "2026-11-04"},
            {"invoice_id": "INV-00002", "issue_date": "2026-11-02"},
        ],
        settlements=[],
    )
    got = findings(folder, R8)
    assert [f["entity_id"] for f in got] == ["INV-00001", "INV-00003"]  # INV-00002 is the original
    assert {f["severity"] for f in got} == {"High"}
    assert got[0]["amount_at_risk"] == "1200.00"
    assert findings(folder, R2) == []


@pytest.mark.parametrize(
    "second",
    [
        {"status": "void"},  # voided copy
        {"billing_period_start": "2026-12-01"},  # next period
        {"billed_amount": "500.00"},  # different amount (an R2 matter, not a duplicate)
    ],
)
def test_r8_decoys(tmp_path, second):
    folder = make_dataset(
        tmp_path,
        deals=[{}],
        invoices=[{"invoice_id": "INV-00001"}, {"invoice_id": "INV-00002", **second}],
        settlements=[],
    )
    assert findings(folder, R8) == []


def test_evidence_serialization_never_emits_floats_or_objects() -> None:
    out = jsonable({"a": [Decimal("1.10"), (date(2026, 1, 2), None)], "b": True, "c": 3, "d": "x"})
    assert out == {"a": ["1.10", ["2026-01-02", None]], "b": True, "c": 3, "d": "x"}
