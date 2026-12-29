"""The cash review: specs/workspace/v0.2/cash-review.md, rule by rule."""

import random
import shutil
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from rrg_workspace import __main__ as command
from rrg_workspace import cash as module
from rrg_workspace import records
from rrg_workspace.billing import Books, Credit, InvoiceLine, Obligation, review
from rrg_workspace.cash import Allocation, CashBooks, Certificate, Invoice, Payment, review_cash
from rrg_workspace.money import SUPPORTED_CURRENCIES, Money

FOLDER = Path(__file__).resolve().parents[1] / "scenarios" / "douala" / "records"
ZERO = {code: Money.from_text("0", code) for code in SUPPORTED_CURRENCIES}
CUTOFF = date(2026, 11, 30)
LATE = date(2026, 12, 1)


def m(value, currency="EUR"):
    return Money.from_text(value, currency)


F = Invoice("F", "C", date(2026, 9, 1), date(2026, 10, 1), "EUR", void=False)
G = replace(F, key="G")
LF = InvoiceLine("LF", "F", "C", "O", m("100"), m("20"), date(2026, 9, 1), void=False)
LG = replace(LF, key="LG", invoice_id="G", net=m("30"), tax=m("0"))
P = Payment("P", "C", date(2026, 10, 5), m("120"), m("0"), "settled", m("0"))
PF = Allocation("PF", "P", "F", m("120"))
CREDIT = Credit("A", "LF", m("10"), m("2"), date(2026, 10, 20))
PAPER = Certificate("W", "F", m("5"), date(2026, 10, 20))


def look(payments=(), allocations=(), *, invoices=(F,), lines=(LF,), credits=(), papers=(), billing=(), limits=ZERO):
    books = Books((), lines=tuple(lines), credits=tuple(credits))
    desk = CashBooks(tuple(invoices), tuple(payments), tuple(allocations), tuple(papers))
    found = review_cash(desk, books, billing, CUTOFF, limits)
    bills = {d.invoice_id: (d.kind, d.reason, d.remaining.to_wire()["amount"]) for d in found.invoices}
    money = {p.payment_id: (p.reason, p.left.to_wire()["amount"]) for p in found.payments if not p.matched}
    return bills, money


def test_paid_unpaid_and_partly_paid():
    assert look([P], [PF]) == ({"F": ("settled", "", "0.00")}, {})
    assert look() == ({"F": ("remind", "unpaid", "120.00")}, {})
    half = look([replace(P, gross=m("50"))], [replace(PF, amount=m("50"))])
    assert half == ({"F": ("remind", "partly_paid", "70.00")}, {})


def test_an_invoice_is_late_the_day_after_its_due_date():
    assert look(invoices=[replace(F, due_on=CUTOFF)])[0]["F"][0] == "not_due"
    assert look(invoices=[replace(F, due_on=date(2026, 11, 29))])[0]["F"][0] == "remind"


def test_one_payment_for_two_invoices_and_the_reverse():
    both = {"invoices": (F, G), "lines": (LF, LG)}
    split = [PF, replace(PF, key="PG", invoice_id="G", amount=m("30"))]
    bills, money = look([replace(P, gross=m("160"))], split, **both)
    assert {k: v[0] for k, v in bills.items()} == {"F": "settled", "G": "settled"}
    assert money == {"P": ("remainder", "10.00")}
    parts = [replace(P, gross=m("40")), replace(P, key="Q", gross=m("80"))]
    links = [replace(PF, amount=m("40")), replace(PF, key="QF", payment_id="Q", amount=m("80"))]
    assert look(parts, links) == ({"F": ("settled", "", "0.00")}, {})


def test_one_cent_above_a_payment_refuses_all_its_allocations():
    both = {"invoices": (F, G), "lines": (LF, LG)}
    split = [PF, replace(PF, key="PG", invoice_id="G", amount=m("30"))]
    bills, money = look([replace(P, gross=m("149.99"))], split, **both)
    assert bills == {
        "F": ("hold", "payment_to_correct", "120.00"),
        "G": ("hold", "payment_to_correct", "30.00"),
    }
    assert money == {"P": ("above_payment", "149.99")}


def test_one_cent_above_an_invoice_refuses_its_allocations():
    bills, money = look([replace(P, gross=m("200"))], [replace(PF, amount=m("120.01"))])
    assert bills == {"F": ("hold", "payment_to_correct", "120.00")}
    assert money == {"P": ("above_invoice", "200.00")}


def test_a_credit_note_after_the_payment_leaves_a_credit_balance():
    assert look([P], [PF], credits=[CREDIT])[0] == {"F": ("credit_balance", "", "-12.00")}
    assert look([P], [PF], credits=[replace(CREDIT, issued_on=LATE)])[0]["F"][0] == "settled"
    assert look(credits=[CREDIT])[0] == {"F": ("remind", "unpaid", "108.00")}


def test_a_pending_payment_settles_nothing_and_suspends_the_reminder():
    coming = replace(P, status="pending")
    assert look([coming], [PF]) == ({"F": ("hold", "payment_pending", "120.00")}, {})
    assert look([coming]) == ({"F": ("hold", "payment_pending", "120.00")}, {})  # it names no invoice
    assert look([replace(coming, customer_id="D")])[0]["F"][0] == "remind"
    elsewhere = look([coming], [replace(PF, invoice_id="G", amount=m("30"))], invoices=(F, G), lines=(LF, LG))[0]
    assert (elsewhere["F"][0], elsewhere["G"][0]) == ("remind", "hold")


def test_a_returned_payment_settles_nothing_and_allows_the_reminder():
    assert look([replace(P, status="reversed")], [PF]) == ({"F": ("remind", "payment_returned", "120.00")}, {})


def test_another_company_paying_suspends_the_reminder_and_settles_nothing():
    bills, money = look([replace(P, customer_id="PARENT")], [PF])
    assert bills == {"F": ("hold", "paid_by_other_company", "120.00")}
    assert money == {"P": ("other_company", "120.00")}


def test_another_currency_is_never_converted():
    dollars = replace(P, gross=m("120", "USD"), fee=m("0", "USD"), withheld=m("0", "USD"))
    bills, money = look([dollars], [replace(PF, amount=m("120", "USD"))])
    assert bills == {"F": ("hold", "payment_to_correct", "120.00")}
    assert money == {"P": ("other_currency", "120.00")}


def test_cash_on_a_void_or_future_invoice_waits_and_protects_the_new_one():
    for old in (replace(F, void=True), replace(F, issued_on=LATE)):
        line = replace(LF, void=old.void, issued_on=old.issued_on)
        bills, money = look([P], [PF], invoices=(old, G), lines=(line, LG))
        assert bills == {"G": ("hold", "unmatched_cash", "30.00")}
        assert money == {"P": ("invoice_not_valid", "120.00")}


def test_an_equal_amount_without_reference_is_not_a_match():
    bills, money = look([P])
    assert bills == {"F": ("hold", "unmatched_cash", "120.00")}
    assert money == {"P": ("no_invoice", "120.00")}
    assert look([replace(P, customer_id="D")])[0]["F"][0] == "remind"


def test_a_certificate_settles_but_is_not_cash():
    net = replace(P, gross=m("115"), withheld=m("5"))
    link = [replace(PF, amount=m("115"))]
    assert look([net], link)[0] == {"F": ("hold", "certificate_missing", "5.00")}
    assert look([net], link, papers=[PAPER])[0] == {"F": ("settled", "", "0.00")}
    assert look([net], link, papers=[replace(PAPER, received_on=LATE)])[0]["F"][1] == "certificate_missing"
    assert look([net], link, papers=[replace(PAPER, amount=m("4.99"))])[0]["F"] == (
        "hold",
        "certificate_missing",
        "0.01",
    )
    desk = CashBooks((F,), (net,), tuple(link), (PAPER,))
    (decision,) = review_cash(desk, Books((), lines=(LF,)), (), CUTOFF, ZERO).invoices
    assert (decision.total, decision.cash, decision.certified) == (m("120"), m("115"), m("5"))
    assert look(papers=[PAPER])[0] == {"F": ("remind", "partly_paid", "115.00")}


def test_a_mobile_money_fee_never_makes_the_customer_short():
    assert look([replace(P, fee=m("2"))], [PF]) == ({"F": ("settled", "", "0.00")}, {})


def test_a_disputed_invoice_is_not_chased():
    due = Obligation("O", "C", "schedule", date(2026, 9, 1), "", m("50"), date(2026, 9, 6))
    billing = review(Books((due,), lines=(LF,)), CUTOFF, ZERO)
    assert look(billing=billing)[0] == {"F": ("hold", "billing_disputed", "120.00")}
    unproven = review(Books((replace(due, trigger="delivery", price=m("100")),), lines=(LF,)), CUTOFF, ZERO)
    assert look(billing=unproven)[0]["F"][1] == "billing_disputed"
    fine = review(Books((replace(due, price=m("200")),), lines=(LF,)), CUTOFF, ZERO)
    assert look(billing=fine)[0]["F"][0] == "remind"  # billed too little, but what was billed is owed


def test_what_is_dated_after_the_cutoff_is_not_known():
    assert look([replace(P, paid_on=LATE)], [PF]) == ({"F": ("remind", "unpaid", "120.00")}, {})
    assert look([replace(P, paid_on=CUTOFF)], [PF])[0]["F"][0] == "settled"
    assert look(invoices=[replace(F, issued_on=LATE)]) == ({}, {})


def test_the_first_reason_in_the_specification_wins():
    everything = [
        replace(P, customer_id="D"),
        replace(P, key="Q", status="pending"),
        replace(P, key="R", gross=m("7")),
    ]
    links = [PF, replace(PF, key="QF", payment_id="Q")]
    assert look(everything, links)[0]["F"][1] == "paid_by_other_company"
    assert look(everything[1:], links[1:])[0]["F"][1] == "payment_pending"


def test_the_tolerance_is_explicit():
    short = ([replace(P, gross=m("119.99"))], [replace(PF, amount=m("119.99"))])
    assert look(*short)[0]["F"][0] == "remind"
    assert look(*short, limits={"EUR": m("0.01")})[0]["F"][0] == "settled"
    over = [replace(P, gross=m("120.01"))]
    assert look(over, [PF])[1] == {"P": ("remainder", "0.01")}
    assert look(over, [PF], limits={"EUR": m("0.01")})[1] == {}
    with pytest.raises(ValueError, match="tolerance"):
        look(limits={})


def test_impossible_records_are_refused():
    for bad in ({"gross": m("0")}, {"fee": m("-1")}, {"fee": m("120.01")}, {"withheld": m("-1")}):
        with pytest.raises(ValueError, match="positive payment"):
            replace(P, **bad)
    with pytest.raises(ValueError, match="one currency"):
        replace(P, fee=m("0", "USD"))
    for row in (PF, PAPER):
        with pytest.raises(ValueError, match="positive"):
            replace(row, amount=m("0"))
    with pytest.raises(ValueError, match="at least one line"):
        look(lines=())
    with pytest.raises(ValueError, match="currency of its payment"):
        look([P], [replace(PF, amount=m("1", "USD"))])


def test_references_exist_and_identifiers_are_unique():
    for kwargs in (
        {"payments": [P], "allocations": [replace(PF, invoice_id="X")]},
        {"payments": [P], "allocations": [replace(PF, payment_id="X")]},
        {"papers": [replace(PAPER, invoice_id="X")]},
        {"credits": [replace(CREDIT, line_id="X")]},
        {"lines": [LF, replace(LF, key="L2", invoice_id="X")]},
    ):
        with pytest.raises(ValueError, match="unknown reference"):
            look(**kwargs)
    for kwargs in (
        {"payments": [P, replace(P)]},
        {"invoices": [F, replace(F)]},
        {"payments": [P], "allocations": [PF, replace(PF)]},
        {"papers": [PAPER, replace(PAPER)]},
    ):
        with pytest.raises(ValueError, match="duplicate"):
            look(**kwargs)


def test_random_desks_agree_with_plain_integers():
    """An oracle in whole cents, written apart: who counts, what is left, and whether a reminder is safe."""
    rng = random.Random(29122026)
    seen = set()
    for _ in range(3000):
        n = rng.randint(1, 3)
        size = [rng.randint(1, 30) for _ in range(n)]
        who = [rng.choice("CD") for _ in range(n)]
        late = [rng.random() < 0.8 for _ in range(n)]
        pays = [
            (rng.choice("CD"), rng.randint(1, 40), rng.choice(["settled"] * 4 + ["pending", "reversed"]))
            for _ in range(rng.randint(0, 3))
        ]
        links = [(p, rng.randrange(n), rng.randint(1, 25)) for p in range(len(pays)) for _ in range(rng.randint(0, 2))]

        def c(cents):
            return m(f"{cents // 100}.{cents % 100:02d}")

        invoices = [
            replace(F, key=f"F{i}", customer_id=who[i], due_on=date(2026, 10, 1) if late[i] else CUTOFF)
            for i in range(n)
        ]
        lines = [
            replace(LF, key=f"L{i}", invoice_id=f"F{i}", customer_id=who[i], net=c(size[i]), tax=c(0)) for i in range(n)
        ]
        payments = [
            replace(P, key=f"P{i}", customer_id=k, gross=c(gross), status=status)
            for i, (k, gross, status) in enumerate(pays)
        ]
        rows = [Allocation(f"A{j}", f"P{p}", f"F{i}", c(a)) for j, (p, i, a) in enumerate(links)]
        for table in (invoices, lines, payments, rows):
            rng.shuffle(table)

        asked = [sum(a for p, _, a in links if p == q) for q in range(len(pays))]
        good = [
            (p, i, a)
            for p, i, a in links
            if pays[p][2] == "settled" and asked[p] <= pays[p][1] and pays[p][0] == who[i]
        ]
        full = {i for i in range(n) if sum(a for _, j, a in good if j == i) <= size[i]}
        counted = [(p, i, a) for p, i, a in good if i in full]
        left = {
            f"P{p}": gross - sum(a for q, _, a in counted if q == p)
            for p, (_, gross, status) in enumerate(pays)
            if status == "settled"
        }
        loose = {pays[int(k[1:])][0] for k, v in left.items() if v}
        want = {}
        for i in range(n):
            open_ = size[i] - sum(a for _, j, a in counted if j == i)
            doubt = (
                who[i] in loose
                or any(j == i and pays[p][2] == "settled" and (p, j, a) not in counted for p, j, a in links)
                or any(j == i and pays[p][2] == "pending" for p, j, _ in links)
                or any(k == who[i] and s == "pending" and not asked[p] for p, (k, _, s) in enumerate(pays))
            )
            kind = "settled" if not open_ else "not_due" if not late[i] else "hold" if doubt else "remind"
            want[f"F{i}"] = (kind, open_)
            seen.add(kind)
        bills, money = look(payments, rows, invoices=invoices, lines=lines)
        assert {k: (v[0], int(v[2].replace(".", ""))) for k, v in bills.items()} == want
        assert {k: int(v[1].replace(".", "")) for k, v in money.items()} == {k: v for k, v in left.items() if v}
    assert seen == {"settled", "not_due", "hold", "remind"}


def test_an_issued_invoice_without_a_line_is_refused(tmp_path):
    folder = Path(shutil.copytree(FOLDER, tmp_path / "records"))
    path = folder / "invoice_lines.csv"
    rows = path.read_text(encoding="utf-8").splitlines(keepends=True)
    path.write_text("".join(rows[:-1]), encoding="utf-8")
    with pytest.raises(records.RecordsRefusedError) as caught:
        records.load(folder)
    assert [(a.file, a.column) for a in caught.value.anomalies] == [("invoice_lines.csv", "invoice_id")]


def test_every_reason_has_a_sentence_and_a_credit_is_shown_as_a_positive_amount(tmp_path, capsys):
    assert set(module._HOLD) | {"unpaid", "partly_paid", "payment_returned", ""} == set(command.INVOICE_REASONS)
    assert set(module._UNMATCHED) == set(command.PAYMENT_REASONS)
    folder = Path(shutil.copytree(FOLDER, tmp_path / "records"))
    path = folder / "credit_notes.csv"
    with path.open("a", encoding="utf-8") as handle:
        handle.write("AVO-003,LIG-001,2026-05-01,80000,15400,Test\n")
    assert command.main([str(folder), "--date", "2026-11-30"]) == 0
    assert "Clients à qui l'on doit peut-être de l'argent : 1 (95 400 XAF)" in capsys.readouterr().out
