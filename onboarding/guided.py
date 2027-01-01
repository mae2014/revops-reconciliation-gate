"""The double-click journey: a few questions in French, for someone who never opens a terminal."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path

from engine.errors import EXIT_BLOCKED, EXIT_OK

from . import convert

FOLDER = "mes-donnees"
EXAMPLE = "output/exemple"
RESULT = "output/mon-rapport"
SAMPLE_DAY = "2026-11-30"
NO_OPEN = "ONBOARDING_NO_OPEN"  # set by automated runs, where nothing can be shown
Command = Callable[[list[str]], int]


def _say(text: str = "") -> None:
    print(text, flush=True)


def _ask(question: str, answers: tuple[str, ...]) -> str:
    while True:
        reply = input(f"{question} ").strip().casefold()
        if reply in answers:
            return reply
        _say(f"Répondez {' ou '.join(answers)}.")


def show(path: Path) -> None:
    """Open a local file or folder with the computer's own program. Failing to open is never an error."""
    if os.environ.get(NO_OPEN):
        return
    try:
        if sys.platform == "win32":
            os.startfile(path)  # noqa: S606 - the client's own file or folder
        elif sys.platform == "darwin":
            subprocess.run(["/usr/bin/open", str(path)], check=False)  # noqa: S603 - fixed program, local path
        else:
            _say(f"Ouvrez ce fichier : {path.name}")
    except OSError:
        _say(f"Ouvrez vous-même : {path.name}")


def _day() -> str:
    today = date.today()  # noqa: DTZ011 - the client's own calendar day
    while True:
        reply = input(f"Date de vos exports (Entrée = aujourd'hui, {today:%d/%m/%Y}) : ").strip()
        if not reply:
            return today.isoformat()
        try:
            return date.fromisoformat(convert.iso_date(reply, convert.DAY_FIRST)).isoformat()
        except ValueError:
            _say("Écrivez la date comme ceci : 30/11/2026.")


def _example(run: Command) -> None:
    if run(["rapport", "sample_data", "--date", SAMPLE_DAY, "--sortie", EXAMPLE]) == EXIT_OK:
        _say("Voici un exemple, avec des entreprises inventées.")
        show(Path(EXAMPLE, "RESUME.html").resolve())


def _own_files(run: Command) -> int:
    folder = Path(FOLDER)
    if not folder.exists():
        status = run(["modeles", FOLDER])
        if status != EXIT_OK:
            return status
    show(folder.resolve())
    _say()
    _say(f"Le dossier « {FOLDER} » contient vos fichiers.")
    _say("Remplissez affaires.csv, factures.csv et paiements.csv, puis enregistrez-les, en CSV ou en .xlsx.")
    input("Quand c'est fait, appuyez sur Entrée. ")
    command = ["rapport", FOLDER, "--date", _day()]
    order: list[str] = []
    while True:
        _say()
        status = run([*command, *order])
        if status == EXIT_OK:
            show(Path(RESULT, "RESUME.html").resolve())
            return status
        fix = Path(RESULT, "A-CORRIGER.csv")
        if status != EXIT_BLOCKED or not fix.is_file():
            return status
        _say()
        if not order and convert.WHICH_FIRST in fix.read_text(encoding="utf-8-sig"):
            _say("Vos dates peuvent se lire de deux façons. Par exemple 03/04/2026 :")
            reply = _ask("  1 = 3 avril (France)   2 = 4 mars (États-Unis). Votre choix ?", ("1", "2"))
            order = ["--dates", convert.DAY_FIRST if reply == "1" else convert.MONTH_FIRST]
            continue
        show(fix.resolve())
        if _ask("Corrigez vos fichiers et enregistrez. Entrée = réessayer, q = quitter.", ("", "q")) == "q":
            return status


def guide(run: Command) -> int:
    _say("Du contrat à l'encaissement")
    _say("Vos fichiers restent sur cet ordinateur. Rien n'est envoyé.")
    try:
        while True:
            _say()
            if _ask("1 = voir un exemple   2 = utiliser mes fichiers. Votre choix ?", ("1", "2")) == "2":
                return _own_files(run)
            _example(run)
    except (EOFError, KeyboardInterrupt):
        _say()
        _say("Arrêté. Vos fichiers n'ont pas été modifiés.")
        return EXIT_OK
