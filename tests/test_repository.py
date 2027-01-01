"""Repository hygiene: licence integrity and the files a reviewer expects."""

from __future__ import annotations

import ast
import hashlib
import re
import shutil
import subprocess
import sys

import pytest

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
    local = {"engine", "local_app", "onboarding", "ops", "tools", "tests", "rrg_workspace"}
    imported: set[str] = set()
    for folder in ("engine", "local_app", "onboarding", "ops", "tools", "tests", "rrg_workspace"):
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


def _readme_tool():  # type: ignore[no-untyped-def]
    import importlib.util  # noqa: PLC0415

    spec = importlib.util.spec_from_file_location("readme_figures", ROOT / "tools" / "readme_figures.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_readme_figures_are_generated_from_the_data() -> None:
    tool = _readme_tool()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert tool.render(readme) == readme, "run: python tools/readme_figures.py"
    # The check really compares numbers: a single changed digit is caught.
    block = readme[readme.index("<!-- figures:results -->") :]
    figure = re.search(r"\d{1,3}(?:,\d{3})+\.\d{2}", block)
    assert figure is not None
    tampered = readme.replace(figure.group(0), figure.group(0)[:-1] + str((int(figure.group(0)[-1]) + 1) % 10), 1)
    assert tampered != readme
    assert tool.render(tampered) != tampered


def test_readme_local_links_resolve() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    targets = re.findall(r"\]\((?!https?://)([^)#]+)\)", readme)
    assert targets, "expected local links"
    for target in targets:
        assert (ROOT / target).exists(), target


DIMENSIONS = (
    "Front-end",
    "API and back-end logic",
    "Database and storage",
    "Authentication and permissions",
    "Hosting and deployment",
    "Cloud and compute",
    "CI/CD and version control",
    "Security and RLS",
    "Rate limiting",
    "Caching and CDN",
    "Load balancing and scaling",
    "Error tracking and logs",
    "Availability and recovery",
)


def test_architecture_covers_the_13_dimensions_with_a_stage_each() -> None:
    text = (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| (\d+) \| ([^|]+) \|([^|]+)\|([^|]+)\|([^|]+)\|$", text, re.M)
    assert [(int(n), name.strip()) for n, name, *_ in rows] == list(enumerate(DIMENSIONS, start=1))
    for _, name, decision, evidence, stage in rows:
        assert decision.strip(), name
        assert evidence.strip(), name
        assert stage.strip(), name


def test_architecture_claims_match_the_repository() -> None:
    import engine.errors  # noqa: PLC0415

    text = (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")
    threats = len(re.findall(r"^\| T\d+ \|", (ROOT / "docs" / "threat-model.md").read_text(encoding="utf-8"), re.M))
    assert f"{threats} threats" in text
    assert f"{len(engine.errors.CATALOGUE)} stable error codes" in text
    for file, func in set(re.findall(r"`(test_\w+\.py)::(test_\w+)`", text)):
        source = (ROOT / "tests" / file).read_text(encoding="utf-8")
        assert re.search(rf"^def {func}\(", source, re.M), f"{file}::{func}"
    for path in re.findall(r"`((?:engine|ops|ui|contracts|docs|tests|tools)/[\w./-]*)`", text):
        assert (ROOT / path.rstrip("/")).exists(), path
    adrs = re.findall(r"^### (ADR-\d{3}): ", text, re.M)
    assert adrs == [f"ADR-{i:03d}" for i in range(1, len(adrs) + 1)]
    assert len(re.findall(r"^- \*\*Status:\*\* accepted\.$", text, re.M)) == len(adrs)


def test_blind_generator_is_the_scored_version() -> None:
    """The blind generator and data are kept exactly as committed before the scored run (commit 9a6444f)."""
    git = shutil.which("git")
    if git is None or not (ROOT / ".git").exists():
        pytest.skip("needs a git checkout")
    known = subprocess.run([git, "cat-file", "-e", "9a6444f^{commit}"], cwd=ROOT, check=False)  # noqa: S603
    if known.returncode != 0:
        pytest.skip("shallow clone without the scored commit")
    changed = subprocess.run(  # noqa: S603 - fixed arguments, git resolved by shutil.which
        [git, "diff", "--name-only", "9a6444f", "--", "tools/generate_blind_test.py", "blind_test_data"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert changed == [], f"changed since the scored commit: {changed}"


BLIND_SPEC_SHA256 = "0264d88fd2d2f59435c7b6c1f8a9409fb904f9e22817e1252c6b69f87aa1a2b9"


def test_blind_author_spec_is_the_committed_spec_minus_later_clarifications() -> None:
    copy = ROOT / "docs" / "provenance" / "blind-v2-spec.md"
    assert hashlib.sha256(copy.read_bytes()).hexdigest() == BLIND_SPEC_SHA256
    git = shutil.which("git")
    if git is None or not (ROOT / ".git").exists():
        pytest.skip("needs a git checkout")
    known = subprocess.run([git, "cat-file", "-e", "e765e9b^{commit}"], cwd=ROOT, check=False)  # noqa: S603
    if known.returncode != 0:
        pytest.skip("shallow clone without the engine commit")
    committed = subprocess.run(  # noqa: S603 - fixed arguments, git resolved by shutil.which
        [git, "show", "e765e9b:contracts/README.md"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout
    start = committed.index("**Clarifications.**")
    end = committed.index("**Ordering.**")
    assert committed[:start] + committed[end:] == copy.read_text(encoding="utf-8")


def test_version_is_the_same_everywhere() -> None:
    import engine  # noqa: PLC0415

    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert f'version = "{engine.__version__}"' in pyproject
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## [{engine.__version__}]" in changelog or engine.__version__.endswith(".dev0")


def test_workspace_imports_are_stdlib_only():
    imported = set()

    for path in (ROOT / "rrg_workspace").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imported.add(node.module.split(".")[0])

    assert imported <= set(sys.stdlib_module_names) | {"rrg_workspace"}
    assert not imported.intersection({"socket", "urllib", "http", "ssl", "ftplib", "smtplib", "subprocess"})
