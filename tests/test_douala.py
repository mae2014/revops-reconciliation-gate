"""The fictional Douala distributor: its answer key is recomputed here from the files alone."""

import csv
import importlib.util
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from rrg_workspace import records
from rrg_workspace.billing import FINDINGS, review
from rrg_workspace.cash import review_cash
from rrg_workspace.money import SUPPORTED_CURRENCIES, Money

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "scenarios" / "douala"
AS_OF = "2026-11-30"
TABLES = (
    "customers",
    "contracts",
    "obligations",
    "amendments",
    "invoices",
    "invoice_lines",
    "credit_notes",
    "payments",
    "allocations",
    "withholdings",
)


def read(path, delimiter=","):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter=delimiter))


def load():
    return {name: read(FOLDER / "records" / f"{name}.csv") for name in TABLES}


def number(value):
    return Decimal(value or "0")


def net_billed(t):
    """What valid invoices say, credits deducted: per obligation, per invoice, and in which currencies."""
    credited, owed, billed, currencies = defaultdict(Decimal), defaultdict(Decimal), defaultdict(Decimal), {}
    invoices = {r["invoice_id"]: r for r in t["invoices"]}
    for r in t["credit_notes"]:
        if r["issued_on"] <= AS_OF:
            credited[r["line_id"], "net"] += number(r["amount_excl_tax"])
            credited[r["line_id"], "tax"] += number(r["tax"])
    for r in t["invoice_lines"]:
        inv = invoices[r["invoice_id"]]
        if inv["status"] == "void" or inv["issued_on"] > AS_OF:
            continue
        net = number(r["amount_excl_tax"]) - credited[r["line_id"], "net"]
        owed[r["invoice_id"]] += net + number(r["tax"]) - credited[r["line_id"], "tax"]
        billed[r["obligation_id"]] += net
        currencies.setdefault(r["obligation_id"], set()).add(inv["currency"])
    return owed, billed, currencies


def agreed_price(t, obligation):
    price = number(obligation["amount_excl_tax"])
    for change in t["amendments"]:
        mine = change["obligation_id"] == obligation["obligation_id"]
        if mine and change["status"] == "approved" and change["approved_on"] <= AS_OF:
            assert number(change["old_amount"]) == price
            price = number(change["new_amount"])
    return price


def documented_cut(t, key):
    """The largest reduction that a pending amendment or the credits mention, without settling it."""
    pending = [r for r in t["amendments"] if r["obligation_id"] == key and r["status"] == "pending"]
    lines = {r["line_id"] for r in t["invoice_lines"] if r["obligation_id"] == key}
    credited = sum((number(r["amount_excl_tax"]) for r in t["credit_notes"] if r["line_id"] in lines), Decimal(0))
    return max([credited, *(number(r["old_amount"]) - number(r["new_amount"]) for r in pending)])


def billing_side(t):
    _, billed, currencies = net_billed(t)
    found = {}
    for r in t["obligations"]:
        key = r["obligation_id"]
        if r["trigger_date"] > AS_OF:
            continue
        unproven = r["trigger"] != "schedule" and not r["proof"]
        if unproven or currencies.get(key, {r["currency"]}) != {r["currency"]}:
            found["to_review", key] = ("", "none")
            continue
        gap = agreed_price(t, r) - billed[key]
        if gap > 0 and r["invoice_by"] < AS_OF:
            explained = min(gap, documented_cut(t, key))
            if explained:
                found["to_justify", key] = (explained, "none")
            if gap > explained:
                found["underbilled", key] = (gap - explained, "none")
        elif gap < 0:
            found["overbilled", key] = (-gap, "none")
    return found


def confirmed_cash(t):
    """Cash that counts, per invoice and per payment, and the invoices nobody may chase yet."""
    paid, used, hold = defaultdict(Decimal), defaultdict(Decimal), set()
    payments, invoices = ({next(iter(r.values())): r for r in t[name]} for name in ("payments", "invoices"))
    for r in t["allocations"]:
        pay, inv = payments[r["payment_id"]], invoices[r["invoice_id"]]
        assert pay["currency"] == inv["currency"]
        other_payer = pay["customer_id"] != inv["customer_id"]
        if pay["status"] == "pending" or other_payer or number(pay["withholding_claimed"]):
            hold.add(r["invoice_id"])
        if pay["status"] == "settled" and not other_payer and inv["status"] != "void":
            paid[r["invoice_id"]] += number(r["amount"])
            used[r["payment_id"]] += number(r["amount"])
    for r in t["withholdings"]:
        paid[r["invoice_id"]] += number(r["amount"])
    return paid, used, hold


def recompute(t):
    """A plain reading of the records: returns {(category, entity): (amount, contact)}."""
    found = billing_side(t)
    owed, _, _ = net_billed(t)
    paid, used, hold = confirmed_cash(t)
    disputed = {key for category, key in found if category == "overbilled"}
    hold |= {r["invoice_id"] for r in t["invoice_lines"] if r["obligation_id"] in disputed}
    unapplied = set()
    for r in t["payments"]:
        left = number(r["gross_amount"]) - used[r["payment_id"]]
        assert left >= 0
        if r["status"] == "settled" and left:
            found["unapplied_cash", r["payment_id"]] = (left, "none")
            unapplied.add(r["customer_id"])
    for inv in t["invoices"]:
        key = inv["invoice_id"]
        left = owed[key] - paid[key]
        if left > 0 and inv["due_on"] < AS_OF:
            held = key in hold or inv["customer_id"] in unapplied
            found["open_balance", key] = (left, "suspended" if held else "allowed")
    return found


def test_every_answer_in_the_key_is_recomputed_from_the_records():
    key = {
        (r["category"], r["entity_id"]): (number(r["amount"]) if r["amount"] else "", r["contact"])
        for r in read(FOLDER / "expected.csv")
    }
    assert recompute(load()) == key


def test_the_two_reviews_find_every_answer_and_nothing_else():
    """The workspace reads the same records and must agree with the key on D01 to D24, without seeing it."""
    key = {(r["category"], r["entity_id"]): (r["amount"] or None, r["contact"]) for r in read(FOLDER / "expected.csv")}
    zero, cutoff = {code: Money.from_text("0", code) for code in SUPPORTED_CURRENCIES}, date(2026, 11, 30)
    loaded = records.load(FOLDER / "records")
    decisions = review(loaded.books, cutoff, zero)
    cash = review_cash(loaded.cash, loaded.books, decisions, cutoff, zero)
    found = {
        (f.kind, f.obligation_id): (f.amount.to_wire()["amount"] if f.amount else None, "none")
        for d in decisions
        for f in d.findings
        if f.kind in FINDINGS
    }
    contact = {"remind": "allowed", "hold": "suspended", "credit_balance": "none"}
    for d in cash.invoices:
        if d.kind in contact:
            found["open_balance", d.invoice_id] = (d.remaining.to_wire()["amount"], contact[d.kind])
    for p in cash.payments:
        if not p.matched:
            found["unapplied_cash", p.payment_id] = (p.left.to_wire()["amount"], "none")
    assert found == key
    assert len(key) == 22


def test_every_case_belongs_to_one_customer_and_quiet_customers_stay_quiet():
    t, cases, expected = load(), read(FOLDER / "cases.csv"), read(FOLDER / "expected.csv")
    assert len(cases) == 24
    assert len({c["customer_id"] for c in cases}) == 24
    assert {c["case"] for c in cases if c["expects_finding"] == "yes"} == {r["case"] for r in expected}
    assert sum(c["expects_finding"] == "no" for c in cases) == 8
    owner = {r["contract_id"]: r["customer_id"] for r in t["contracts"]}
    who = {r["obligation_id"]: owner[r["contract_id"]] for r in t["obligations"]}
    who |= {r["invoice_id"]: r["customer_id"] for r in t["invoices"]}
    who |= {r["payment_id"]: r["customer_id"] for r in t["payments"]}
    parents = {r["customer_id"]: r["parent_id"] for r in t["customers"]}
    for r in expected:
        customer = next(c["customer_id"] for c in cases if c["case"] == r["case"])
        assert who[r["entity_id"]] in {customer, parents[customer]}


def test_the_reference_example_is_exact():
    rows = {(r["case"], r["category"]): r["amount"] for r in read(FOLDER / "expected.csv")}
    assert rows["D01", "underbilled"] == "8000.00"
    assert rows["D01", "open_balance"] == "7000.00"


def test_references_resolve_and_keys_are_unique():
    t = load()
    keys = {name: [next(iter(r.values())) for r in rows] for name, rows in t.items()}
    for name, values in keys.items():
        assert len(values) == len(set(values)), name
    links = [
        ("contracts", "customer_id", "customers"),
        ("obligations", "contract_id", "contracts"),
        ("amendments", "obligation_id", "obligations"),
        ("invoices", "customer_id", "customers"),
        ("invoice_lines", "invoice_id", "invoices"),
        ("invoice_lines", "obligation_id", "obligations"),
        ("credit_notes", "line_id", "invoice_lines"),
        ("payments", "customer_id", "customers"),
        ("allocations", "payment_id", "payments"),
        ("allocations", "invoice_id", "invoices"),
        ("withholdings", "invoice_id", "invoices"),
    ]
    for table, column, target in links:
        assert {r[column] for r in t[table]} <= set(keys[target]), (table, column)


def test_cfa_francs_have_no_cents_and_other_currencies_have_two():
    t = load()
    currency = {r["invoice_id"]: r["currency"] for r in t["invoices"]}
    seen = [(r["amount_excl_tax"], r["currency"]) for r in t["obligations"]]
    seen += [(r["gross_amount"], r["currency"]) for r in t["payments"]]
    for r in t["invoice_lines"]:
        seen += [(r["amount_excl_tax"], currency[r["invoice_id"]]), (r["tax"], currency[r["invoice_id"]])]
    assert {c for _, c in seen} == {"XAF", "XOF", "KES", "EUR"}
    for amount, code in seen:
        assert len(amount.partition(".")[2]) == (0 if code in {"XAF", "XOF"} else 2), (amount, code)


def test_the_company_is_visibly_fictional():
    for r in load()["customers"]:
        assert r["name"].endswith(("(fictif)", "(fictional)"))


def plain(value):
    whole, _, cents = value.replace(" ", "").partition(",")
    return Decimal(whole.replace(".", "") + (f".{cents}" if cents else ""))


def test_messy_exports_carry_the_same_money_as_the_records():
    t = load()
    contracts = read(FOLDER / "exports" / "contrats.csv", ";")
    assert [plain(r["Montant HT"]) for r in contracts] == [number(r["amount_excl_tax"]) for r in t["obligations"]]
    bills = read(FOLDER / "exports" / "factures.csv", ";")
    assert bills[-1] in bills[:-1]  # one line pasted twice, on purpose
    booked = sum(number(r["amount_excl_tax"]) for r in t["invoice_lines"])
    booked -= sum(number(r["amount_excl_tax"]) for r in t["credit_notes"])
    assert sum(plain(r["HT"]) for r in bills[:-1]) == booked
    bank = read(FOLDER / "exports" / "paiements.csv", ";")
    assert [plain(r["Crédit"]) for r in bank] == [number(r["gross_amount"]) - number(r["fee"]) for r in t["payments"]]


def test_files_are_the_generator_output(tmp_path):
    spec = importlib.util.spec_from_file_location("generate_douala", ROOT / "tools" / "generate_douala.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    assert tool.main(["tool", str(tmp_path)]) == 0
    made = {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*.csv")}
    kept = {p.relative_to(FOLDER): p.read_bytes() for p in FOLDER.rglob("*.csv")}
    assert made == kept


@pytest.mark.parametrize(
    ("table", "column", "row", "value"),
    [
        ("obligations", "amount_excl_tax", 0, "400001"),
        ("payments", "status", 0, "pending"),
        ("invoices", "status", 0, "void"),
        ("allocations", "amount", 0, "1"),
    ],
)
def test_the_check_notices_a_changed_record(table, column, row, value):
    t = load()
    before = recompute(t)
    t[table][row][column] = value
    assert recompute(t) != before
