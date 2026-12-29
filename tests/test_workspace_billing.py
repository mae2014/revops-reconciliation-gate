"""The billing review: specs/workspace/v0.2/billing-review.md, rule by rule."""

import random
import shutil
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from rrg_workspace import __main__ as command
from rrg_workspace import records
from rrg_workspace.billing import Amendment, Books, Credit, InvoiceLine, Obligation, review
from rrg_workspace.money import SUPPORTED_CURRENCIES, Money

FOLDER = Path(__file__).resolve().parents[1] / "scenarios" / "douala" / "records"
ZERO = {code: Money.from_text("0", code) for code in SUPPORTED_CURRENCIES}
CUTOFF = date(2026, 11, 30)


def m(value, currency="EUR"):
    return Money.from_text(value, currency)


DUE = Obligation("O", "C", "schedule", date(2026, 9, 1), "", m("100"), date(2026, 9, 6))
LINE = InvoiceLine("L", "F", "C", "O", m("100"), m("20"), date(2026, 9, 2), void=False)
CREDIT = Credit("A", "L", m("10"), m("2"), date(2026, 9, 20))
CUT = Amendment("V", "O", m("100"), m("90"), date(2026, 9, 10), date(2026, 9, 11))


def see(due=DUE, amendments=(), lines=(), credits=(), *, cutoff=CUTOFF, tolerances=ZERO):
    (decision,) = review(Books((due,), tuple(amendments), tuple(lines), tuple(credits)), cutoff, tolerances)
    return [(f.kind, f.amount.to_wire()["amount"] if f.amount else None, f.reason) for f in decision.findings]


MATCHED = [("matched", "0.00", "")]


def test_the_signed_price_is_the_reference_not_a_monthly_figure():
    due = replace(DUE, price=m("100000"))
    assert see(due, lines=[replace(LINE, net=m("92000"))]) == [("underbilled", "8000.00", "short_invoice")]


def test_twelve_instalments_add_up_to_the_annual_price():
    amounts = ["8333.33"] * 8 + ["8333.34"] * 4
    dues = tuple(replace(DUE, key=f"O{i:02d}", price=m(a)) for i, a in enumerate(amounts))
    lines = tuple(replace(LINE, key=f"L{d.key}", obligation_id=d.key, net=d.price) for d in dues)
    total = m("0")
    for decision in review(Books(dues, lines=lines), CUTOFF, ZERO):
        assert [f.kind for f in decision.findings] == ["matched"]
        total = total.add(decision.price)
    assert total == m("100000")


def test_exact_bill_never_billed_and_billed_in_two_lines():
    assert see(lines=[LINE]) == MATCHED
    assert see() == [("underbilled", "100.00", "never_invoiced")]
    assert see(lines=[replace(LINE, net=m("60")), replace(LINE, key="M", net=m("40"))]) == MATCHED


def test_the_last_day_to_invoice_is_still_in_time():
    assert see(cutoff=date(2026, 9, 6)) == [("open", "100.00", "still_in_time")]
    assert see(cutoff=date(2026, 9, 7)) == [("underbilled", "100.00", "never_invoiced")]


def test_the_trigger_date_starts_the_obligation():
    assert see(cutoff=date(2026, 8, 31)) == [("not_triggered", None, "")]
    assert see(cutoff=date(2026, 9, 1))[0][0] == "open"
    early = replace(LINE, issued_on=date(2026, 8, 20))
    assert see(lines=[early], cutoff=date(2026, 8, 31)) == [("to_review", None, "invoiced_before_trigger")]


def test_a_delivery_or_milestone_needs_its_proof():
    for trigger in ("delivery", "milestone"):
        due = replace(DUE, trigger=trigger)
        assert see(due) == [("to_review", None, "missing_proof")]
        assert see(replace(due, proof="BL-1")) == [("underbilled", "100.00", "never_invoiced")]


def test_what_happened_after_the_cutoff_is_not_known():
    late = date(2026, 12, 1)
    assert see(lines=[replace(LINE, issued_on=late)]) == [("underbilled", "100.00", "never_invoiced")]
    assert see(lines=[LINE], credits=[replace(CREDIT, issued_on=late)]) == MATCHED
    short = replace(LINE, net=m("90"))
    for change in (replace(CUT, approved_on=late), replace(CUT, effective_on=late)):
        assert see(amendments=[change], lines=[short]) == [("underbilled", "10.00", "short_invoice")]
    assert see(amendments=[replace(CUT, approved_on=CUTOFF, effective_on=CUTOFF)], lines=[short]) == MATCHED
    assert see(lines=[replace(LINE, issued_on=CUTOFF)]) == MATCHED


def test_approved_amendments_apply_in_order():
    second = replace(CUT, key="W", old=m("90"), new=m("70"), effective_on=date(2026, 10, 1))
    assert see(amendments=[second, CUT], lines=[replace(LINE, net=m("70"))]) == MATCHED
    assert see(amendments=[second], lines=[LINE]) == [("to_review", None, "amendment_conflict")]
    assert see(amendments=[replace(CUT, new=m("0"))]) == MATCHED


def test_a_cut_nobody_approved_is_a_question_not_a_loss():
    waiting = replace(CUT, approved_on=None)
    assert see(amendments=[waiting], lines=[replace(LINE, net=m("90"))]) == [
        ("to_justify", "10.00", "reduction_not_approved")
    ]
    assert see(amendments=[waiting], lines=[LINE]) == MATCHED
    assert see(amendments=[waiting], lines=[replace(LINE, net=m("70"))]) == [
        ("underbilled", "20.00", "short_invoice"),
        ("to_justify", "10.00", "reduction_not_approved"),
    ]


def test_a_credit_needs_an_agreement_on_the_price():
    assert see(lines=[LINE], credits=[CREDIT]) == [("to_justify", "10.00", "credit_without_amendment")]
    assert see(amendments=[CUT], lines=[LINE], credits=[CREDIT]) == MATCHED
    both = see(amendments=[replace(CUT, approved_on=None)], lines=[LINE], credits=[CREDIT])
    assert both == [("to_justify", "10.00", "reduction_not_approved")]  # the same 10, never 20


def test_a_pending_increase_does_not_hide_a_shortfall():
    more = replace(CUT, new=m("120"), approved_on=None)
    assert see(amendments=[more], lines=[replace(LINE, net=m("80"))]) == [("underbilled", "20.00", "short_invoice")]


def test_void_lines_and_their_credits_count_for_nothing():
    void = replace(LINE, void=True)
    assert see(lines=[void], credits=[CREDIT]) == [("underbilled", "100.00", "never_invoiced")]
    assert see(lines=[void, replace(LINE, key="M", invoice_id="G")]) == MATCHED


def test_billed_twice_and_billed_above_the_price():
    twice = [LINE, replace(LINE, key="M", invoice_id="G")]
    assert see(lines=twice) == [("overbilled", "100.00", "repeated_amount")]
    assert see(lines=[LINE, replace(LINE, key="M")]) == [("overbilled", "100.00", "above_price")]
    assert see(lines=[replace(LINE, net=m("110"))]) == [("overbilled", "10.00", "above_price")]


def test_doubt_gives_no_amount():
    other = replace(LINE, net=m("100", "USD"), tax=m("0", "USD"))
    assert see(lines=[other]) == [("to_review", None, "currency_conflict")]
    foreign = replace(CREDIT, net=m("10", "USD"), tax=m("0", "USD"))
    assert see(lines=[LINE], credits=[foreign]) == [("to_review", None, "currency_conflict")]
    assert see(lines=[replace(LINE, customer_id="D")]) == [("to_review", None, "customer_conflict")]
    for change in ({"net": m("100.01")}, {"tax": m("20.01")}):
        assert see(lines=[LINE], credits=[replace(CREDIT, **change)]) == [("to_review", None, "credit_above_line")]
    halves = [replace(CREDIT, net=m("60")), replace(CREDIT, key="B", net=m("60"))]
    assert see(lines=[LINE], credits=halves) == [("to_review", None, "credit_above_line")]
    whole = replace(CREDIT, net=m("100"), tax=m("20"))
    assert see(lines=[LINE], credits=[whole]) == [("to_justify", "100.00", "credit_without_amendment")]


def test_the_tolerance_is_explicit_and_per_currency():
    due, line = replace(DUE, price=m("1250.51", "KES")), replace(LINE, net=m("1250.50", "KES"), tax=m("0", "KES"))
    assert see(due, lines=[line]) == [("underbilled", "0.01", "short_invoice")]
    assert see(due, lines=[line], tolerances={"KES": m("0.01", "KES")}) == MATCHED
    for wrong in ({}, {"KES": m("1")}, {"KES": m("-1", "KES")}):
        with pytest.raises(ValueError, match="tolerance"):
            see(due, tolerances=wrong)


def test_one_franc_is_a_gap():
    due = replace(DUE, price=m("1000", "XAF"))
    line = replace(LINE, net=m("999", "XAF"), tax=m("0", "XAF"))
    assert see(due, lines=[line]) == [("underbilled", "1", "short_invoice")]


def test_impossible_records_are_refused():
    for bad in ({"price": m("0")}, {"price": m("-1")}):
        with pytest.raises(ValueError, match="positive price"):
            replace(DUE, **bad)
    for row in (LINE, CREDIT):
        for bad in ({"net": m("0")}, {"tax": m("-1")}, {"tax": m("1", "USD")}):
            with pytest.raises(ValueError, match="positive amount"):
                replace(row, **bad)
    for bad in ({"new": m("-1")}, {"new": m("1", "USD")}):
        with pytest.raises(ValueError, match="amendment"):
            replace(CUT, **bad)


@pytest.mark.parametrize(
    "books",
    [
        Books((DUE, replace(DUE, price=m("1")))),
        Books((DUE,), lines=(LINE, LINE, replace(LINE, net=m("1")))),
        Books((DUE,), amendments=(CUT, replace(CUT, new=m("1")))),
        Books((DUE,), lines=(LINE,), credits=(CREDIT, replace(CREDIT, net=m("1")))),
    ],
)
def test_one_identifier_names_one_record(books):
    with pytest.raises(ValueError, match="duplicate"):
        review(books, CUTOFF, ZERO)


def test_unknown_references_are_refused():
    for books in (
        Books((DUE,), lines=(replace(LINE, obligation_id="X"),)),
        Books((DUE,), amendments=(replace(CUT, obligation_id="X"),)),
        Books((DUE,), credits=(CREDIT,)),
    ):
        with pytest.raises(ValueError, match="unknown reference"):
            review(books, CUTOFF, ZERO)


def test_a_gap_on_one_obligation_never_hides_another():
    dues = (DUE, replace(DUE, key="P"))
    lines = (replace(LINE, net=m("120")), replace(LINE, key="M", obligation_id="P", net=m("80")))
    found = [(f.obligation_id, f.kind) for d in review(Books(dues, lines=lines), CUTOFF, ZERO) for f in d.findings]
    assert found == [("O", "overbilled"), ("P", "underbilled")]


def test_sources_name_only_the_records_that_were_read():
    late = replace(LINE, key="Z", issued_on=date(2026, 12, 1))
    books = Books((DUE,), (CUT,), (late, LINE), (CREDIT,))
    (decision,) = review(books, CUTOFF, ZERO)
    assert decision.sources == ("O", "V", "L", "A")
    assert (decision.price, decision.net_billed) == (m("90"), m("90"))


def test_random_books_agree_with_plain_integers():
    """An oracle in whole cents, written apart from the review: price, billed, claimed, then the split."""
    rng = random.Random(20261229)
    seen = set()
    for _ in range(4000):
        price = rng.randint(1, 60)
        sizes = [rng.randint(1, 40) for _ in range(rng.randint(0, 3))]
        voids = [rng.random() < 0.2 for _ in sizes]
        cuts = [rng.randint(0, n) if rng.random() < 0.4 else 0 for n in sizes]
        approved = rng.choice([None, rng.randint(0, 70)])
        pending = rng.choice([None, rng.randint(0, 70)])

        def c(cents):
            return m(f"{cents // 100}.{cents % 100:02d}")

        due = replace(DUE, price=c(price))
        lines = [
            replace(LINE, key=f"L{i}", invoice_id=f"F{i}", net=c(n), tax=c(0), void=v)
            for i, (n, v) in enumerate(zip(sizes, voids, strict=True))
        ]
        notes = [replace(CREDIT, key=f"A{i}", line_id=f"L{i}", net=c(n), tax=c(0)) for i, n in enumerate(cuts) if n]
        changes = []
        if approved is not None:
            changes.append(replace(CUT, old=c(price), new=c(approved)))
        current = price if approved is None else approved
        if pending is not None:
            changes.append(replace(CUT, key="W", old=c(current), new=c(pending), approved_on=None))
        rng.shuffle(lines)
        rng.shuffle(notes)
        rng.shuffle(changes)

        live = [i for i, v in enumerate(voids) if not v]
        credited = sum(cuts[i] for i in live)
        gap = current - sum(sizes[i] for i in live) + credited
        claimed = max(credited, current - pending if pending is not None else 0, 0)
        want = {"matched": 0} if gap == 0 else {"overbilled": -gap}
        if gap > 0:
            parts = {"underbilled": gap - min(gap, claimed), "to_justify": min(gap, claimed)}
            want = {kind: n for kind, n in parts.items() if n}
        got = {kind: int(amount.replace(".", "")) for kind, amount, _ in see(due, changes, lines, notes)}
        assert got == want
        seen |= set(got)
    assert seen == {"matched", "overbilled", "underbilled", "to_justify"}


# ---- Reading the files ---------------------------------------------------------------------------------


@pytest.fixture
def folder(tmp_path):
    return Path(shutil.copytree(FOLDER, tmp_path / "records"))


def change(folder, name, old, new, times=1):
    path = folder / f"{name}.csv"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, times), encoding="utf-8")


def refusals(folder):
    with pytest.raises(records.RecordsRefusedError) as caught:
        records.load(folder)
    return [(a.file, a.line, a.column) for a in caught.value.anomalies]


def test_the_records_load_whatever_the_column_order(folder):
    path = folder / "customers.csv"
    rows = [line.split(",") for line in path.read_text(encoding="utf-8").splitlines()]
    path.write_text("\n".join(",".join(reversed(row)) for row in rows) + "\n", encoding="utf-8")
    assert records.load(folder) == records.load(FOLDER)


@pytest.mark.parametrize(
    ("name", "old", "new", "column"),
    [
        ("obligations", "400000,XAF", "400000.50,XAF", "amount_excl_tax"),
        ("obligations", "400000,XAF", "400 000,XAF", "amount_excl_tax"),
        ("obligations", "400000,XAF", "400000,EUR", "currency"),
        ("obligations", "schedule", "someday", "trigger"),
        ("obligations", "2026-01-01", "01/01/2026", "trigger_date"),
        ("obligations", "2026-01-01", "2026-02-30", "trigger_date"),
        ("obligations", "CTR-001", "CTR-999", "contract_id"),
        ("obligations", "OBL-002", "OBL-001", "obligation_id"),
        ("obligations", "OBL-001", "=OBL", "obligation_id"),
        ("obligations", "BL-2100", "BL\x1b[31m", "proof"),
        ("obligations", "BL-2100", "x" * 241, "proof"),
        ("obligations", ",400000,", ",0,", ""),
        ("contracts", "CLI-001", "CLI-999", "customer_id"),
        ("amendments", ",approved,", ",maybe,", "status"),
        ("amendments", "approved,2026-09-16", "approved,", "approved_on"),
        ("amendments", "pending,", "pending,2026-09-21", "approved_on"),
        ("invoices", ",issued,", ",paid,", "status"),
        ("invoices", ",XAF,", ",JPY,", "currency"),
        ("invoices", ",2026-02-02,", ",,", "due_on"),
        ("invoice_lines", "FAC-001", "FAC-999", "invoice_id"),
        ("invoice_lines", "OBL-001", "OBL-999", "obligation_id"),
        ("invoice_lines", "77000", "-1", ""),
        ("credit_notes", "AVO-002,LIG", "AVO-002,LAG", "line_id"),
        ("payments", ",settled,", ",done,", "status"),
        ("payments", "CLI-001", "CLI-999", "customer_id"),
        ("payments", ",477000,0,", ",0,0,", ""),
        ("payments", ",477000,0,", ",477000,477001,", ""),
        ("payments", "FAC-001,0", "FAC-001,-1", ""),
        ("allocations", "REG-001", "REG-999", "payment_id"),
        ("allocations", "FAC-001", "FAC-999", "invoice_id"),
        ("allocations", ",477000", ",0", ""),
        ("withholdings", "FAC-039", "FAC-999", "invoice_id"),
        ("withholdings", ",200000,", ",0,", ""),
    ],
)
def test_a_bad_cell_is_named_and_nothing_is_computed(folder, name, old, new, column):
    change(folder, name, old, new)
    found = refusals(folder)
    # One mistake, one message. A wrong identifier also leaves the row that names it without a target.
    assert len(found) == (2 if column == records.COLUMNS[name][0] else 1)
    assert found[0][0] == f"{name}.csv"
    assert found[0][1] >= 2
    assert found[0][2] == column


def test_a_proof_made_of_spaces_is_no_proof(folder):
    change(folder, "obligations", "BL-2100", "   ")
    decisions = review(records.load(folder).books, CUTOFF, ZERO)
    assert sum(f.reason == "missing_proof" for d in decisions for f in d.findings) == 2


def test_every_anomaly_is_listed_at_once(folder):
    change(folder, "amendments", ",approved,", ",maybe,")
    change(folder, "invoices", ",issued,", ",paid,", 2)
    assert sorted(file for file, _, _ in refusals(folder)) == ["amendments.csv", "invoices.csv", "invoices.csv"]


def test_files_of_the_wrong_shape_are_refused(folder, monkeypatch):
    change(folder, "contracts", "kind", "sort")
    change(folder, "invoices", "FAC-001,", "FAC-001,,")
    (folder / "customers.csv").write_bytes(b"\xff\xfe")
    (folder / "credit_notes.csv").write_text("", encoding="utf-8")
    found = refusals(folder)
    assert ("contracts.csv", 1, "") in found
    assert ("invoices.csv", 2, "") in found
    assert ("customers.csv", 0, "") in found
    assert ("credit_notes.csv", 1, "") in found
    monkeypatch.setattr(records, "MAX_ROWS", 3)
    assert ("amendments.csv", 5, "") not in refusals(FOLDER)
    assert ("invoices.csv", 5, "") in refusals(FOLDER)
    monkeypatch.setattr(records, "MAX_BYTES", 10)
    assert {line for _, line, _ in refusals(FOLDER)} == {0}


def test_missing_and_linked_files_are_refused(folder):
    (folder / "invoices.csv").unlink()
    (folder / "customers.csv").unlink()
    (folder / "customers.csv").symlink_to(FOLDER / "customers.csv")
    assert refusals(folder) == [("customers.csv", 0, ""), ("invoices.csv", 0, "")]


# ---- The command ---------------------------------------------------------------------------------------


def test_the_command_prints_the_findings_in_french_and_writes_nothing(folder, capsys):
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    assert command.main([str(folder), "--date", "2026-11-30"]) == 0
    out = capsys.readouterr().out
    assert "À facturer : 4 (8 000,00 EUR · 6 000 000 XAF)" in out
    assert "À justifier : 2 (800 000 XAF)" in out
    assert "Facturé en trop : 1 (1 600 000 XAF)" in out
    assert "À instruire, sans montant : 2\n" in out
    assert "Rien à signaler : 43." in out
    assert "Factures en retard que vous pouvez relancer : 3 (7 000,00 EUR · 2 816 000 XAF)" in out
    assert "Factures en retard à NE PAS relancer pour l'instant : 6 (6 401 000 XAF)" in out
    assert "Argent reçu, à rattacher : 4 (3 454 000 XAF)" in out
    assert "Factures réglées ou pas encore échues : 39." in out
    assert "Rien n'est envoyé." in out
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == before


def test_every_reason_has_a_sentence():
    source = Path(command.__file__).with_name("billing.py").read_text(encoding="utf-8")
    assert all(f'"{reason}"' in source for reason in command.REASONS)
    kinds = {
        f.reason
        for d in review(records.load(FOLDER).books, CUTOFF, ZERO)
        for f in d.findings
        if f.kind in command.TITLES
    }
    assert kinds <= set(command.REASONS)


def test_a_refusal_names_the_place_but_never_the_value(folder, capsys):
    change(folder, "invoice_lines", "77000", "SECRET-VALUE")
    (folder / "amendments.csv").unlink()
    assert command.main([str(folder), "--date", "2026-11-30"]) == 1
    shown = capsys.readouterr()
    assert not shown.out
    assert "invoice_lines.csv · ligne 2 · tax" in shown.err
    assert "amendments.csv : attendu" in shown.err
    assert "SECRET" not in shown.err
    assert str(folder) not in shown.err


def test_a_wrong_date_is_a_wrong_command(capsys):
    with pytest.raises(SystemExit) as caught:
        command.main([str(FOLDER), "--date", "hier"])
    assert caught.value.code == 2
    assert "date attendue" in capsys.readouterr().err
