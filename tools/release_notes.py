"""Print the CHANGELOG.md section of one version, for the notes of its GitHub release.

    python tools/release_notes.py v1.0.0 > release-notes.md

The section runs from its `## [X.Y.Z]` heading to the next `## [` heading. The script fails
(exit 1) when the version has no section or the section is empty, so a release is never published
with the whole changelog or with no notes. Standard library only: the release job installs nothing.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG.md"
TAG = re.compile(r"v?(\d+\.\d+\.\d+)")


class NotesError(ValueError):
    """The changelog has no usable section for the requested version."""


def section(changelog: str, tag: str) -> str:
    match = TAG.fullmatch(tag)
    if match is None:
        raise NotesError(f"not a release tag: {tag!r}")
    version = match.group(1)
    lines = changelog.replace("\r\n", "\n").split("\n")
    heading = re.compile(r"## \[" + re.escape(version) + r"\]( - \d{4}-\d{2}-\d{2})?")
    starts = [i for i, line in enumerate(lines) if heading.fullmatch(line.rstrip())]
    if len(starts) != 1:
        raise NotesError(f"CHANGELOG.md has {len(starts)} sections for {version}, expected 1")
    body: list[str] = []
    for line in lines[starts[0] + 1 :]:
        if line.startswith("## ["):
            break
        body.append(line)
    text = "\n".join(body).strip()
    if not text:
        raise NotesError(f"the CHANGELOG.md section for {version} is empty")
    return text + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        sys.stderr.write("usage: release_notes.py vX.Y.Z\n")
        return 2
    try:
        notes = section(CHANGELOG.read_text(encoding="utf-8"), argv[0])
    except NotesError as exc:
        sys.stderr.write(f"release_notes: {exc}\n")
        return 1
    sys.stdout.write(notes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
