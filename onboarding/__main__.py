"""`python -m onboarding guide`, or `modeles|verifier|rapport|carnets DOSSIER`. See docs/onboarding.md."""

from __future__ import annotations

import argparse
import csv
import re
import shutil
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from typing import NoReturn

from engine.audit import write_report
from engine.errors import EXIT_BLOCKED, EXIT_INTERNAL, EXIT_OK, EXIT_USAGE
from engine.paths import UnsafePathError, safe_path
from engine.report import build
from rrg_workspace.__main__ import report, shown, totals

from . import convert, guided, ledgers, summary
from .catalogue import DEFAULT_POLICY, SOURCES
from .prepare import Prepared, prepare
from .reading import Problem
from .tables import RECEIPTS

FIX, PAGE, REGISTER, REPORT, KEY_TABLE = (
    "A-CORRIGER.csv",
    "RESUME.html",
    "constats.csv",
    "rapport.json",
    "correspondance.csv",
)
PREPARED = "prepare"
RESULTS = (FIX, PAGE, REGISTER, REPORT, REPORT + ".sha256", KEY_TABLE)
MAX_SHOWN = 12


class UsageError(ValueError):
    """The command itself is wrong. The message is for the client."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise UsageError(f"commande incomplète ou inconnue. Tapez : python -m onboarding --help ({message})")


def _day(text: str) -> date:
    try:
        return date.fromisoformat(convert.iso_date(text, convert.DAY_FIRST))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("date attendue, par exemple 2026-11-30 ou 30/11/2026") from exc


def _delay(text: str) -> int:
    if not re.fullmatch(r"[0-9]{1,3}", text):
        raise argparse.ArgumentTypeError("un nombre de jours, de 0 à 999")
    return int(text)


def _parser() -> _Parser:
    ap = _Parser(prog="python -m onboarding", description="Vos exports, un premier rapport.")
    sub = ap.add_subparsers(dest="commande", required=True, parser_class=_Parser)
    sub.add_parser("guide", help="être guidé pas à pas")
    sub.add_parser("modeles", help="créer les cinq fichiers à remplir").add_argument("dossier")
    for name, text in (
        ("verifier", "vérifier vos fichiers"),
        ("rapport", "vérifier, puis créer le rapport"),
        ("carnets", "contrôler trois tableaux : contrats, factures, paiements"),
    ):
        p = sub.add_parser(name, help=text)
        p.add_argument("dossier")
        p.add_argument("--date", required=True, type=_day, help="date de vos exports, par exemple 2026-11-30")
        p.add_argument("--dates", choices=(convert.DAY_FIRST, convert.MONTH_FIRST), help="ordre jour/mois de vos dates")
        if name == "carnets":
            p.add_argument("--delai", type=_delay, default=5, help="jours permis pour facturer (5 par défaut)")
            continue
        p.add_argument("--sortie", default="output/mon-rapport", help="dossier du résultat, dans output/")
    return ap


def _say(text: str = "") -> None:
    print(text)


def _templates(folder: Path, shown: str) -> int:
    if folder.exists():
        raise UsageError(f"le dossier {shown} existe déjà ; choisissez un autre nom")
    folder.mkdir(parents=True)
    for source in SOURCES:
        with (folder / source.file).open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f, delimiter=";", lineterminator="\r\n")
            writer.writerow([c.label for c in source.columns if not c.hidden])
            if source.contract == "revops_policy":
                writer.writerows(DEFAULT_POLICY)
    _say(f"Dossier {shown} créé avec cinq fichiers à remplir :")
    for source in SOURCES:
        _say(f"  {source.file}{' (facultatif)' if source.optional else ''}")
    _say("Mode d'emploi : docs/guide-vos-donnees.md")
    return EXIT_OK


def _output(arg: str) -> Path:
    out = safe_path(arg, kind="--sortie")
    root = Path.cwd().resolve() / "output"
    if root not in out.parents:
        raise UsageError("--sortie doit être un dossier dans output/, par exemple output/mon-rapport")
    if (out / PREPARED).is_symlink():
        raise UsageError("le dossier de sortie contient un lien ; choisissez-en un autre")
    return out


def _clear(out: Path) -> None:
    """Remove only what this command writes, so an old result never passes for the new one."""
    for name in RESULTS:
        (out / name).unlink(missing_ok=True)
    if (out / PREPARED).is_dir():
        shutil.rmtree(out / PREPARED)


def _show_problems(problems: list[Problem], where: str | None, title: str = "") -> None:
    """Same mistake on many lines, one message. Values stay in the file, never on screen."""
    groups = Counter((p.file, p.column, p.text) for p in problems)
    _say(title or f"{len(problems)} point(s) à corriger. Aucun rapport n'a été créé.")
    for (file, column, text), count in list(groups.items())[:MAX_SHOWN]:
        lines = [str(p.line) for p in problems if (p.file, p.column, p.text) == (file, column, text) and p.line]
        place = f", ligne(s) {', '.join(lines[:3])}{'…' if count > 3 else ''}" if lines else ""
        _say(f"  {file}{f' [{column}]' if column else ''}{place} : {text}")
    if len(groups) > MAX_SHOWN:
        _say(f"  … et {len(groups) - MAX_SHOWN} autre(s) type(s) d'erreur.")
    if where:
        _say(f"La liste complète, avec les valeurs : {where}/{FIX}")


def _check(args: argparse.Namespace, folder: Path, out: Path) -> Prepared | None:
    _clear(out)
    prepared = prepare(folder, out / PREPARED, args.date, args.dates)
    for line in (*prepared.notes, *prepared.assumptions):
        _say(f"  - {line}")
    if prepared.problems:
        shutil.rmtree(out / PREPARED)
        summary.write_problems(prepared.problems, out / FIX)
        _show_problems(prepared.problems, args.sortie)
        return None
    rows = {t.file: len(t.rows) for c, t in prepared.tables.items() if c not in ("fx_rates", "revops_policy")}
    _say("Fichiers corrects : " + ", ".join(f"{file} {n} ligne(s)" for file, n in rows.items()) + ".")
    return prepared


def _aside(found: ledgers.Ledgers, aside: ledgers.Aside) -> None:
    """What the partial control leaves out, before anything it says."""
    title = f"CONTRÔLE PARTIEL : {len(found.problems)} point(s) à corriger. Ce qu'ils touchent est mis de côté."
    _show_problems(found.problems, None, title)
    _say("Lignes utilisées : " + ", ".join(f"{file} {used} sur {n}" for file, (used, n) in aside.used.items()) + ".")
    if aside.out:
        _say(f"Clients sortis du contrôle, rien n'est dit sur eux : {len(aside.out)}")
        for name in aside.out:
            unknown = name in aside.unknown
            _say(
                f"  {name}"
                + (" (absent de contrats.csv : vérifiez l'orthographe avant de facturer)" if unknown else "")
            )
        blind = f", et {aside.unpriced} ligne(s) sans montant lisible" if aside.unpriced else ""
        _say(f"Leurs contrats, hors taxes : {len(aside.amounts)} ligne(s) lisible(s){totals(aside.amounts)}{blind}.")
    if aside.everyone:
        _say("Relances suspendues pour TOUS les clients : un paiement mis de côté peut venir de n'importe lequel.")
    elif aside.suspended:
        _say(f"Relances suspendues, paiement à corriger : {', '.join(aside.suspended)}")
    _say()


def _ledgers(args: argparse.Namespace, folder: Path) -> int:
    if not folder.is_dir():
        raise UsageError("indiquez le dossier qui contient contrats.csv, factures.csv et paiements.csv")
    found = ledgers.read(folder, args.date, args.dates, args.delai)
    if found.records is None:
        _show_problems(found.problems, None)
        if found.stop:
            _say(found.stop)
        return EXIT_BLOCKED
    if found.aside:
        _aside(found, found.aside)
    _say("Ce que Gate a lu et supposé :")
    for note in found.notes:
        _say(f"  - {note}")
    if found.splits:
        _say()
        _say(f"Répartitions proposées par Gate, À CONFIRMER : {len(found.splits)}")
    for split in found.splits:
        parts = " + ".join(f"{shown(amount)} sur {invoice}" for invoice, amount in split.parts)
        _say(f"  {RECEIPTS} ligne {split.line}  {split.customer} : {parts}. Reste {shown(split.left)}.")
    _say()
    _say(report(found.records, args.date))
    return EXIT_OK


def _run(argv: list[str]) -> int:
    args = _parser().parse_args(argv)
    if args.commande == "guide":
        return guided.guide(main)
    folder = safe_path(args.dossier, kind="dossier", must_exist=args.commande != "modeles")
    if args.commande == "modeles":
        return _templates(folder, args.dossier)
    if args.commande == "carnets":
        return _ledgers(args, folder)
    out = _output(args.sortie)
    if not folder.is_dir() or folder == out or out in folder.parents or folder in out.parents:
        raise UsageError("indiquez le dossier qui contient vos fichiers, séparé du dossier de sortie")
    prepared = _check(args, folder, out)
    if prepared is None:
        return EXIT_BLOCKED
    if args.commande == "verifier":
        _say(f"Vous pouvez lancer : python -m onboarding rapport {args.dossier} --date {args.date}")
        return EXIT_OK
    doc = build(out / PREPARED, args.date)
    if doc["status"] != "ok":
        raise RuntimeError("the engine blocked files that had just passed its own validation")
    write_report(doc, out / REPORT)
    if prepared.replaced:
        summary.write_keys(prepared, out / KEY_TABLE)
    summary.write_register(doc, prepared, out / REGISTER)
    summary.write_page(doc, prepared, args.date, out / PAGE)
    _say(f"{len(doc['findings'])} point(s) à examiner. Ouvrez : {args.sortie}/{PAGE}")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    try:
        return _run(sys.argv[1:] if argv is None else argv)
    except (UsageError, UnsafePathError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return EXIT_USAGE
    except PermissionError:
        print("Un fichier est ouvert ou protégé. Fermez-le dans Excel, puis réessayez.", file=sys.stderr)
        return EXIT_INTERNAL
    except Exception as exc:
        # The message of an unknown error can hold a path or a value: only its class is shown.
        print(f"Erreur inattendue ({type(exc).__name__}). Aucun résultat à utiliser.", file=sys.stderr)
        return EXIT_INTERNAL


if __name__ == "__main__":
    sys.exit(main())
