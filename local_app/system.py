"""What depends on the computer: where things are kept, and its own folder window."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

NAME = "Reconciliation Gate"
ASK = "Choisissez le dossier qui contient vos contrats, vos factures et vos paiements."
_MAC = ["/usr/bin/osascript", "-e", "activate", "-e", f'POSIX path of (choose folder with prompt "{ASK}")']
_WINDOWS = (
    "Add-Type -AssemblyName System.Windows.Forms;"
    "$w = New-Object System.Windows.Forms.Form -Property @{TopMost=$true};"
    "$d = New-Object System.Windows.Forms.FolderBrowserDialog;"
    f"$d.Description = '{ASK}';"
    "[Console]::OutputEncoding = [Text.Encoding]::UTF8;"
    "if ($d.ShowDialog($w) -eq 'OK') { [Console]::Write($d.SelectedPath) }"
)


def memory() -> Path:
    """The folder of the settings, in this person's own account."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / NAME
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / NAME
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "reconciliation-gate"


def _command() -> list[str] | None:
    if sys.platform == "darwin":
        return _MAC
    if sys.platform == "win32":
        root = os.environ.get("SYSTEMROOT", r"C:\Windows")
        shell = str(Path(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe"))
        return [shell, "-NoProfile", "-STA", "-WindowStyle", "Hidden", "-Command", _WINDOWS]
    return None


def choose_folder() -> str | None:
    """The folder chosen in the computer's own window, "" when the person closed it, None when there is no window."""
    command = _command()
    if command is None:
        return None
    try:
        done = subprocess.run(command, capture_output=True, timeout=600, check=False)  # noqa: S603 - fixed command
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.decode("utf-8", "replace").strip()
