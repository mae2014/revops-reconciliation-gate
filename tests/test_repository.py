"""Repository hygiene: licence integrity and the files a reviewer expects."""

from __future__ import annotations

import ast
import hashlib
import re
import subprocess
import sys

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
        "SECURITY.md",
        "docs/threat-model.md",
        "ui/vercel.json",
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


def test_threat_model_only_cites_tests_that_exist() -> None:
    """Every control in the threat model must point to a real test, so the document cannot rot."""
    text = (ROOT / "docs" / "threat-model.md").read_text(encoding="utf-8")
    refs = set(re.findall(r"`(test_\w+\.py)::(test_\w+)`", text))
    assert len(refs) >= 20
    missing = []
    for file, func in sorted(refs):
        source = (ROOT / "tests" / file).read_text(encoding="utf-8")
        if not re.search(rf"^def {func}\(", source, re.M):
            missing.append(f"{file}::{func}")
    assert missing == []


def test_security_policy_links_resolve() -> None:
    text = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    for target in re.findall(r"\]\(([^)#:]+)\)", text):
        assert (ROOT / target).exists(), target


def test_readme_states_the_real_number_of_tests() -> None:
    """The README's test count is checked against what pytest actually collects."""
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    match = re.search(r"^(\d+) tests? collected", result.stdout, re.M)
    assert match is not None, result.stdout[-300:]
    collected = int(match.group(1))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    stated = {int(n) for n in re.findall(r"(\d+) tests", readme)}
    assert stated == {collected}, f"README states {sorted(stated)}, pytest collects {collected}"


# Import name -> distribution name, for packages where the two differ.
_DIST_NAME = {"yaml": "pyyaml"}


def test_every_third_party_import_is_pinned_in_dev_requirements() -> None:
    """CI installs only requirements-dev.txt: an unpinned import breaks it."""
    pinned = {
        line.split("==")[0].strip().lower()
        for line in (ROOT / "requirements-dev.txt").read_text(encoding="utf-8").splitlines()
        if "==" in line and not line.lstrip().startswith("#")
    }
    local = {"engine", "ops", "tools", "tests"}
    imported: set[str] = set()
    for folder in ("engine", "ops", "tools", "tests"):
        for path in (ROOT / folder).rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imported.update(alias.name.split(".")[0] for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    imported.add(node.module.split(".")[0])
    third_party = {name for name in imported if name not in sys.stdlib_module_names and name not in local}
    missing = {_DIST_NAME.get(name, name) for name in third_party} - pinned
    assert not missing, f"imported but not pinned in requirements-dev.txt: {sorted(missing)}"
    # The engine and the operations tooling must stay dependency-free.
    engine_imports: set[str] = set()
    for path in [*(ROOT / "engine").rglob("*.py"), *(ROOT / "ops").rglob("*.py")]:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                engine_imports.add(node.module.split(".")[0])
            elif isinstance(node, ast.Import):
                engine_imports.update(alias.name.split(".")[0] for alias in node.names)
    assert engine_imports <= set(sys.stdlib_module_names) | {"engine", "ops"}
