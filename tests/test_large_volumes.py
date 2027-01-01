"""Files cut into parts give the result of a single run: docs/onboarding.md, "Large volumes"."""

import csv
import json
import random
import shutil
import tracemalloc
from datetime import date
from pathlib import Path

import pytest

from engine import audit
from onboarding import joined, prepare
from onboarding.__main__ import FIX, KEY_TABLE, PAGE, REGISTER, REPORT, main
from tests.conftest import ROOT

OUT = Path("output/r")
DAY = "2026-11-30"
MONEY = {"kpis", "summary", "row_counts", "policy", "known_limits", "kpi_definitions"}


@pytest.fixture(autouse=True)
def here(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    shutil.copytree(ROOT / "sample_data", "client")


def limits(monkeypatch, deals, invoices, payments):
    monkeypatch.setattr(prepare, "LIMITS", dict(zip(prepare.KEYS, (deals, invoices, payments), strict=True)))


def run(code=0):
    assert main(["rapport", "client", "--date", DAY, "--sortie", str(OUT)]) == code
    return {n: (OUT / n).read_bytes() for n in (REGISTER, PAGE, REPORT, KEY_TABLE) if (OUT / n).exists()}


def rows(name):
    with Path(f"client/{name}.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def save(name, lines):
    with Path(f"client/{name}.csv").open("w", encoding="utf-8", newline="") as f:
        out = csv.DictWriter(f, lines[0], lineterminator="\n")
        out.writeheader()
        out.writerows(lines)


def same(whole, cut, parts):
    assert cut[REGISTER] == whole[REGISTER]
    note = f"<li>Fichiers volumineux : contrôle fait en {parts} parties, puis réuni</li>"
    page = cut[PAGE].decode()
    assert note in page
    page = page.replace(note, "").replace("<h2>Comment vos fichiers ont été lus</h2><ul></ul>", "")
    assert page == whole[PAGE].decode()
    a, b = json.loads(whole[REPORT]), json.loads(cut[REPORT])
    assert {k: a[k] for k in MONEY} == {k: b[k] for k in MONEY}
    assert a["data_checks"] == b["data_checks"]


@pytest.mark.parametrize("cut", [(30, 999, 999), (999, 25, 999), (999, 999, 20), (7, 40, 40)])
def test_parts_give_the_register_the_page_and_the_totals_of_one_run(monkeypatch, cut):
    whole = run()
    limits(monkeypatch, *cut)
    parts = run()
    names = sorted(p.name for p in (OUT / "prepare").iterdir())
    assert len(names) > 1
    assert names == [f"P{n:02d}" for n in range(1, len(names) + 1)]
    same(whole, parts, len(names))
    for name in names:
        for contract, most in zip(prepare.KEYS, cut, strict=True):
            with (OUT / "prepare" / name / f"{contract}.csv").open(encoding="utf-8") as f:
                assert sum(1 for _ in f) - 1 <= most


def test_shuffled_files_with_other_references_too(monkeypatch):
    rng = random.Random(7)
    names = {r["deal_id"]: f"{rng.choice('AZMK')}-{i}/é" for i, r in enumerate(rows("crm_deals"))}
    bills = {r["invoice_id"]: f"F{rng.randrange(10**9)}" for r in rows("billing_invoices")}
    for name in ("crm_deals", "billing_invoices", "bank_settlements"):
        lines = rows(name)
        rng.shuffle(lines)
        for r in lines:
            if "deal_id" in r:
                r["deal_id"] = names[r["deal_id"]]
            if r.get("invoice_id"):
                r["invoice_id"] = bills[r["invoice_id"]]
        save(name, lines)
    whole = run()
    limits(monkeypatch, 9, 999, 999)
    cut = run()
    same(whole, cut, len(list((OUT / "prepare").iterdir())))


def test_the_joined_report_is_sealed_and_names_its_parts(monkeypatch):
    limits(monkeypatch, 30, 999, 999)
    out = run()
    doc = json.loads(out[REPORT])
    assert audit.verify(out[REPORT].decode())
    keys = [(f["entity_id"], f["rule_id"]) for f in doc["findings"]]
    assert len(set(keys)) == len(keys)
    assert all(e.startswith("P0") for e, _ in keys)
    seals = {
        p.name: joined.build(p, date.fromisoformat(DAY))["audit_trail"]["report_body_sha256"]
        for p in sorted((OUT / "prepare").iterdir())
    }
    assert doc["audit_trail"]["parts"] == seals
    with (OUT / KEY_TABLE).open(encoding="utf-8-sig", newline="") as f:
        table = dict(list(csv.reader(f, delimiter=";"))[1:])
    with (OUT / REGISTER).open(encoding="utf-8-sig", newline="") as f:
        register = [r["reference"] for r in csv.DictReader(f, delimiter=";")]
    assert [table[e] for e, _ in keys] == register


def test_a_payment_without_an_invoice_always_finds_room(monkeypatch):
    extra = [{**rows("bank_settlements")[0], "settlement_id": f"X{i}", "invoice_id": ""} for i in range(40)]
    for r in extra:
        r.update(status="settled", settlement_date="2026-11-02", instructed_currency="", instructed_amount="")
    save("bank_settlements", rows("bank_settlements") + extra)
    whole = run()
    limits(monkeypatch, 999, 999, 25)
    cut = run()
    assert cut[REGISTER] == whole[REGISTER]
    for part in (OUT / "prepare").iterdir():
        with (part / "bank_settlements.csv").open(encoding="utf-8") as f:
            assert sum(1 for _ in f) - 1 <= 25


def test_a_blocked_part_gives_no_result(monkeypatch):
    limits(monkeypatch, 30, 999, 999)
    real = joined.build
    monkeypatch.setattr(
        joined, "build", lambda d, day: real(d, day) | ({"status": "blocked"} if d.name == "P02" else {})
    )
    assert run(3) == {}


def test_one_deal_too_large_for_a_run_is_refused(monkeypatch, capsys):
    limits(monkeypatch, 999, 1, 999)
    assert run(1) == {}
    assert "trop de factures ou de paiements pour une seule affaire" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("name", "column", "value", "text"),
    [
        ("billing_invoices", "deal_id", "inconnue", "référence introuvable"),
        ("bank_settlements", "settlement_id", "STL-20001", "référence déjà utilisée"),
        ("billing_invoices", "tax_amount", "-5", ""),
    ],
)
def test_one_mistake_anywhere_writes_no_result(monkeypatch, name, column, value, text):
    lines = rows(name)
    lines[-1][column] = value
    if column == "settlement_id":
        lines[-1][column] = lines[0][column]
    save(name, lines)
    limits(monkeypatch, 30, 999, 999)
    assert run(1) == {}
    with (OUT / FIX).open(encoding="utf-8-sig", newline="") as f:
        found = list(csv.reader(f, delimiter=";"))[1:]
    assert [int(r[1]) for r in found] == [len(lines) + 1]
    assert text in found[0][4]


def test_repeated_texts_are_kept_once_in_memory():
    lines = rows("billing_invoices")
    save("billing_invoices", [{**lines[0], "invoice_id": f"F{i}"} for i in range(20_000)])
    tracemalloc.start()
    table = prepare.read(Path("client/billing_invoices.csv"), prepare.SOURCES[1])
    used = tracemalloc.get_traced_memory()[0]
    tracemalloc.stop()
    assert len(table.rows) == 20_000
    assert used / 20_000 < 700  # bytes per row
