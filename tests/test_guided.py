"""The double-click journey: the questions, the retries and the two launchers."""

import os
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from onboarding import guided
from onboarding.__main__ import main
from tests.conftest import ROOT

MAC, WINDOWS = ROOT / "OUVRIR-MAC.command", ROOT / "OUVRIR-WINDOWS.bat"
FILES = {
    "affaires.csv": "HS-1;Client A;gagnée;{d};mensuel;EUR;1000,00;;;",
    "factures.csv": "F-1;HS-1;Client A;{d};{d};20/12/2026;EUR;1000,00;200,00;{s};;",
    "paiements.csv": "P-1;F-1;{d};1200,00;EUR;;reçu;;",
}


@pytest.fixture
def journey(tmp_path, monkeypatch, capsys):
    """Answer each question in turn. An answer can be an action done before pressing Enter."""
    monkeypatch.chdir(tmp_path)
    shutil.copytree(ROOT / "sample_data", tmp_path / "sample_data")
    opened: list[str] = []
    monkeypatch.setattr(guided, "show", lambda path: opened.append(path.relative_to(tmp_path).as_posix()))

    def play(*answers):
        left = iter(answers)
        asked = []

        def answer(question):
            asked.append(question)
            reply = next(left, None)
            if reply is None:
                raise EOFError
            return reply() or "" if callable(reply) else reply

        monkeypatch.setattr("builtins.input", answer)
        opened.clear()
        status = main(["guide"])
        assert next(left, None) is None, "every answer must have been asked for"
        return status, asked, capsys.readouterr().out, list(opened)

    return play


def fill(day="20/11/2026", status="payée"):
    def write():
        for name, row in FILES.items():
            path = Path("mes-donnees") / name
            header = path.read_text("utf-8-sig").splitlines()[0]
            path.write_text(f"{header}\n{row.format(d=day, s=status)}\n", encoding="utf-8")

    return write


def test_the_example_opens_and_the_choice_comes_back(journey):
    status, asked, said, opened = journey("?", "1")
    assert status == 0
    assert opened == ["output/exemple/RESUME.html"]
    assert len(asked) == 3
    assert "Répondez 1 ou 2." in said
    assert "Rien n'est envoyé" in said
    assert "Vos fichiers n'ont pas été modifiés" in said


def test_own_files_from_an_empty_folder_to_the_summary(journey):
    status, _, _, opened = journey("2", fill(), "30/11/2026")
    assert status == 0
    assert opened == ["mes-donnees", "output/mon-rapport/RESUME.html"]
    assert "Situation au 30/11/2026" in Path("output/mon-rapport/RESUME.html").read_text("utf-8")


def test_a_second_visit_keeps_the_files(journey):
    journey("2", fill(), "30/11/2026")
    before = Path("mes-donnees/affaires.csv").read_bytes()
    status, _, _, opened = journey("2", "", "2026-11-30")
    assert status == 0
    assert opened[-1] == "output/mon-rapport/RESUME.html"
    assert Path("mes-donnees/affaires.csv").read_bytes() == before


def test_the_date_is_asked_again_and_defaults_to_today(journey):
    today = f"{date.today():%d/%m/%Y}"  # noqa: DTZ011 - the client's own calendar day
    _, asked, said, _ = journey("2", fill(), "hier", "31/02/2026", "")
    assert said.count("Écrivez la date comme ceci") == 2
    assert today in asked[2]
    assert f"Situation au {today}" in Path("output/mon-rapport/RESUME.html").read_text("utf-8")


def test_a_mistake_is_shown_corrected_and_checked_again(journey):
    status, _, _, opened = journey("2", fill(status="soldée"), "30/11/2026", fill())
    assert status == 0
    assert opened == ["mes-donnees", "output/mon-rapport/A-CORRIGER.csv", "output/mon-rapport/RESUME.html"]


def test_leaving_with_mistakes_gives_no_report(journey):
    status, _, _, opened = journey("2", fill(status="soldée"), "30/11/2026", "x", "q")
    assert status == 1
    assert opened[-1] == "output/mon-rapport/A-CORRIGER.csv"
    assert not Path("output/mon-rapport/RESUME.html").exists()


@pytest.mark.parametrize(("choice", "day"), [("1", "2026-11-02"), ("2", "2026-02-11")])
def test_an_ambiguous_date_is_asked_once_in_plain_words(journey, choice, day):
    def write():
        fill("02/11/2026")()
        path = Path("mes-donnees/factures.csv")
        path.write_text(path.read_text("utf-8").replace("20/12/2026", "02/12/2026"), "utf-8")

    status, asked, _, _ = journey("2", write, "30/11/2026", "peut-être", choice)
    assert status == 0
    assert "3 avril" in asked[-1]
    assert day in Path("output/mon-rapport/prepare/crm_deals.csv").read_text("utf-8")


def test_a_file_in_place_of_the_folder_stops_without_a_loop(journey):
    Path("mes-donnees").write_text("x")
    status, _, _, _ = journey("2", "", "30/11/2026")
    assert status == 2


def test_a_folder_that_cannot_be_created_stops(journey, monkeypatch):
    monkeypatch.setattr("onboarding.__main__._templates", lambda *_: 3)
    assert journey("2")[0] == 3


def test_a_file_open_in_another_program_is_explained(journey, monkeypatch, capsys):
    def locked(*_args):
        raise PermissionError("C:/secret")

    monkeypatch.setattr("onboarding.__main__._clear", locked)
    monkeypatch.chdir(Path.cwd())
    assert main(["rapport", "sample_data", "--date", "2026-11-30"]) == 3
    error = capsys.readouterr().err
    assert "Fermez-le dans Excel" in error
    assert "secret" not in error


@pytest.mark.parametrize("platform", ["darwin", "win32", "linux"])
def test_opening_uses_the_system_program_and_never_fails(platform, monkeypatch, capsys):
    calls = []
    monkeypatch.delenv(guided.NO_OPEN, raising=False)
    monkeypatch.setattr(guided.sys, "platform", platform)
    monkeypatch.setattr(guided.subprocess, "run", lambda argv, check: calls.append(argv))
    monkeypatch.setattr(guided.os, "startfile", lambda path: calls.append([str(path)]), raising=False)
    guided.show(Path("RESUME.html"))
    expected = {"darwin": [["/usr/bin/open", "RESUME.html"]], "win32": [["RESUME.html"]], "linux": []}
    assert calls == expected[platform]
    assert ("Ouvrez ce fichier : RESUME.html" in capsys.readouterr().out) == (platform == "linux")

    def refused(*_args, **_kwargs):
        raise OSError

    monkeypatch.setattr(guided.subprocess, "run", refused)
    monkeypatch.setattr(guided.os, "startfile", refused, raising=False)
    guided.show(Path("RESUME.html"))
    monkeypatch.setenv(guided.NO_OPEN, "1")
    calls.clear()
    capsys.readouterr()
    guided.show(Path("RESUME.html"))
    assert (calls, capsys.readouterr().out) == ([], "")


# ---- launchers ----------------------------------------------------------------------------------


def launch(tmp_path, folders, path="/usr/bin:/bin", answers="1\n"):
    copy = tmp_path / "Mon dossier d'essai"
    if not copy.exists():
        shutil.copytree(
            ROOT, copy, ignore=shutil.ignore_patterns(".git", "output", "mes-donnees*", ".venv", ".*_cache")
        )
    env = {"PATH": path, "HOME": str(tmp_path), "ONBOARDING_NO_OPEN": "1", "ONBOARDING_PYTHON_FOLDERS": folders}
    done = subprocess.run(  # noqa: S603 - our own script
        ["/bin/bash", str(copy / MAC.name)],
        input=answers,
        capture_output=True,
        text=True,
        env=env,
        cwd="/",
        check=False,
    )
    return done, copy


def fake_python(folder, name, body):
    folder.mkdir(exist_ok=True)
    (folder / name).write_text(f"#!/bin/sh\n{body}\n")
    (folder / name).chmod(0o755)


posix = pytest.mark.skipif(os.name != "posix", reason="a bash script")


@posix
def test_the_mac_launcher_runs_from_any_folder_and_skips_an_old_python(tmp_path):
    fake_python(tmp_path / "bin", "python3.14", "exit 1")
    fake_python(tmp_path / "bin", "python3", f'exec "{sys.executable}" "$@"')
    done, copy = launch(tmp_path, str(tmp_path / "bin"))
    assert done.returncode == 0, done.stderr
    assert (copy / "output" / "exemple" / "RESUME.html").is_file()
    assert "Vous pouvez fermer cette fenêtre." in done.stdout


@posix
@pytest.mark.parametrize("name", ["OUVRIR-MAC.command", "INSTALLER-MAC.command"])
def test_a_recent_python_that_cannot_read_excel_is_skipped(tmp_path, name):
    """Seen on a real Mac: Homebrew's Python 3.13 whose pyexpat no longer loads."""
    (tmp_path / "sitecustomize.py").write_text("import sys; sys.modules['pyexpat'] = None")
    fake_python(tmp_path / "broken", "python3.13", f'PYTHONPATH="{tmp_path}" exec "{sys.executable}" "$@"')
    fake_python(tmp_path / "good", "python3.12", 'case "$1" in -c) exit 0;; esac; echo "good: $*"')
    script = ROOT / name
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "GATE_NO_OPEN": "1"}
    env["ONBOARDING_PYTHON_FOLDERS"] = f"{tmp_path / 'broken'} {tmp_path / 'good'}"
    done = subprocess.run(["/bin/bash", str(script)], env=env, capture_output=True, text=True, check=False)  # noqa: S603
    assert "good: -m" in done.stdout, done.stdout + done.stderr


@posix
def test_the_mac_launcher_says_what_to_install_and_never_calls_apples_python(tmp_path):
    done, copy = launch(tmp_path, "", path="/usr/bin:/bin" if sys.platform == "darwin" else "/nowhere")
    if sys.platform == "darwin":
        assert done.returncode == 1
        assert "https://www.python.org/downloads/" in done.stdout
        assert not (copy / "output").exists()
    script = MAC.read_text(encoding="utf-8")
    code = [line for line in script.splitlines() if not line.startswith("#") and "/usr/bin/python3" in line]
    assert len(code) == 1
    assert "!= /usr/bin/python3" in code[0]


@pytest.mark.parametrize(
    ("mac", "on_windows", "command"),
    [
        (MAC, WINDOWS, "-m onboarding guide"),
        (ROOT / "INSTALLER-MAC.command", ROOT / "INSTALLER-WINDOWS.bat", "-m local_app installer"),
    ],
)
def test_the_launchers_are_ready_to_double_click(mac, on_windows, command):
    if os.name == "posix":
        assert os.access(mac, os.X_OK)
    windows = on_windows.read_text(encoding="utf-8")
    assert windows.isascii()
    probes = [line for line in windows.splitlines() if "%CHECK%" in line or line.startswith("chcp")]
    assert len(probes) == 3
    assert all("<nul" in line for line in probes)
    assert "*.bat text eol=crlf" in (ROOT / ".gitattributes").read_text(encoding="utf-8")
    for text in (mac.read_text(encoding="utf-8"), windows):
        assert command in text
        assert "(3, 11)" in text
        assert "https://www.python.org/downloads/" in text
        assert "curl" not in text
        assert "pip install" not in text


def test_the_guide_names_the_launchers_and_the_real_download():
    text = (ROOT / "docs" / "guide-vos-donnees.md").read_text(encoding="utf-8")
    assert MAC.name in text
    assert WINDOWS.name in text
    assert "https://github.com/mae2014/revops-reconciliation-gate/archive/refs/heads/main.zip" in text
    assert "```bash\npython -m" not in text
