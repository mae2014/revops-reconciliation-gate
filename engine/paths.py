"""CLI path guard: every path must stay inside the base directory (the working directory)."""

from __future__ import annotations

from pathlib import Path


class UnsafePathError(ValueError):
    """Refused path; `code` is its entry in engine/errors.py."""

    def __init__(self, message: str, code: str) -> None:
        super().__init__(message)
        self.code = code


def safe_path(
    arg: str, *, kind: str, base: Path | None = None, must_exist: bool = False, suffix: str | None = None
) -> Path:
    """Resolve `arg` and refuse traversal, symlinked targets and anything outside `base`.

    Error messages repeat the argument as typed, never the resolved absolute path.
    """
    base = (base or Path.cwd()).resolve()
    raw = Path(arg)
    if ".." in raw.parts:
        raise UnsafePathError(f"{kind} {arg!r}: '..' is not allowed", "RRG-E011")
    candidate = raw if raw.is_absolute() else base / raw
    if candidate.is_symlink():
        raise UnsafePathError(f"{kind} {arg!r}: symbolic links are not allowed", "RRG-E012")
    resolved = candidate.resolve()
    if resolved != base and base not in resolved.parents:
        raise UnsafePathError(f"{kind} {arg!r}: must stay inside the working directory", "RRG-E013")
    if must_exist and not resolved.exists():
        raise UnsafePathError(f"{kind} {arg!r}: does not exist", "RRG-E014")
    if suffix and resolved.suffix != suffix:
        raise UnsafePathError(f"{kind} {arg!r}: must end with {suffix}", "RRG-E015")
    return resolved
