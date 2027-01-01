"""Put the program and its icon in the person's own folders. No administrator right, no download."""

from __future__ import annotations

import os
import plistlib
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from . import system

ROOT = Path(__file__).resolve().parents[1]
# What the application runs on, and nothing else of the project.
PROGRAM = (
    "engine",
    "local_app",
    "onboarding",
    "rrg_workspace",
    "scenarios/douala/exports",
    "ui/styles.css",
    "ui/favicon.svg",
    "ui/fonts",
    "LICENSE",
    "NOTICE",
)
MAC_LAUNCHER = """#!/bin/bash
# Starts Gate in the background, then ends: each double click is a new start, and Gate opens the page already there.
cd "$(dirname "$0")/../Resources/programme" || exit 1
python={python}
if ! "$python" -c 'import sys, pyexpat; sys.exit(sys.version_info < (3, 11))' >/dev/null 2>&1; then
  /usr/bin/osascript -e 'display dialog "Python a changé sur ce Mac. Double-cliquez de nouveau sur INSTALLER-MAC." buttons {{"OK"}} with title "Reconciliation Gate"'
  exit 1
fi
nohup "$python" -B -m local_app >/dev/null 2>&1 &
"""  # noqa: E501
SHORTCUT = (
    "$shell = New-Object -ComObject WScript.Shell;"
    "foreach ($place in 'Programs', 'Desktop') {"
    "$link = $shell.CreateShortcut((Join-Path $shell.SpecialFolders.Item($place) ($env:GATE_NAME + '.lnk')));"
    "$link.TargetPath = $env:GATE_PYTHON; $link.Arguments = '-B -m local_app';"
    "$link.WorkingDirectory = $env:GATE_PROGRAM; $link.IconLocation = $env:GATE_ICON; $link.Save() }"
)


class InstallError(RuntimeError):
    """The message is for the person."""


def _copy_program(to: Path) -> None:
    """Contents only: a copy does not inherit the marks of a downloaded file."""
    for name in PROGRAM:
        source, target = ROOT / name, to / name
        if source.is_dir():
            ignored = shutil.ignore_patterns("__pycache__")
            shutil.copytree(source, target, ignore=ignored, copy_function=shutil.copyfile)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)


def _swap(new: Path, place: Path) -> None:
    """The old version leaves only once the new one is complete."""
    old = place.with_name(f".{place.name}.ancien")
    shutil.rmtree(old, ignore_errors=True)
    if place.exists():
        place.rename(old)
    new.rename(place)
    shutil.rmtree(old, ignore_errors=True)


def _fresh(place: Path) -> Path:
    new = place.with_name(f".{place.name}.nouveau")
    shutil.rmtree(new, ignore_errors=True)
    new.mkdir(parents=True)
    return new


def install_mac(home: Path, python: str) -> str:
    place = home / "Applications" / f"{system.NAME}.app"
    new = _fresh(place)
    contents = new / "Contents"
    (contents / "MacOS").mkdir(parents=True)
    _copy_program(contents / "Resources" / "programme")
    shutil.copyfile(ROOT / "local_app" / "icon.icns", contents / "Resources" / "gate.icns")
    launcher = contents / "MacOS" / "gate"
    launcher.write_text(MAC_LAUNCHER.format(python=shlex.quote(python)), encoding="utf-8")
    launcher.chmod(0o755)
    about = {
        "CFBundleName": system.NAME,
        "CFBundleDisplayName": system.NAME,
        "CFBundleIdentifier": "io.github.mae2014.reconciliation-gate",
        "CFBundleExecutable": "gate",
        "CFBundleIconFile": "gate",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": "0.1",
        "CFBundleVersion": "1",
        "LSUIElement": True,  # no icon that bounces for a program whose window is the browser
    }
    with (contents / "Info.plist").open("wb") as out:
        plistlib.dump(about, out)
    _swap(new, place)
    return f"Gate est installé. Son icône est dans : {place.parent}"


def install_windows(local: Path, python: str) -> str:
    place = local / "Programs" / system.NAME
    new = _fresh(place)
    _copy_program(new)
    _swap(new, place)
    quiet = Path(python).with_name("pythonw.exe")  # the same Python without a black window
    given = {
        "GATE_NAME": system.NAME,
        "GATE_PYTHON": str(quiet if quiet.exists() else python),
        "GATE_PROGRAM": str(place),
        "GATE_ICON": str(place / "local_app" / "icon.ico"),
    }
    shell = Path(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    command = [str(shell), "-NoProfile", "-Command", SHORTCUT]
    done = subprocess.run(command, env={**os.environ, **given}, check=False)  # noqa: S603 - fixed command
    if done.returncode != 0:
        raise InstallError("Windows n'a pas créé le raccourci")
    return "Gate est installé. Son icône est sur le Bureau et dans le menu Démarrer."


def install() -> str:
    try:
        if sys.platform == "darwin":
            return install_mac(Path.home(), sys.executable)
        if sys.platform == "win32":
            return install_windows(Path(os.environ["LOCALAPPDATA"]), sys.executable)
    except OSError as exc:
        raise InstallError(
            f"un fichier n'a pas pu être écrit ({type(exc).__name__}). Fermez Gate, puis réessayez"
        ) from exc
    raise InstallError("macOS et Windows seulement ; ailleurs, lancez : python3 -m local_app")
