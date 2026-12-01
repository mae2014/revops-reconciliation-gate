"""Repository hygiene: licence integrity and the files a reviewer expects."""

from __future__ import annotations

import hashlib

from .conftest import ROOT

# SHA-256 of PolyForm-Noncommercial-1.0.0.md in github.com/polyformproject/polyform-licenses
# (commit a2316cfa35d3947fdc5af4bcc1f321662bfd79d8). The licence must stay byte-identical.
POLYFORM_NC_100_SHA256 = "c0ea4a896d2c8c394b29f9427589996db826cd501c512279ff0ed3ef48fabbe5"


def test_license_is_the_unmodified_polyform_text():
    assert hashlib.sha256((ROOT / "LICENSE").read_bytes()).hexdigest() == POLYFORM_NC_100_SHA256


def test_required_notice_names_the_author():
    notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
    assert notice.startswith("Required Notice: Copyright 2026 Marie Védrine Mpah Lolo")


def test_reviewer_files_exist():
    for name in (
        "README.md",
        "ETHICS.md",
        "CHANGELOG.md",
        "LICENSE",
        "NOTICE",
        "Makefile",
        "pyproject.toml",
        ".editorconfig",
        ".gitignore",
    ):
        assert (ROOT / name).is_file(), name


def test_gitignore_blocks_secrets():
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    for pattern in (".env", "salt.txt", "*.salt", "secrets/"):
        assert pattern in ignored, pattern
