"""Blocking schema validation: one test per class of anomaly."""

from __future__ import annotations

import json
from datetime import date

import pytest

from engine.cli import main
from engine.schema import ContractError, _parse_cell, load_contract, load_dataset

from .conftest import AS_OF, ROOT, edit_csv, make_dataset, run, sample_manifest


def anomalies(folder):
    ds, errs = load_dataset(folder)
    assert ds is None, "expected the dataset to be blocked"
    assert errs, "a blocked dataset must list its anomalies"
    return [e.to_dict() for e in errs]


def one(errs, **match):
    hits = [e for e in errs if all(str(e[k]) == str(v) if v is not None else e[k] is None for k, v in match.items())]
    assert hits, f"no anomaly matching {match} in {errs}"
    return hits[0]


def test_sample_data_passes(sample_copy):
    ds, errs = load_dataset(sample_copy)
    assert errs == []
    assert ds is not None
    counts = sample_manifest()["counts"]
    assert len(ds.deals.rows) == counts["deals"]
    assert len(ds.invoices.rows) == counts["invoices"]
    assert len(ds.settlements.rows) == counts["settlements"]
    assert len(ds.fx.rows) == counts["fx_rates"]


def test_anomaly_has_the_five_fields(sample_copy):
    edit_csv(sample_copy / "crm_deals.csv", lambda h, rows: rows[0].update(stage="won"))
    e = anomalies(sample_copy)[0]
    assert set(e) == {"file", "row", "column", "value", "expected"}
    assert e == {
        "file": "crm_deals.csv",
        "row": 2,
        "column": "stage",
        "value": "won",
        "expected": "one of prospecting, qualified, proposal, negotiation, closed_won, closed_lost",
    }


def test_missing_column(sample_copy):
    def drop(h, rows):
        for r in rows:
            del r["owner"]
        return [c for c in h if c != "owner"], rows

    edit_csv(sample_copy / "crm_deals.csv", drop)
    one(anomalies(sample_copy), file="crm_deals.csv", column="owner", expected="this required column in the header")


def test_extra_column(sample_copy):
    def add(h, rows):
        for r in rows:
            r["notes"] = "x"
        return [*h, "notes"], rows

    edit_csv(sample_copy / "billing_invoices.csv", add)
    one(anomalies(sample_copy), file="billing_invoices.csv", column="notes", expected="no column outside the contract")


def test_duplicate_header(sample_copy):
    path = sample_copy / "bank_settlements.csv"
    text = path.read_text(encoding="utf-8").splitlines()
    text[0] = text[0].replace("payment_method", "currency")
    path.write_text("\n".join(text) + "\n", encoding="utf-8")
    one(anomalies(sample_copy), file="bank_settlements.csv", column="currency", expected="each column name once")


def test_duplicate_primary_key(sample_copy):
    edit_csv(sample_copy / "billing_invoices.csv", lambda h, rows: rows[1].update(invoice_id=rows[0]["invoice_id"]))
    e = one(anomalies(sample_copy), file="billing_invoices.csv", column="invoice_id")
    assert e["expected"].startswith("a unique primary key")
    assert e["row"] == 3


def test_broken_foreign_key_invoice_to_deal(sample_copy):
    edit_csv(sample_copy / "billing_invoices.csv", lambda h, rows: rows[0].update(deal_id="D-9999"))
    one(
        anomalies(sample_copy),
        file="billing_invoices.csv",
        column="deal_id",
        value="D-9999",
        expected="an existing crm_deals.deal_id",
    )


def test_broken_foreign_key_settlement_to_invoice(sample_copy):
    edit_csv(sample_copy / "bank_settlements.csv", lambda h, rows: rows[0].update(invoice_id="INV-99999"))
    one(anomalies(sample_copy), file="bank_settlements.csv", column="invoice_id", value="INV-99999")


@pytest.mark.parametrize(
    ("bad", "expected"),
    [
        ("2026-02-30", "a valid calendar date in YYYY-MM-DD format"),
        ("30/11/2026", "a date in YYYY-MM-DD format"),
        ("2026-11-3", "a date in YYYY-MM-DD format"),
    ],
)
def test_invalid_date(sample_copy, bad, expected):
    edit_csv(sample_copy / "crm_deals.csv", lambda h, rows: rows[0].update(close_date=bad))
    one(anomalies(sample_copy), file="crm_deals.csv", column="close_date", value=bad, expected=expected)


@pytest.mark.parametrize(
    ("bad", "expected"),
    [
        ("1000.005", "a decimal number with at most 2 decimals"),
        ("1e3", "a decimal number with a dot separator"),
        ("1000,50", "a decimal number with a dot separator"),
        ("NaN", "a decimal number with a dot separator"),
        ("-5.00", "a value >= 0"),
    ],
)
def test_invalid_decimal(sample_copy, bad, expected):
    edit_csv(sample_copy / "billing_invoices.csv", lambda h, rows: rows[0].update(billed_amount=bad))
    one(anomalies(sample_copy), file="billing_invoices.csv", column="billed_amount", value=bad, expected=expected)


def test_invalid_integer(sample_copy):
    edit_csv(sample_copy / "billing_invoices.csv", lambda h, rows: rows[0].update(attempt_count="1.0"))
    one(anomalies(sample_copy), column="attempt_count", expected="a whole number")


def test_required_value_missing(sample_copy):
    edit_csv(sample_copy / "crm_deals.csv", lambda h, rows: rows[0].update(account_name=""))
    one(anomalies(sample_copy), column="account_name", expected="a non-empty value")


def test_pattern_violation(sample_copy):
    edit_csv(sample_copy / "crm_deals.csv", lambda h, rows: rows[0].update(deal_id="DEAL-1"))
    one(anomalies(sample_copy), column="deal_id", value="DEAL-1")


def test_deal_r1_closed_won_without_mrr(sample_copy):
    edit_csv(sample_copy / "crm_deals.csv", lambda h, rows: rows[0].update(contracted_mrr="0.00"))
    one(
        anomalies(sample_copy),
        file="crm_deals.csv",
        column="contracted_mrr",
        expected="contracted_mrr > 0 when stage = closed_won (DEAL-R1)",
    )


def test_inv_r1_due_before_issue(sample_copy):
    edit_csv(sample_copy / "billing_invoices.csv", lambda h, rows: rows[0].update(due_date="2026-01-01"))
    one(anomalies(sample_copy), column="due_date", expected="due_date on or after issue_date (INV-R1)")


def test_inv_r2_failed_without_reason(sample_copy):
    def f(h, rows):
        rows[0].update(status="failed", last_failure_reason="")

    edit_csv(sample_copy / "billing_invoices.csv", f)
    one(anomalies(sample_copy), column="last_failure_reason", expected="a failure reason when status = failed (INV-R2)")


def test_pol_r1_missing_key(sample_copy):
    edit_csv(
        sample_copy / "revops_policy.csv",
        lambda h, rows: (h, [r for r in rows if r["policy_key"] != "amount_tolerance"]),
    )
    one(
        anomalies(sample_copy),
        file="revops_policy.csv",
        value="amount_tolerance",
        expected="policy key amount_tolerance exactly once (POL-R1), found 0",
    )


def test_pol_r1_duplicate_key(sample_copy):
    edit_csv(sample_copy / "revops_policy.csv", lambda h, rows: (h, [*rows, dict(rows[0])]))
    e = one(anomalies(sample_copy), file="revops_policy.csv", column="policy_key")
    assert e["expected"].startswith("a unique primary key")


def test_policy_unit_and_whole_number(sample_copy):
    def f(h, rows):
        for r in rows:
            if r["policy_key"] == "max_days_close_to_invoice":
                r["value"] = "3.5"
            if r["policy_key"] == "amount_tolerance":
                r["unit"] = "percent"

    edit_csv(sample_copy / "revops_policy.csv", f)
    errs = anomalies(sample_copy)
    one(errs, column="value", value="3.5", expected="a whole number of days for max_days_close_to_invoice")
    one(errs, column="unit", value="percent", expected="unit currency_amount for amount_tolerance")


def test_missing_file(sample_copy):
    (sample_copy / "bank_settlements.csv").unlink()
    one(anomalies(sample_copy), file="bank_settlements.csv", row=None, expected="the file to be present")


def test_not_utf8(sample_copy):
    path = sample_copy / "crm_deals.csv"
    path.write_bytes(path.read_bytes().replace(b"Equinox", "Équinox".encode("latin-1")))
    e = one(anomalies(sample_copy), file="crm_deals.csv")
    assert e["expected"].startswith("UTF-8 encoded text")


def test_utf8_bom_is_accepted(sample_copy):
    path = sample_copy / "crm_deals.csv"
    path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
    assert load_dataset(sample_copy)[1] == []


def test_ragged_row(sample_copy):
    path = sample_copy / "bank_settlements.csv"
    with path.open("a", encoding="utf-8") as f:
        f.write("STL-59999,INV-10001,2026-11-01\n")
    row = sample_manifest()["counts"]["settlements"] + 2  # header is line 1
    one(anomalies(sample_copy), file="bank_settlements.csv", row=row, expected="9 fields, found 3")


def test_every_anomaly_is_reported_not_only_the_first(sample_copy):
    def f(h, rows):
        rows[0].update(stage="won")
        rows[1].update(close_date="2026-13-01")
        rows[2].update(discount_pct="5.123")

    edit_csv(sample_copy / "crm_deals.csv", f)
    assert [e["row"] for e in anomalies(sample_copy)] == [2, 3, 4]


def test_blocked_run_executes_no_rule(sample_copy):
    edit_csv(sample_copy / "crm_deals.csv", lambda h, rows: rows[0].update(stage="won"))
    doc = run(sample_copy)
    assert doc["status"] == "blocked"
    assert doc["findings"] == []
    assert "kpis" not in doc
    assert doc["data_checks"]["label"] == "Data checks: 4 of 5 passed"


def test_cli_exit_code_when_blocked(in_tmp, capsys):
    edit_csv(in_tmp / "sample_data" / "crm_deals.csv", lambda h, rows: rows[0].update(stage="won"))
    code = main(["--data", "sample_data", "--as-of", "2026-11-30", "--out", "o/run.json"])
    assert code == 1
    assert "BLOCKED: 1 validation anomaly" in capsys.readouterr().err
    assert (in_tmp / "o" / "run.json").exists()


def test_cli_rejects_bad_as_of(tmp_path, capsys):
    # argparse errors no longer exit the interpreter: they are logged with a code, exit code 2.
    assert main(["--data", str(tmp_path), "--as-of", "30-11-2026", "--out", str(tmp_path / "r.json")]) == 2
    assert "expected YYYY-MM-DD [RRG-E001]" in capsys.readouterr().err


def test_mini_dataset_helper_is_valid(tmp_path):
    folder = make_dataset(tmp_path / "d", deals=[{}])
    assert load_dataset(folder)[1] == []
    assert date(2026, 11, 30) == AS_OF


# ---------------------------------------------------------------------- settlements and FX contracts
def test_stl_r1_instructed_fields_go_together(sample_copy):
    edit_csv(sample_copy / "bank_settlements.csv", lambda h, rows: rows[0].update(instructed_currency="USD"))
    one(
        anomalies(sample_copy),
        file="bank_settlements.csv",
        column="instructed_amount",
        expected="instructed_currency and instructed_amount both present or both empty (STL-R1)",
    )


def test_stl_r2_same_currency_must_match(sample_copy):
    def f(h, rows):
        rows[0].update(instructed_currency=rows[0]["currency"], instructed_amount="1.00")

    edit_csv(sample_copy / "bank_settlements.csv", f)
    one(
        anomalies(sample_copy),
        column="instructed_amount",
        expected="instructed_amount = settled_amount when instructed_currency = currency (STL-R2)",
    )


def test_fx_rate_scale_and_base(sample_copy):
    def f(h, rows):
        rows[0].update(fx_rate="1.0765001")
        rows[1].update(base_currency="USD")

    edit_csv(sample_copy / "fx_rates.csv", f)
    errs = anomalies(sample_copy)
    one(errs, file="fx_rates.csv", column="fx_rate", expected="a decimal number with at most 6 decimals")
    one(errs, file="fx_rates.csv", column="base_currency", value="USD", expected="one of EUR")


def test_fx_r1_missing_closing_rate_blocks_the_run(sample_copy):
    edit_csv(
        sample_copy / "fx_rates.csv",
        lambda h, rows: (h, [r for r in rows if not (r["rate_date"] == "2026-11-30" and r["quote_currency"] == "GBP")]),
    )
    doc = run(sample_copy)
    assert doc["status"] == "blocked"
    one(
        doc["data_checks"]["anomalies"],
        file="fx_rates.csv",
        value="2026-11-30",
        expected="a EUR/GBP rate on 2026-11-30 (FX-R1)",
    )


def test_fx_r2_missing_settlement_date_rate_blocks_the_run(sample_copy):
    edit_csv(
        sample_copy / "fx_rates.csv",
        lambda h, rows: (h, [r for r in rows if not (r["rate_date"] == "2026-11-17" and r["quote_currency"] == "USD")]),
    )
    doc = run(sample_copy)
    one(doc["data_checks"]["anomalies"], value="2026-11-17", expected="a EUR/USD rate on 2026-11-17 (FX-R2)")


# ------------------------------------------------------------------------------ remaining failure paths
def test_value_above_maximum(sample_copy):
    edit_csv(sample_copy / "crm_deals.csv", lambda h, rows: rows[0].update(discount_pct="100.01"))
    one(anomalies(sample_copy), column="discount_pct", value="100.01", expected="a value <= 100")


def test_text_longer_than_contract(sample_copy):
    edit_csv(sample_copy / "crm_deals.csv", lambda h, rows: rows[0].update(account_name="A" * 121))
    one(anomalies(sample_copy), column="account_name", expected="at most 120 characters")


def test_empty_file_has_no_header(sample_copy):
    (sample_copy / "fx_rates.csv").write_text("", encoding="utf-8")
    one(anomalies(sample_copy), file="fx_rates.csv", row=1, expected="a header row")


def test_contract_with_unimplemented_row_rule_is_a_programming_error(tmp_path):
    contract = json.loads((ROOT / "contracts" / "crm_deals.contract.json").read_text(encoding="utf-8"))
    contract["row_rules"].append({"id": "DEAL-R99", "rule": "not implemented"})
    (tmp_path / "crm_deals.contract.json").write_text(json.dumps(contract), encoding="utf-8")
    with pytest.raises(ContractError, match="unimplemented row rules"):
        load_contract("crm_deals", tmp_path)


def test_unknown_column_type_is_a_programming_error():
    with pytest.raises(ContractError, match="unknown column type"):
        _parse_cell("x", {"name": "c", "type": "uuid", "required": True})
