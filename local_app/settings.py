"""What the application remembers: choices, never a customer, an invoice or an amount found."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

VERSION = 1


@dataclass(slots=True)
class FolderChoices:
    columns: dict[str, dict[str, str]] = field(default_factory=dict)  # role -> heading -> column ("" for none)
    fixed: dict[str, dict[str, str]] = field(default_factory=dict)  # role -> column -> value of every line
    places: dict[str, str] = field(default_factory=dict)  # role -> the table these values are for
    confirmed: dict[str, list[Any]] = field(default_factory=dict)  # role -> [place, [[heading, column], ...]]
    limits: dict[str, str] = field(default_factory=dict)  # currency -> alert threshold
    day: str | None = None  # None: today
    order: str | None = None  # of day and month
    delay: int = 5


@dataclass(slots=True)
class Settings:
    """Kept in one file. A damaged one is set aside, never guessed."""

    path: Path
    folder: str | None = None
    folders: dict[str, FolderChoices] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> Settings:
        found = cls(path)
        if not path.exists():
            return found
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if raw["version"] != VERSION:
                raise ValueError("version")
            found.folders = {str(name): _choices(given) for name, given in raw["folders"].items()}
            folder = raw["folder"]
            if folder is not None and folder not in found.folders:
                raise ValueError("folder")
            found.folder = folder
        except (ValueError, KeyError, TypeError, AttributeError):
            path.replace(path.with_suffix(".abime.json"))
            return cls(path)
        return found

    def save(self) -> None:
        text = json.dumps(
            {"version": VERSION, "folder": self.folder, "folders": {k: asdict(v) for k, v in self.folders.items()}},
            ensure_ascii=False,
            indent=1,
        )
        write_private(self.path, text)

    @property
    def choices(self) -> FolderChoices:
        return self.folders[self.folder] if self.folder else FolderChoices()


def _choices(raw: dict[str, Any]) -> FolderChoices:
    found = FolderChoices(**raw)
    flat = [*found.limits.values(), *found.places.values()]
    flat += [text for role in (*found.columns.values(), *found.fixed.values()) for text in role.values()]
    if not isinstance(found.delay, int) or not all(isinstance(text, str) for text in flat):
        raise TypeError("choices")
    if not all(len(given) == 2 for given in found.confirmed.values()):
        raise ValueError("confirmed")
    return found


def write_private(path: Path, text: str) -> None:
    """Whole or not at all, and for this account only."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=".ecriture-")  # mkstemp: readable by its owner only
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(text)
        Path(name).replace(path)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise
