"""Three hand-kept tables, read without guessing. The rules are in docs/onboarding-ledgers.md."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path
from typing import TypeVar

from rrg_workspace.billing import Amendment, Books, Credit, InvoiceLine, Obligation, Trigger
from rrg_workspace.cash import Allocation, CashBooks, Certificate, Invoice, Payment, Status
from rrg_workspace.money import MINOR_UNITS, Money
from rrg_workspace.records import Records

from . import convert
from .aside import CREDIT_NOTE, Links, Numbers, folded
from .catalogue import plain
from .convert import UnreadableError
from .reading import Problem
from .tables import (
    AFTER_ISSUE,
    CONTRACTS,
    INVOICES,
    KNOWN,
    NEEDED,
    OPTIONAL,
    RECEIPTS,
    Chosen,
    Row,
    find_tables,
)

DATES = {CONTRACTS: ("due",), INVOICES: ("date", "due", "period"), RECEIPTS: ("date", "certificate")}
TRIGGERS: dict[str, Trigger] = {
    **dict.fromkeys(("adate", "date", "alecheance", "echeance"), "schedule"),
    **dict.fromkeys(("alalivraison", "livraison"), "delivery"),
    **dict.fromkeys(("aletape", "etape", "alareception", "reception"), "milestone"),
}
STATUSES: dict[str, Status] = {
    **dict.fromkeys(("", "recu", "ok"), "settled"),
    **dict.fromkeys(("encours", "enattente"), "pending"),
    **dict.fromkeys(("rejete", "impaye", "retourne"), "reversed"),
}
MOBILE = {"mobile", "mobilemoney", "momo", "om", "orangemoney", "mpesa"}
_PRICE = re.compile(r"\s*nouveau prix\s+([0-9][0-9 .,\u00a0\u202f]*?)\s*\(([^()]*)\)\s*", re.IGNORECASE)
_REPLACES = re.compile(r"\s*remplace\s+\S+\s*", re.IGNORECASE)
_THOUSANDS = re.compile(r"-?[0-9]{1,3}([.,])[0-9]{3}(\1[0-9]{3})*")


T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class Split:
    place: str
    customer: str
    parts: tuple[tuple[str, Money], ...]
    left: Money


@dataclass(slots=True)
class Aside:
    """What a partial control leaves out, and how much that is."""

    out: list[str] = field(default_factory=list)  # customers taken out of the control
    unknown: list[str] = field(default_factory=list)  # those of them that no contract names
    suspended: list[str] = field(default_factory=list)  # customers in the control that nobody may remind
    everyone: bool = False  # a receipt could come from anyone
    used: dict[str, tuple[int, int]] = field(default_factory=dict)  # table -> lines used, lines read
    amounts: list[Money] = field(default_factory=list)  # contract lines taken out that could be read
    unpriced: int = 0  # contract lines taken out whose amount could not


@dataclass(slots=True)
class Ledgers:
    problems: list[Problem] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    splits: list[Split] = field(default_factory=list)
    records: Records | None = None  # None when nothing can be controlled
    aside: Aside | None = None  # None when every line was used
    sources: dict[str, str] = field(default_factory=dict)  # record -> the table and line it comes from
    stop: str = ""  # why nothing can be controlled, when the problems alone do not say it


class _BadCellError(ValueError):
    def __init__(self, column: str, text: str) -> None:
        self.column, self.text = column, text
        super().__init__(text)


# ---- Cells ---------------------------------------------------------------------------------------------


def currency(raw: str) -> str:
    code = raw.strip().upper()
    if code in MINOR_UNITS:
        return code
    if plain(raw) in ("€", "euro", "euros"):
        return "EUR"
    if plain(raw) in ("fcfa", "cfa", "f"):
        raise UnreadableError("FCFA désigne deux monnaies ; écrivez XAF (Afrique centrale) ou XOF (Afrique de l'Ouest)")
    raise UnreadableError("devise non reconnue ; choisissez : " + ", ".join(MINOR_UNITS))


def money(raw: str, code: str) -> Money:
    text = raw.strip()
    if MINOR_UNITS[code] == 0:
        if _THOUSANDS.fullmatch(text):  # no cents in this currency: the mark can only group thousands
            text = re.sub("[.,]", "", text)
        text = re.sub(r"[.,]0{1,2}$", "", convert.amount(text))
    else:
        text = convert.amount(text)
    if len(text.partition(".")[2].rstrip("0")) > MINOR_UNITS[code]:
        raise UnreadableError(
            f"trop de décimales pour {code} ; Excel affiche un arrondi : utilisez la fonction ARRONDI"
        )
    try:
        return Money.from_text(re.sub(r"^(-?)0+(?=[0-9])", r"\1", text), code)
    except ValueError as exc:
        raise UnreadableError(f"montant impossible en {code}") from exc


class _Reader:
    """Turns cells into values, and collects every mistake instead of stopping at the first."""

    def __init__(self, out: Ledgers, orders: dict[str, str | None]) -> None:
        self.out, self.orders = out, orders
        self.wrong: list[Row] = []

    def cell(self, row: Row, column: str, read: Callable[[str], T]) -> T:
        if not row[column]:
            raise _BadCellError(column, "case vide ; remplissez-la")
        try:
            return read(row[column])
        except UnreadableError as exc:
            raise _BadCellError(column, str(exc)) from exc

    def day(self, row: Row, column: str) -> date:
        def read(raw: str) -> date:
            text = convert.iso_date(raw, self.orders[row.file])
            try:
                return date.fromisoformat(text)
            except ValueError as exc:
                raise UnreadableError("cette date n'existe pas") from exc

        return self.cell(row, column, read)

    def money(self, row: Row, column: str) -> Money:
        code = self.cell(row, "currency", currency)
        return self.cell(row, column, lambda raw: money(raw, code))

    def blank_money(self, row: Row, column: str, like: Money) -> Money:
        return self.money(row, column) if row[column] else Money.from_text("0", like.currency)

    def each(self, rows: Iterable[Row], build: Callable[[Row], None]) -> None:
        for row in rows:
            try:
                if row.broken:
                    raise _BadCellError(*next(iter(row.broken.items())))
                build(row)
            except _BadCellError as exc:
                self.report(row, exc.column, exc.text)
            except ValueError:
                self.report(row, "", "montant impossible sur cette ligne : vérifiez les signes et les zéros")

    def report(self, row: Row, column: str, text: str) -> None:
        self.wrong.append(row)
        label = {**NEEDED[row.file], **OPTIONAL[row.file]}.get(column, ("",))[0]
        self.out.problems.append(Problem(row.place, row.line, label, row[column] if column else "", text))


# ---- The books -----------------------------------------------------------------------------------------


class _Desk:
    """Builds the records from the rows, in the order the links need: contracts, invoices, credits, receipts."""

    def __init__(self, out: Ledgers, read: _Reader, cutoff: date, delay: int) -> None:
        self.out, self.read, self.cutoff, self.delay = out, read, cutoff, delay
        self.names: dict[str, str] = {}  # customer key -> name as first written
        self.ids: dict[str, str] = {}  # plain name -> customer key
        self.dues: dict[str, list[Obligation]] = defaultdict(list)  # contract -> amounts to invoice
        self.amendments: list[Amendment] = []
        self.invoices: dict[str, Invoice] = {}  # folded number -> invoice
        self.numbers = Numbers(())  # filled once every invoice is known
        self.lines: dict[str, list[InvoiceLine]] = defaultdict(list)
        self.credits: list[Credit] = []
        self.payments: list[Payment] = []
        self.allocations: list[Allocation] = []
        self.certificates: list[Certificate] = []
        self.remarks: dict[str, str] = {}
        self.seen: dict[tuple[str, ...], int] = {}
        self.unread: dict[str, list[int]] = defaultdict(list)
        self.nearest = 0
        self.single = 0

    def customer(self, row: Row) -> str:
        name = " ".join(self.read.cell(row, "customer", str).split())
        if not name.isprintable():
            raise _BadCellError("customer", "caractère illisible")
        key = self.ids.setdefault(plain(name), f"CLI-{len(self.ids) + 1:03d}")
        self.names.setdefault(key, name)
        return key

    def number(self, row: Row, column: str) -> str:
        text = self.read.cell(row, column, str)
        if not text.isprintable():
            raise _BadCellError(column, "caractère illisible")
        return text

    def pasted(self, row: Row, *parts: object) -> bool:
        """True when the same content was already read on another line of the same file."""
        key = (row.file, *(str(part) for part in parts))
        if key not in self.seen:
            self.seen[key] = row.line
            return False
        self.out.notes.append(f"{row.place} : ligne {row.line} identique à la ligne {self.seen[key]}")
        return True

    # -- contracts

    def contract(self, row: Row) -> None:
        name, customer = self.number(row, "contract"), self.customer(row)
        trigger = TRIGGERS.get(re.sub("['\u2019]", "", plain(row["trigger"])))
        if trigger is None:
            raise _BadCellError("trigger", "écrivez : à date, à la livraison ou à l'étape")
        due, price = self.read.day(row, "due"), self.read.money(row, "net")
        if self.pasted(row, folded(name), customer, trigger, due, row["proof"], price, row["note"]):
            return
        dues = self.dues[folded(name)]
        if dues and dues[0].customer_id != customer:
            raise _BadCellError("customer", "ce contrat a déjà un autre client")
        same_day = sum(o.trigger_date == due for o in dues)
        key = f"{name} du {due:%d/%m/%Y}" + (f" ({same_day + 1})" if same_day else "")
        late = due + timedelta(days=self.delay)
        obligation = Obligation(key, customer, trigger, due, row["proof"], price, late)
        self.contract_note(row, obligation)
        self.out.sources[key] = f"{row.place} ligne {row.line}"
        dues.append(obligation)

    def contract_note(self, row: Row, due: Obligation) -> None:
        note = row["note"]
        if not note:
            return
        hit = _PRICE.fullmatch(note)
        if hit is None:
            if "prix" in plain(note) or "remise" in plain(note):
                raise _BadCellError("note", "écrivez : nouveau prix 5600000 (OK direction) ou (à valider)")
            self.unread[row.place].append(row.line)
            return
        state = plain(hit[2])
        if state.startswith(("ok", "accord", "approuv", "valide")):
            approved = due.trigger_date
        elif state in ("avalider", "enattente"):
            approved = None
        else:
            raise _BadCellError("note", "entre parenthèses, écrivez OK ou à valider")
        try:
            price = money(hit[1], due.price.currency)
        except UnreadableError as exc:
            raise _BadCellError("note", str(exc)) from exc
        self.amendments.append(Amendment(f"{due.key}, avenant", due.key, due.price, price, due.trigger_date, approved))

    # -- invoices

    def invoice(self, row: Row) -> None:
        if CREDIT_NOTE.fullmatch(row["note"]):
            raise _BadCellError("net", "un avoir s'écrit avec des montants négatifs")
        name, customer = self.number(row, "invoice"), self.customer(row)
        issued, note = self.read.day(row, "date"), row["note"]
        net, tax = self.read.money(row, "net"), self.read.money(row, "tax")
        if row["due"].startswith(AFTER_ISSUE):
            due = issued + timedelta(days=int(row["due"][1:]))
        else:
            due = self.read.day(row, "due")
        contract = folded(self.number(row, "contract"))
        void = plain(note) in ("annulee", "annule")
        if self.pasted(row, folded(name), customer, issued, net, tax, due, contract, row["period"], note):
            return
        if not self.dues.get(contract):
            raise _BadCellError("contract", "ce contrat n'est pas dans vos contrats")
        if note and not void and not _REPLACES.fullmatch(note):
            if any(word in plain(note) for word in ("annul", "avoir", "remise")):
                raise _BadCellError("note", "écrivez : annulée, ou avoir sur FAC-028 avec des montants négatifs")
            self.unread[row.place].append(row.line)
        head = Invoice(name, customer, issued, due, net.currency, void)
        if self.invoices.setdefault(folded(name), head) != head:
            raise _BadCellError(
                "invoice", "ce numéro existe déjà avec une autre date, un autre client ou un autre état"
            )
        lines = self.lines[folded(name)]
        key = f"{name}, ligne {len(lines) + 1}"
        self.out.sources[key] = f"{row.place} ligne {row.line}"
        lines.append(InvoiceLine(key, name, customer, self.target(row, contract, issued), net, tax, issued, void))

    def target(self, row: Row, contract: str, issued: date) -> str:
        """Which amount of the contract this line bills."""
        dues = self.dues[contract]
        if len(dues) == 1:
            return dues[0].key
        if row["period"]:
            found = [o for o in dues if o.trigger_date == self.read.day(row, "period")]
        else:
            last = max(
                (o.trigger_date for o in dues if o.trigger_date <= issued), default=min(o.trigger_date for o in dues)
            )
            found = [o for o in dues if o.trigger_date == last]
            self.nearest += 1
        if len(found) != 1:
            raise _BadCellError("period", "aucune échéance du contrat à cette date, ou plusieurs")
        return found[0].key

    def check_periods(self, rows: list[Row]) -> None:
        """Two invoices on one amount while an earlier one has none: the nearest date is not proof enough."""
        billed = Counter(line.obligation_id for lines in self.lines.values() for line in lines if not line.void)
        for row in rows:
            lines = self.lines.get(folded(row["invoice"]), [])
            dues = self.dues.get(folded(row["contract"]), [])
            if row["period"] or len(dues) < 2 or not lines or lines[0].void:
                continue
            mine = next((o for o in dues if o.key in {line.obligation_id for line in lines}), None)
            if (
                mine
                and billed[mine.key] > 1
                and any(o.trigger_date < mine.trigger_date and not billed[o.key] for o in dues)
            ):
                self.read.report(
                    row, "period", "ajoutez la colonne Période avec l'échéance du contrat que cette facture couvre"
                )

    def credit(self, row: Row) -> None:
        name, hit = self.number(row, "invoice"), CREDIT_NOTE.fullmatch(row["note"])
        issued, net, tax = self.read.day(row, "date"), self.read.money(row, "net"), self.read.money(row, "tax")
        if hit is None:
            raise _BadCellError("note", "montant négatif : écrivez avoir sur, puis le numéro de la facture")
        lines = self.lines.get(folded(hit[1]), [])
        if len(lines) != 1:
            raise _BadCellError("note", "cette facture n'existe pas, ou elle a plusieurs lignes")
        if lines[0].customer_id != self.customer(row):
            raise _BadCellError("customer", "l'avoir et la facture n'ont pas le même client")
        if self.pasted(row, folded(name), issued, net, tax, row["note"]):
            return
        if any(c.key == name for c in self.credits) or folded(name) in self.invoices:
            raise _BadCellError("invoice", "ce numéro existe déjà")
        self.out.sources[name] = f"{row.place} ligne {row.line}"
        self.credits.append(Credit(name, lines[0].key, net.negated(), tax.negated(), issued))

    # -- receipts

    def open_amounts(self) -> dict[str, Money]:
        left = {}
        for key, invoice in self.invoices.items():
            amount = Money.from_text("0", invoice.currency)
            for line in self.lines[key]:
                amount = amount.add(line.net).add(line.tax)
                for credit in self.credits:
                    if credit.line_id == line.key and credit.issued_on <= self.cutoff:
                        amount = amount.subtract(credit.net).subtract(credit.tax)
            left[key] = amount
        return left

    def receipt(self, row: Row, left: dict[str, Money]) -> None:
        customer, paid_on = self.customer(row), self.read.day(row, "date")
        status = STATUSES.get(plain(row["status"]))
        if status is None:
            raise _BadCellError("status", "écrivez : en cours, rejeté, ou laissez vide si l'argent est reçu")
        net = self.read.money(row, "amount")
        if net.amount < 0:
            raise _BadCellError("amount", "un remboursement n'est pas encore pris en charge")
        if plain(self.number(row, "mode")) in MOBILE and not row["fee"]:
            raise _BadCellError("fee", "paiement mobile : indiquez les frais, ou 0 s'il n'y en a pas")
        fee, withheld = self.read.blank_money(row, "fee", net), self.read.blank_money(row, "withheld", net)
        key = f"{row.place} ligne {row.line}"
        payment = Payment(key, customer, paid_on, net.add(fee), fee, status, withheld)
        named = self.numbers.cited(row["label"])
        if withheld.amount and len(named) != 1:
            raise _BadCellError("withheld", "le libellé doit citer la seule facture concernée par cette retenue")
        if row["certificate"]:
            if not withheld.amount:
                raise _BadCellError("withheld", "une attestation demande le montant de la retenue")
            received = self.read.day(row, "certificate")
            self.certificates.append(
                Certificate(f"{key}, attestation", self.invoices[named[0]].key, withheld, received)
            )
        self.payments.append(payment)
        self.pasted(row, customer, paid_on, net, row["label"], status)
        self.link(row, payment, named, left)

    def link(self, row: Row, payment: Payment, named: list[str], left: dict[str, Money]) -> None:
        counts = payment.status == "settled"  # read by date: one after the cutoff can only affect later ones
        plan = self.plan(payment, named, left)
        for number, (key, amount) in enumerate(plan, start=1):
            invoice = self.invoices[key]
            self.allocations.append(Allocation(f"{payment.key}, part {number}", payment.key, invoice.key, amount))
            if counts and invoice.customer_id == payment.customer_id and amount.currency == left[key].currency:
                left[key] = left[key].subtract(amount)
        if counts and payment.withheld.amount and left[named[0]].currency == payment.withheld.currency:
            left[named[0]] = left[named[0]].subtract(payment.withheld)
        self.single += len(plan) == 1
        if len(plan) > 1:
            rest = payment.gross
            for _, amount in plan:
                rest = rest.subtract(amount)
            parts = tuple((self.invoices[key].key, amount) for key, amount in plan)
            self.out.splits.append(Split(f"{row.place} ligne {row.line}", self.names[payment.customer_id], parts, rest))

    def plan(self, payment: Payment, named: list[str], left: dict[str, Money]) -> list[tuple[str, Money]]:
        """What the label lets us say, and nothing more."""
        gross = payment.gross
        odd = any(self.invoices[k].void or self.invoices[k].currency != gross.currency for k in named)
        if len(named) == 1 and odd:
            return [(named[0], gross)]  # the review will say why it does not count
        if len(named) > 1 and odd:
            self.remarks[payment.key] = (
                "Une des factures citées est annulée ou dans une autre monnaie. Demander la répartition."
            )
            return []
        due = [(k, left[k]) for k in named if left[k].amount > 0]
        if named and not due:
            self.remarks[payment.key] = "La facture citée était déjà réglée. Vérifier un double paiement."
            return []
        if len(due) == 1:
            key, amount = due[0]
            return [(key, gross if gross.subtract(amount).amount <= 0 else amount)]
        rest = gross
        for _, amount in due:
            rest = rest.subtract(amount)
        if rest.amount < 0:
            self.remarks[payment.key] = (
                "Plusieurs factures citées, et la somme ne les couvre pas. Demander la répartition."
            )
            return []
        return due

    def records(self) -> Records:
        books = Books(
            tuple(o for dues in self.dues.values() for o in dues),
            tuple(self.amendments),
            tuple(line for lines in self.lines.values() for line in lines),
            tuple(self.credits),
        )
        desk = CashBooks(
            tuple(self.invoices.values()), tuple(self.payments), tuple(self.allocations), tuple(self.certificates)
        )
        return Records(books, desk, self.names, self.remarks)


def _assumptions(desk: _Desk, headers: dict[str, set[str]]) -> list[str]:
    said = [f"délai pour facturer : {desk.delay} jour(s) après l'échéance ou la livraison, pour tous les contrats"]
    if desk.amendments:
        said.append("date d'accord des nouveaux prix inconnue : pris en compte dès l'échéance ou la livraison")
    if desk.nearest:
        said.append(f"{desk.nearest} facture(s) rattachée(s) à la dernière échéance avant leur date, à confirmer")
    if desk.single:
        said.append(f"{desk.single} paiement(s) rattaché(s) à la facture citée dans leur libellé")
    for file, lines in desk.unread.items():
        said.append(f"{file} : note(s) non lue(s), à relire vous-même, ligne(s) {', '.join(map(str, lines))}")
    if "status" not in headers[RECEIPTS]:
        said.append("aucune colonne Statut : chaque paiement est supposé reçu")
    if "withheld" not in headers[RECEIPTS]:
        said.append("aucune colonne Retenue : un client qui a retenu un impôt paraîtra en retard, à tort")
    return said


def _books(rows: dict[str, list[Row]], out: Ledgers, reader: _Reader, desk: _Desk) -> None:
    """Contracts, invoices, then what links them. Stops at the first step with a wrong line: the next adds noise."""
    invoices = [r for r in rows[INVOICES] if not r["net"].startswith("-")]
    reader.each(rows[CONTRACTS], desk.contract)
    if not out.problems:
        reader.each(invoices, desk.invoice)
    if not out.problems:
        desk.check_periods(invoices)
    if not out.problems:
        reader.each((r for r in rows[INVOICES] if r["net"].startswith("-")), desk.credit)


def _receipts(rows: list[Row], out: Ledgers, reader: _Reader, desk: _Desk) -> None:
    blank = sum(not (r["amount"] or r.broken) for r in rows)
    if blank:
        out.notes.append(f"{rows[0].place} : {blank} ligne(s) sans montant reçu, ignorée(s)")
    dated: list[tuple[date, int, Row]] = []
    reader.each(
        (r for r in rows if r["amount"] or r.broken), lambda r: dated.append((reader.day(r, "date"), r.line, r))
    )
    left, desk.numbers = desk.open_amounts(), Numbers(desk.invoices)
    reader.each((r for _, _, r in sorted(dated, key=lambda d: d[:2])), lambda r: desk.receipt(r, left))


@dataclass(slots=True)
class _Control:
    """Reads again without the customers of the wrong lines, until every line used is right."""

    rows: dict[str, list[Row]]
    orders: dict[str, str | None]
    cutoff: date
    delay: int
    links: Links
    away: set[str] = field(default_factory=set)
    problems: list[Problem] = field(default_factory=list)

    def gone(self, row: Row) -> bool:
        return bool(self.away) and not self.away.isdisjoint(self.links.touched(row))

    def run(self, notes: list[str]) -> Ledgers:
        while True:
            out = Ledgers(notes=list(notes))
            reader = _Reader(out, self.orders)
            desk = _Desk(out, reader, self.cutoff, self.delay)
            kept = {f: [r for r in rows if not self.gone(r)] for f, rows in self.rows.items()}
            if not kept[CONTRACTS]:
                return Ledgers(self.problems)
            _books(kept, out, reader, desk)
            if not out.problems:
                return self.close(out, reader, desk, kept)
            self.problems += out.problems
            touched = [self.links.touched(row) for row in reader.wrong]
            if not all(touched):
                return Ledgers(
                    self.problems, stop="Une de ces lignes ne mène à aucun client : elle peut fausser tout le contrôle."
                )
            self.away = self.links.spread(self.away.union(*touched))

    def close(self, out: Ledgers, reader: _Reader, desk: _Desk, kept: dict[str, list[Row]]) -> Ledgers:
        _receipts(kept[RECEIPTS], out, reader, desk)
        out.notes += _assumptions(desk, {f: set(self.rows[f][0].cells) for f in NEEDED})
        out.problems = self.problems + out.problems
        out.records = desk.records()
        if out.problems:
            out.aside = self.aside(reader.wrong, kept)
            held = desk.ids.values() if out.aside.everyone else [desk.ids[n] for n in self.held(reader.wrong)]
            out.records = replace(out.records, suspended=frozenset(held))
        return out

    def held(self, wrong: list[Row]) -> list[str]:
        """Customers in the control that a receipt left out may concern."""
        left_out = [self.links.touched(r) for r in self.rows[RECEIPTS] if self.gone(r)]
        names = set().union(*left_out, *(self.links.touched(row) for row in wrong)) - self.away
        return sorted(names, key=self.links.names.__getitem__)

    def aside(self, wrong: list[Row], kept: dict[str, list[Row]]) -> Aside:
        links, found = self.links, Aside()
        found.out = sorted(links.names[n] for n in self.away)
        found.unknown = sorted(links.names[n] for n in self.away - links.under_contract)
        found.suspended = [links.names[n] for n in self.held(wrong)]
        found.everyone = any(not links.touched(row) for row in wrong)
        for file, rows in self.rows.items():
            used = len(kept[file]) - (len(wrong) if file == RECEIPTS else 0)
            found.used[rows[0].place] = (used, len(rows))
        for row in {tuple(r.cells.items()): r for r in self.rows[CONTRACTS] if self.gone(r)}.values():
            try:
                found.amounts.append(money(row["net"], currency(row["currency"])))
            except UnreadableError:
                found.unpriced += 1
        return found


def read(folder: Path, cutoff: date, order: str | None, delay: int, chosen: Chosen = KNOWN) -> Ledgers:
    out = Ledgers()
    rows = find_tables(folder, out.problems, out.notes, chosen)
    for file, columns in DATES.items():
        for column in columns:
            if convert.swapped(r[column] for r in rows.get(file, [])):
                label = {**NEEDED[file], **OPTIONAL[file]}[column][0]
                out.problems.append(Problem(rows[file][0].place, None, label, "", convert.SWAPPED))
    if out.problems:
        return out
    orders = {f: order or convert.day_order(r[c] for r in rows[f] for c in DATES[f]) for f in NEEDED}
    return _Control(rows, orders, cutoff, delay, Links(rows)).run(out.notes)
