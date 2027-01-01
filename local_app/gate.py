"""One folder, followed: recognise, have the columns confirmed, control, and start again when a file changes."""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any

from onboarding import convert, ledgers
from onboarding.convert import UnreadableError
from onboarding.reading import HEADER_WITHIN, Problem
from onboarding.tables import NAMES, NEEDED, OPTIONAL, ROLES, Table, choose, files, heading, survey
from rrg_workspace.__main__ import shown
from rrg_workspace.money import SUPPORTED_CURRENCIES, Money

from .findings import Result, as_csv, causes, examine, headline
from .settings import FolderChoices, Settings

MAX_FILES = 200
MAX_PROBLEMS = 200
EXAMPLE = Path(__file__).resolve().parents[1] / "scenarios" / "douala" / "exports"
EXAMPLE_DAY = date(2026, 11, 30)
CLOSED = (
    "Un fichier ou le dossier est fermé à Gate. Fermez-le dans Excel, ou autorisez l'accès au dossier dans les "
    "réglages de l'ordinateur. Gate réessaie tout seul."
)
GONE = "Le dossier n'est plus accessible. Gate réessaie tout seul."
ORDERS = (None, convert.DAY_FIRST, convert.MONTH_FIRST)


class RefusedError(ValueError):
    """What the person asked cannot be done. The message is for them."""


def _today() -> date:
    return date.today()  # noqa: DTZ011 - the client's own calendar day


class Gate:
    """`view` is replaced as a whole, so a page never sees half a result."""

    def __init__(self, settings: Settings, today: Callable[[], date] = _today) -> None:
        self.settings, self.today = settings, today
        self.example = False
        self.example_choices = FolderChoices()
        self.work = threading.RLock()
        self.wake = threading.Event()
        self.version, self.busy = 1, False
        self.view: dict[str, Any] = {"etape": "vide"}
        self.tables: list[Table] = []
        self.result: Result | None = None
        self.refused: list[Problem] = []  # why the three tables could not be told apart
        self.last: frozenset[tuple[str, str, str]] | None = None  # what the last reading with these choices found
        self.new: frozenset[tuple[str, str, str]] = frozenset()
        self.gone = 0
        self.seen: object = None  # the folder at the last look
        self.done: object = None  # the folder and the choices of the view
        self.asked = True  # a person waits for an answer: do not wait for a second look

    # -- what the page reads

    def state(self, known: int | None) -> dict[str, Any]:
        brief = {"version": self.version, "occupe": self.busy}
        return brief if known == self.version else {**brief, **self.view}

    def listing(self) -> str:
        with self.work:
            if self.result is None:
                raise RefusedError("aucun résultat à enregistrer")
            return as_csv(self.result)

    # -- what the page asks

    @property
    def folder(self) -> Path | None:
        if self.example:
            return EXAMPLE
        return Path(self.settings.folder) if self.settings.folder else None

    @property
    def choices(self) -> FolderChoices:
        return self.example_choices if self.example else self.settings.choices

    @contextmanager
    def _change(self, *, same_choices: bool = False) -> Iterator[None]:
        """Ends with the worker awake. New choices give other findings: they are not news from the files."""
        with self.work:
            yield
            if not same_choices:
                self.last = None
            if not self.example:
                self.settings.save()
            self.asked = self.busy = True
            self.version += 1
        self.wake.set()

    def open_folder(self, raw: str) -> None:
        folder = Path(raw.strip().strip('"')).expanduser()
        if not raw.strip() or not folder.is_absolute() or not folder.is_dir():
            raise RefusedError("ce dossier n'existe pas ; choisissez-le avec la fenêtre de l'ordinateur")
        with self._change():
            self.example = False
            self.settings.folder = str(folder.resolve())
            self.settings.folders.setdefault(self.settings.folder, FolderChoices())
            self._forget()

    def open_example(self) -> None:
        with self._change():
            self.example = True
            self.example_choices = FolderChoices(day=EXAMPLE_DAY.isoformat())
            self._forget()

    def close_folder(self) -> None:
        with self._change():
            if not self.example:
                self.settings.folder = None
            self.example = False
            self._forget()

    def _forget(self) -> None:
        self.result, self.tables, self.refused = None, [], []
        self.new, self.gone, self.done, self.seen = frozenset(), 0, None, None
        self.view = {"etape": "vide"}  # nothing of the folder that was left stays on screen

    def read_again(self) -> None:
        with self._change(same_choices=True):
            self.done = None

    def confirm(self, given: dict[str, dict[str, str]]) -> None:
        """`given`: role -> column -> position of its header in the table shown for this role."""
        with self._change():
            columns = {**self.choices.columns, **{role: self._columns(role, picks) for role, picks in given.items()}}
            problems: list[Problem] = []
            used = choose(survey(self._path(), columns), problems)
            self.choices.columns = columns
            self.choices.confirmed = {} if problems else _fingerprint(used, columns)

    def _columns(self, role: str, picks: dict[str, str]) -> dict[str, str]:
        if role not in NEEDED:
            raise RefusedError("tableau inconnu")
        table = self._shown(role)
        if table is None:
            raise RefusedError("ce tableau n'est plus là ; relisez le dossier")
        header = _header(table, role)[1]
        wanted: dict[int, str] = {}
        for column, position in picks.items():
            if column not in {**NEEDED[role], **OPTIONAL[role]}:
                raise RefusedError("colonne inconnue")
            if position == "":
                continue
            if not position.isdecimal() or int(position) >= len(header) or not heading(header[int(position)]):
                raise RefusedError("colonne inconnue")
            if int(position) in wanted:
                raise RefusedError(f"« {header[int(position)].strip()} » est choisie deux fois")
            wanted[int(position)] = column
        chosen: dict[str, str] = {}
        for at, cell in enumerate(header):
            name = heading(cell)
            if name in chosen and chosen[name] != wanted.get(at, ""):
                raise RefusedError(f"deux colonnes s'appellent « {cell.strip()} » ; renommez-en une dans votre fichier")
            if name:
                chosen[name] = wanted.get(at, "")
        return {name: column for name, column in chosen.items() if NAMES[role].get(name, "") != column}

    def set_up(self, day: str, order: str | None, delay: str, limits: dict[str, str]) -> None:
        if order not in ORDERS:
            raise RefusedError("ordre des dates inconnu")
        if not delay.isdecimal() or len(delay) > 3:
            raise RefusedError("le délai pour facturer est un nombre de jours, de 0 à 999")
        try:
            chosen_day = date.fromisoformat(day).isoformat() if day else None
        except ValueError as exc:
            raise RefusedError("date du contrôle illisible") from exc
        kept = {}
        for code, raw in limits.items():
            if code not in SUPPORTED_CURRENCIES:
                raise RefusedError("devise inconnue")
            if raw.strip():
                try:
                    limit = ledgers.money(raw, code)
                except UnreadableError as exc:
                    raise RefusedError(f"seuil en {code} : {exc}") from exc
                if limit.amount < 0:
                    raise RefusedError(f"seuil en {code} : écrivez un montant positif")
                kept[code] = limit.to_wire()["amount"]
        with self._change():
            choices = self.choices
            choices.day, choices.order, choices.delay, choices.limits = chosen_day, order, int(delay), kept

    # -- the worker

    def _path(self) -> Path:
        folder = self.folder
        if folder is None:
            raise RefusedError("choisissez d'abord un dossier")
        return folder

    def look(self) -> None:
        """One look at the folder. A change is used only once the files have stayed the same for two looks."""
        with self.work:
            try:
                self._look()
            except OSError as exc:
                self.done = None  # tried again at each look: closing the file is enough
                closed = isinstance(exc, PermissionError)
                self._show({"etape": "erreur", "message": CLOSED if closed else GONE})
            except Exception as exc:
                # The message of an unknown error can hold a path or a value: only its kind is shown.
                self._show({"etape": "erreur", "message": f"Erreur inattendue ({type(exc).__name__})."})
            self.asked = False

    def _look(self) -> None:
        folder = self.folder
        if folder is None:
            self._show({"etape": "vide", "recents": list(self.settings.folders)[-5:]})
            return
        paths = files(folder)
        if len(paths) > MAX_FILES:
            text = f"Ce dossier contient {len(paths)} tableaux. Mettez les trois vôtres dans un dossier à part."
            self._show({"etape": "erreur", "message": text})
            return
        here = tuple((path.name, stat.st_size, stat.st_mtime_ns) for path in paths for stat in (path.stat(),))
        choices = self.choices
        now = (here, repr((choices.columns, choices.confirmed, choices.order, choices.delay)), self._day())
        stable, self.seen = here == self.seen, here
        if not self.asked and (now == self.done or not stable):
            return
        if now != self.done:
            self.done, self.busy = now, True
            self._control(folder, choices)
        # A threshold changes what is shown, not what was found: nothing is read again for it.
        self._show(self._project(choices))

    def _day(self) -> date:
        return date.fromisoformat(self.choices.day) if self.choices.day else self.today()

    def _control(self, folder: Path, choices: FolderChoices) -> None:
        self.result, self.refused = None, []
        self.tables = survey(folder, choices.columns)
        used = choose(self.tables, self.refused)
        if self.refused or not (self.example or choices.confirmed == _fingerprint(used, choices.columns)):
            return
        read = ledgers.read(folder, self._day(), choices.order, choices.delay, choices.columns)
        self.result = examine(read, self._day())
        if read.records is None:
            return  # nothing was controlled: nothing has gone
        found = frozenset(entry.identity for entry in self.result.entries)
        self.new = found - self.last if self.last is not None else frozenset()
        self.gone = len(self.last - found) if self.last is not None else 0
        self.last = found

    def _show(self, view: dict[str, Any]) -> None:
        if self.busy or view != self.view:
            self.view, self.busy = view, False
            self.version += 1

    # -- the view

    def _shown(self, role: str) -> Table | None:
        """The table that has this role, or the one that could."""
        fit = [table for table in self.tables if role in table.roles]
        free = [table for table in self.tables if table.first and not table.roles]
        near = [
            t for t in free if t.looks_like(role) or len(list(filter(None, _header(t, role)[1]))) >= len(NEEDED[role])
        ]
        return fit[0] if fit else min(near, key=lambda table: len(table.lacks[role]), default=None)

    def _project(self, choices: FolderChoices) -> dict[str, Any]:
        folder = self._path()
        view: dict[str, Any] = {
            "dossier": {"nom": folder.name, "chemin": "" if self.example else str(folder), "exemple": self.example},
            "date": self._day().isoformat(),
            "tableaux": [self._table(role, choices) for role in ROLES],
            "refus": [_problem(problem) for problem in self.refused],
            "reglages": {
                "date": choices.day or "",
                "ordre": choices.order or "",
                "delai": str(choices.delay),
                "seuils": choices.limits,
                "devises": self._currencies(choices),
            },
        }
        if self.result is None:
            return {"etape": "tableaux", **view}
        read = self.result.ledgers
        view["a_corriger"] = [_problem(problem) for problem in read.problems[:MAX_PROBLEMS]]
        view["nombre_a_corriger"] = len(read.problems)
        if read.records is None:
            return {"etape": "bloque", "pourquoi": read.stop, **view}
        limits = {code: Money.from_text(text, code) for code, text in choices.limits.items()}
        return {
            "etape": "resultat",
            **view,
            "chiffres": headline(self.result.entries),
            "causes": causes(self.result.entries, limits, self.new),
            "verifies": self.result.checked,
            "nouveaux": len(self.new),
            "partis": self.gone,
            "notes": read.notes,
            "repartitions": [
                {
                    "place": split.place,
                    "client": split.customer,
                    "parts": [[invoice, shown(amount)] for invoice, amount in split.parts],
                    "reste": shown(split.left),
                }
                for split in read.splits
            ],
            "partiel": _partial(read.aside),
        }

    def _currencies(self, choices: FolderChoices) -> list[str]:
        records = self.result.ledgers.records if self.result else None
        found = {due.price.currency for due in records.books.obligations} if records else set()
        found |= {payment.gross.currency for payment in records.cash.payments} if records else set()
        return sorted(found | set(choices.limits))

    def _table(self, role: str, choices: FolderChoices) -> dict[str, Any]:
        table = self._shown(role)
        needs = [
            {"colonne": column, "libelle": labels[0], "obligatoire": column in NEEDED[role]}
            for columns in (NEEDED, OPTIONAL)
            for column, labels in columns[role].items()
        ]
        shown_as = {"role": role, "titre": ROLES[role].capitalize(), "besoins": needs}
        if table is None:
            return {**shown_as, "place": "", "reconnu": False, "entetes": [], "choix": {}}
        at, header = _header(table, role)
        names = {**NAMES[role], **choices.columns.get(role, {})}
        below = [cells for _, cells in table.first[at + 1 : at + 4]]
        return {
            **shown_as,
            "place": table.place,
            "reconnu": role in table.roles,
            "entetes": [
                {"position": str(i), "titre": " ".join(cell.split()), "exemples": [c[i] for c in below if i < len(c)]}
                for i, cell in enumerate(header)
                if heading(cell)
            ],
            "choix": {names[heading(cell)]: str(i) for i, cell in enumerate(header) if names.get(heading(cell))},
        }


def _header(table: Table, role: str) -> tuple[int, list[str]]:
    """Where the header is, as far as one can tell: the line with the most known names, else the widest."""
    lines = table.first[:HEADER_WITHIN]
    at = table.nearest[role]
    if len(table.lacks.get(role, ())) == len(NEEDED[role]):
        at = max(range(len(lines)), key=lambda i: (sum(bool(cell.strip()) for cell in lines[i][1]), -i))
    return at, lines[at][1]


def _fingerprint(used: dict[str, Table], columns: dict[str, dict[str, str]]) -> dict[str, list[Any]]:
    """What the person confirmed: which table, and which header for which need."""
    found: dict[str, list[Any]] = {}
    for role, table in used.items():
        names = {**NAMES[role], **columns.get(role, {})}
        pairs = [[name, names[name]] for name in map(heading, _header(table, role)[1]) if names.get(name)]
        found[role] = [table.place, pairs]
    return found


def _problem(problem: Problem) -> dict[str, Any]:
    text = problem.text.replace("ajoutez --dates jma ou mja", "choisissez l'ordre des dates dans les réglages")
    return {"place": problem.file, "ligne": problem.line, "colonne": problem.column, "texte": text}


def _partial(aside: ledgers.Aside | None) -> dict[str, Any] | None:
    if aside is None:
        return None
    return {**asdict(aside), "amounts": [shown(amount) for amount in aside.amounts], "used": list(aside.used.items())}
