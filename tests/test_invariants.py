"""Properties that must hold whatever the data: metamorphic and conservation tests.

Example-based tests check known cases. These check relations between runs, so they catch
order-dependence, hidden state and threshold logic inverted in ways no single example shows.
"""

from __future__ import annotations

import random
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from engine.report import build

from .conftest import AS_OF, INPUTS, ROOT, edit_csv, read_csv, write_csv

BLIND = ROOT / "blind_test_data"
LEAKAGE = {
    "R1_UNBILLED_WON",
    "R2_CONTRACT_INVOICE_MISMATCH",
    "R3_UNAUTHORIZED_DISCOUNT",
    "R5_INVOICE_CASH_GAP",
    "R6_FX_RATE_DISCREPANCY",
}


def _signature(doc: dict[str, Any]) -> list[tuple[str, ...]]:
    """Everything a finding asserts, in report order, except CSV line numbers (they move with row order)."""
    return [
        (
            f["rule_id"],
            f["entity_id"],
            f["severity"],
            f["owner"],
            f["amount_at_risk"],
            f["currency"],
            f["amount_at_risk_reporting_eur"],
        )
        for f in doc["findings"]
    ]


def _keys(doc: dict[str, Any], rule: str) -> set[str]:
    return {f["entity_id"] for f in doc["findings"] if f["rule_id"] == rule}


def _set_policy(folder: Path, key: str, value: str) -> None:
    def apply(header: list[str], rows: list[dict[str, str]]) -> None:
        for r in rows:
            if r["policy_key"] == key:
                r["value"] = value

    edit_csv(folder / "revops_policy.csv", apply)


# ---------------------------------------------------------------------------------- order invariance
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_row_order_does_not_change_any_result(sample_copy: Path, seed: int) -> None:
    before = build(sample_copy, AS_OF)
    rng = random.Random(seed)
    for name in INPUTS:
        header, rows = read_csv(sample_copy / name)
        rng.shuffle(rows)
        write_csv(sample_copy / name, header, rows)
    after = build(sample_copy, AS_OF)
    assert _signature(after) == _signature(before)
    assert after["kpis"] == before["kpis"]
    assert after["summary"] == before["summary"]


# ------------------------------------------------------------------------------------ independence
def test_adding_a_clean_deal_changes_no_existing_finding(sample_copy: Path) -> None:
    before = build(sample_copy, AS_OF)

    def add(path: str, row: dict[str, str]) -> None:
        edit_csv(sample_copy / path, lambda header, rows: (header, [*rows, row]))

    add(
        "crm_deals.csv",
        {
            "deal_id": "D-9999",
            "account_name": "Clean Control Ltd",
            "stage": "closed_won",
            "close_date": "2026-11-02",
            "plan_tier": "growth",
            "billing_cycle": "monthly",
            "currency": "EUR",
            "contracted_mrr": "777.00",
            "discount_pct": "0.00",
            "payment_terms_days": "14",
            "approval_status": "not_required",
            "owner": "Q. Tester",
        },
    )
    add(
        "billing_invoices.csv",
        {
            "invoice_id": "INV-99999",
            "deal_id": "D-9999",
            "account_name": "Clean Control Ltd",
            "billing_period_start": "2026-11-02",
            "issue_date": "2026-11-03",
            "due_date": "2026-11-17",
            "currency": "EUR",
            "billed_amount": "777.00",
            "tax_amount": "155.40",
            "status": "paid",
            "attempt_count": "1",
            "last_failure_reason": "",
        },
    )
    add(
        "bank_settlements.csv",
        {
            "settlement_id": "STL-99999",
            "invoice_id": "INV-99999",
            "settlement_date": "2026-11-15",
            "settled_amount": "932.40",
            "currency": "EUR",
            "payment_method": "sepa_debit",
            "status": "settled",
            "instructed_currency": "",
            "instructed_amount": "",
        },
    )
    after = build(sample_copy, AS_OF)
    assert after["status"] == "ok"
    assert _signature(after) == _signature(before)


# ---------------------------------------------------------------------------- threshold monotonicity
@pytest.mark.parametrize(
    ("key", "looser", "rules"),
    [
        ("max_days_close_to_invoice", "30", {"R1_UNBILLED_WON"}),
        ("max_discount_pct_without_approval", "22", {"R3_UNAUTHORIZED_DISCOUNT"}),
        ("amount_tolerance", "50.00", {"R2_CONTRACT_INVOICE_MISMATCH", "R5_INVOICE_CASH_GAP"}),
        ("fx_tolerance_pct", "2.75", {"R6_FX_RATE_DISCREPANCY"}),
        ("dunning_critical_attempts", "9", set()),
    ],
)
def test_loosening_a_threshold_never_adds_a_finding(sample_copy: Path, key: str, looser: str, rules: set[str]) -> None:
    strict = build(sample_copy, AS_OF)
    _set_policy(sample_copy, key, looser)
    loose = build(sample_copy, AS_OF)
    for rule in rules:
        assert _keys(loose, rule) <= _keys(strict, rule), f"{rule}: a looser threshold added a finding"
    if rules:  # the sample sits on both sides of each threshold, so loosening must drop something
        dropped = set().union(*(_keys(strict, r) - _keys(loose, r) for r in rules))
        assert dropped, f"{key}: loosening dropped no finding"
    if key == "dunning_critical_attempts":  # severity only: the same tickets, never more severe
        r4 = "R4_FAILED_PAYMENT_DUNNING"
        assert _keys(loose, r4) == _keys(strict, r4)
        sev = {f["entity_id"]: f["severity"] for f in strict["findings"] if f["rule_id"] == r4}
        for f in loose["findings"]:
            if f["rule_id"] == r4 and f["severity"] == "High":
                assert sev[f["entity_id"]] == "High", f["entity_id"]


# ------------------------------------------------------------------------------------- conservation
@pytest.mark.parametrize(("folder", "as_of"), [(ROOT / "sample_data", AS_OF), (BLIND, date(2026, 12, 31))])
def test_amounts_are_positive_and_totals_add_up(folder: Path, as_of: date) -> None:
    doc = build(folder, as_of)
    by_rule: dict[str, Decimal] = defaultdict(Decimal)
    leakage: dict[str, Decimal] = defaultdict(Decimal)
    for f in doc["findings"]:
        assert Decimal(f["amount_at_risk"]) >= 0
        assert Decimal(f["amount_at_risk_reporting_eur"]) >= 0
        by_rule[f["rule_id"]] += Decimal(f["amount_at_risk_reporting_eur"])
        if f["rule_id"] in LEAKAGE:
            leakage[f["currency"]] += Decimal(f["amount_at_risk"])
    for rule, total in doc["summary"]["at_risk_eur_by_rule"].items():
        assert Decimal(total) == by_rule[rule], rule
    for ccy, kpi in doc["kpis"]["by_currency"].items():
        assert Decimal(kpi["revenue_leakage_at_risk"]) == leakage[ccy], ccy
    assert sum(doc["summary"]["by_rule"].values()) == len(doc["findings"])
