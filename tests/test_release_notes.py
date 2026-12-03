"""Release notes are the tagged version's CHANGELOG section, never the whole file."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

import engine
from tools.release_notes import CHANGELOG, NotesError, main, section

ROOT = Path(__file__).resolve().parent.parent

SAMPLE = """# Changelog

## [Unreleased]

## [1.1.0] - 2027-01-10

### Fixed
- Second thing.

## [1.0.0] - 2026-12-03

First public release.

## [0.3.0] - 2026-11-30

- Older.
"""


def test_section_stops_at_the_next_version() -> None:
    notes = section(SAMPLE, "v1.0.0")
    assert notes == "First public release.\n"


def test_section_accepts_a_tag_with_or_without_v() -> None:
    assert section(SAMPLE, "1.1.0") == section(SAMPLE, "v1.1.0") == "### Fixed\n- Second thing.\n"


@pytest.mark.parametrize("tag", ["v9.9.9", "v1.0", "latest", "v1.0.0-rc1", "v1.0.0\n"])
def test_unknown_or_malformed_tag_fails_closed(tag: str) -> None:
    with pytest.raises(NotesError):
        section(SAMPLE, tag)


def test_empty_section_fails_closed() -> None:
    with pytest.raises(NotesError):
        section("## [2.0.0] - 2027-02-01\n\n## [1.0.0] - 2026-12-03\n- x\n", "v2.0.0")


def test_duplicate_section_fails_closed() -> None:
    with pytest.raises(NotesError):
        section("## [1.0.0]\n- a\n## [1.0.0]\n- b\n", "v1.0.0")


def test_current_version_has_notes_without_older_versions() -> None:
    notes = section(CHANGELOG.read_text(encoding="utf-8"), f"v{engine.__version__}")
    assert "## [" not in notes
    assert "# Changelog" not in notes


def test_cli_exit_codes(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([f"v{engine.__version__}"]) == 0
    assert capsys.readouterr().out.strip()
    assert main(["v99.0.0"]) == 1
    assert capsys.readouterr().out == ""
    assert main([]) == 2


def test_release_workflow_publishes_only_the_version_section() -> None:
    # Regression: v1.0.0 was published with the whole CHANGELOG.md as its notes.
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8"))
    runs = "\n".join(step.get("run", "") for step in wf["jobs"]["release"]["steps"])
    assert "--notes-file CHANGELOG.md" not in runs
    assert 'tools/release_notes.py "${TAG}"' in runs
