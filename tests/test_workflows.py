"""Supply-chain hygiene of the CI workflows themselves (OpenSSF Scorecard and GitHub hardening guide)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from .conftest import ROOT

WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
PINNED = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")


def _load(path: Path) -> dict[Any, Any]:
    data: dict[Any, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data


def _steps(wf: dict[Any, Any]) -> list[dict[str, Any]]:
    return [step for job in wf["jobs"].values() for step in job.get("steps", [])]


def test_there_are_workflows() -> None:
    assert {p.name for p in WORKFLOWS} == {"ci.yml", "codeql.yml", "scorecard.yml", "release.yml", "integrity.yml"}


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_every_action_is_pinned_to_a_full_commit_sha(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    for step in _steps(_load(path)):
        if "uses" in step:
            assert PINNED.match(step["uses"]), step["uses"]
    for line in text.splitlines():
        if "uses:" in line:
            assert re.search(r"@[0-9a-f]{40} # v\d+\.\d+\.\d+$", line), f"pin without version comment: {line.strip()}"


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_default_permissions_are_read_only(path: Path) -> None:
    wf = _load(path)
    assert wf.get("permissions") in ({"contents": "read"}, "read-all"), path.name


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_no_dangerous_trigger_and_bounded_jobs(path: Path) -> None:
    wf = _load(path)
    triggers = wf.get(True, wf.get("on"))  # PyYAML reads the bare key `on` as True
    assert "pull_request_target" not in triggers
    for name, job in wf["jobs"].items():
        assert "timeout-minutes" in job, f"{path.name}:{name} has no timeout"


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_checkout_never_persists_credentials(path: Path) -> None:
    for step in _steps(_load(path)):
        if step.get("uses", "").startswith("actions/checkout@"):
            assert step.get("with", {}).get("persist-credentials") is False


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_no_untrusted_expression_inside_shell_scripts(path: Path) -> None:
    """`${{ }}` in a run script is evaluated before the shell: pass values through env instead."""
    for step in _steps(_load(path)):
        script = step.get("run", "")
        assert "${{" not in script, f"{path.name}: expression inside run script: {step.get('name', script[:40])}"


def test_dependabot_watches_actions_and_dev_tools() -> None:
    config = yaml.safe_load((ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8"))
    assert {u["package-ecosystem"] for u in config["updates"]} == {"github-actions", "pip", "npm"}


def test_dev_tools_are_pinned_exactly() -> None:
    lines = [
        ln for ln in (ROOT / "requirements-dev.txt").read_text(encoding="utf-8").splitlines() if ln and ln[0] != "#"
    ]
    assert lines
    assert all(re.fullmatch(r"[a-z0-9-]+==\d+(\.\d+)*", ln) for ln in lines), lines


def test_release_job_with_write_access_installs_nothing() -> None:
    wf = _load(ROOT / ".github" / "workflows" / "release.yml")
    release = wf["jobs"]["release"]
    assert release["needs"] == "verify"
    assert "permissions" not in wf["jobs"]["verify"]
    assert not any("pip install" in step.get("run", "") for step in release["steps"])


def test_viewer_ci_uses_locked_tools_and_requires_full_browser_suites() -> None:
    job = _load(ROOT / ".github" / "workflows" / "ci.yml")["jobs"]["viewer"]
    assert "continue-on-error" not in job
    assert "if" not in job
    commands = [step.get("run", "") for step in job["steps"]]
    assert any("--require-hashes" in cmd and "requirements-browser.txt" in cmd for cmd in commands)
    assert any("npm ci" in cmd and "--ignore-scripts" in cmd for cmd in commands)
    assert "make browser PYTHON=python" in commands
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "browser: test-browser test-accessibility" in makefile
    for n, suite in ((175, "tests_browser"), (6, "tests_browser/axe_checks.py")):
        assert f"RRG_BROWSER_REQUIRED=1 $(PYTHON) -m pytest -q --min-browser-passed={n} {suite}\n" in makefile
