"""Step 5, operations: structured logs, error codes, integrity check of the demo, runbook."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
import threading
from collections.abc import Iterator
from functools import partial
from http.server import BaseHTTPRequestHandler, SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
import yaml

from engine import cli, errors
from engine.events import EventLog
from engine.schema import ContractError
from ops import integrity
from ops.headers import headers_for, load_rules

from .conftest import ROOT, make_dataset, sample_manifest

PII = "Zorglub Sentinel SARL"
SALT = "zz-salt-that-must-never-be-logged-0042"
CODE = re.compile(r"RRG-E\d{3}")


def _json_lines(text: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def _cli(args: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    code = cli.main(args)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


# ---- structured logs ----------------------------------------------------------------------------
def test_json_log_of_a_successful_run(in_tmp: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = _cli(
        ["--data", "sample_data", "--as-of", "2026-11-30", "--out", "o/run.json", "--log-format", "json"], capsys
    )
    assert code == 0
    assert out == ""  # JSON mode writes events to stderr only
    [event] = _json_lines(err)
    assert event["event"] == "run.completed"
    assert event["level"] == "info"
    assert event["code"] is None
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", event["ts"])
    report = (in_tmp / "o" / "run.json").read_text(encoding="utf-8")
    assert event["report_body_sha256"] == json.loads(report)["audit_trail"]["report_body_sha256"]
    assert event["findings"] == sample_manifest()["counts"]["expected_findings"]
    assert event["report"] == "o/run.json"
    assert isinstance(event["duration_ms"], int)


def test_logs_never_contain_personal_data_salt_or_absolute_paths(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # A won deal without invoice: its account name is in the report (R1), never in the logs.
    make_dataset(in_tmp / "ok", deals=[{"account_name": PII, "close_date": "2026-10-01"}])
    (in_tmp / "salt.txt").write_text(SALT, encoding="utf-8")
    for fmt in ("text", "json"):
        args = ["--data", "ok", "--as-of", "2026-11-30", "--out", "o/r.json", "--log-format", fmt]
        code, out, err = _cli([*args, "--redact-pii", "--pii-salt-file", "salt.txt"], capsys)
        assert code == 0
        _assert_clean(out + err, in_tmp)
    code, _, _ = _cli(["--data", "ok", "--as-of", "2026-11-30", "--out", "o/plain.json"], capsys)
    assert code == 0
    assert PII in (in_tmp / "o" / "plain.json").read_text(encoding="utf-8"), "control: the name reaches the report"


def test_blocked_run_logs_where_the_anomaly_is_but_not_its_value(
    in_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make_dataset(in_tmp / "bad", deals=[{"contracted_mrr": PII}])
    for fmt in ("text", "json"):
        code, out, err = _cli(
            ["--data", "bad", "--as-of", "2026-11-30", "--out", "o/r.json", "--log-format", fmt], capsys
        )
        assert code == errors.EXIT_BLOCKED
        _assert_clean(out + err, in_tmp)
    events = _json_lines(err)
    assert [e["event"] for e in events] == ["run.blocked", "validation.anomaly"]
    assert events[0]["code"] == "RRG-E100"
    assert events[1]["file"] == "crm_deals.csv"
    assert events[1]["column"] == "contracted_mrr"
    assert "value" not in events[1]
    assert PII in (in_tmp / "o" / "r.json").read_text(encoding="utf-8"), "control: the value stays in the report"


def _assert_clean(text: str, cwd: Path) -> None:
    assert PII not in text
    assert SALT not in text
    assert str(cwd) not in text
    assert str(cwd.resolve()) not in text


def test_event_log_refuses_fields_outside_the_allow_list() -> None:
    with pytest.raises(ValueError, match="not allowed"):
        EventLog("json").record_info("x", "y", account_name=PII)
    with pytest.raises(ValueError, match="log format"):
        EventLog("xml")


# ---- error codes and exit codes -----------------------------------------------------------------
@pytest.mark.parametrize(
    ("args", "code"),
    [
        (["--data", "sample_data", "--as-of", "30/11/2026", "--out", "o.json"], "RRG-E001"),
        (["--data", "sample_data", "--as-of", "2026-11-30"], "RRG-E001"),
        (["--data", "../x", "--as-of", "2026-11-30", "--out", "o.json"], "RRG-E011"),
        (["--data", "link", "--as-of", "2026-11-30", "--out", "o.json"], "RRG-E012"),
        (["--data", "{outside}", "--as-of", "2026-11-30", "--out", "o.json"], "RRG-E013"),
        (["--data", "outside-link", "--as-of", "2026-11-30", "--out", "o.json"], "RRG-E012"),
        (["--data", "missing", "--as-of", "2026-11-30", "--out", "o.json"], "RRG-E014"),
        (["--data", "sample_data", "--as-of", "2026-11-30", "--out", "o.txt"], "RRG-E015"),
        (["--data", "sample_data", "--as-of", "2026-11-30", "--out", "o.json", "--redact-pii"], "RRG-E002"),
    ],
)
def test_usage_errors_carry_their_code(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, args: list[str], code: str
) -> None:
    monkeypatch.delenv(cli.SALT_ENV, raising=False)
    (in_tmp / "link").symlink_to(in_tmp / "sample_data")
    outside = in_tmp.resolve().parent
    assert outside != in_tmp.resolve()
    assert outside.is_dir()
    assert not outside.is_symlink()
    (in_tmp / "outside-link").symlink_to(outside, target_is_directory=True)
    args = [str(outside) if arg == "{outside}" else arg for arg in args]
    exit_code, _, err = _cli([*args, "--log-format", "json"], capsys)
    assert exit_code == errors.EXIT_USAGE
    [event] = _json_lines(err)
    assert (event["event"], event["code"], event["exit_code"]) == ("run.failed", code, 2)
    exit_code, _, err = _cli(args, capsys)
    assert err.startswith("error: ")
    assert err.rstrip().endswith(f"[{code}]")


def test_contract_error_is_a_configuration_failure(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: Any, **__: Any) -> None:
        raise ContractError("contract crm_deals.contract.json unreadable")

    monkeypatch.setattr(cli, "build", broken)
    code, _, err = _cli(["--data", "sample_data", "--as-of", "2026-11-30", "--out", "o.json"], capsys)
    assert code == errors.EXIT_INTERNAL
    assert err.rstrip().endswith("[RRG-E200]")


def test_write_failure_never_logs_the_os_path(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def denied(*_: Any, **__: Any) -> None:
        raise PermissionError(13, "Permission denied", str(in_tmp / "o.json"))

    monkeypatch.setattr(cli, "write_report", denied)
    code, out, err = _cli(
        ["--data", "sample_data", "--as-of", "2026-11-30", "--out", "o.json", "--log-format", "json"], capsys
    )
    assert code == errors.EXIT_INTERNAL
    assert _json_lines(err)[0]["code"] == "RRG-E300"
    _assert_clean(out + err, in_tmp)


def test_unexpected_error_logs_its_class_only(
    in_tmp: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def crash(*_: Any, **__: Any) -> None:
        raise RuntimeError(f"row content {PII}")

    monkeypatch.setattr(cli, "build", crash)
    monkeypatch.delenv(cli.DEBUG_ENV, raising=False)
    code, out, err = _cli(
        ["--data", "sample_data", "--as-of", "2026-11-30", "--out", "o.json", "--log-format", "json"], capsys
    )
    assert code == errors.EXIT_INTERNAL
    [event] = _json_lines(err)
    assert (event["code"], event["error_class"]) == ("RRG-E900", "RuntimeError")
    _assert_clean(out + err, in_tmp)
    monkeypatch.setenv(cli.DEBUG_ENV, "1")
    code, _, err = _cli(["--data", "sample_data", "--as-of", "2026-11-30", "--out", "o.json"], capsys)
    assert "Traceback" in err, "REVOPS_DEBUG=1 prints the traceback for local debugging"


def test_every_code_is_catalogued_used_and_documented() -> None:
    files = [*(ROOT / "engine").glob("*.py"), *(ROOT / "ops").glob("*.py")]
    sources = "".join(p.read_text(encoding="utf-8") for p in files if p.name != "errors.py")
    used = set(CODE.findall(sources))
    catalogued = set(errors.CATALOGUE)
    assert used <= catalogued, f"codes used but not catalogued: {sorted(used - catalogued)}"
    assert catalogued <= used, f"codes catalogued but never emitted: {sorted(catalogued - used)}"
    assert (ROOT / "docs" / "error-codes.md").read_text(encoding="utf-8") == errors.markdown(), (
        "run: python -m engine.errors > docs/error-codes.md"
    )
    runbook = (ROOT / "docs" / "runbook.md").read_text(encoding="utf-8")
    assert set(CODE.findall(runbook)) <= catalogued
    assert catalogued <= set(CODE.findall(runbook)), "every code needs a runbook entry"


# ---- integrity check: repository ----------------------------------------------------------------
@pytest.fixture
def repo_copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name in ("ui", "sample_data", "blind_test_data"):
        shutil.copytree(ROOT / name, tmp_path / name)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _integrity(args: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, list[dict[str, Any]]]:
    code = integrity.main([*args, "--log-format", "json"])
    return code, _json_lines(capsys.readouterr().err)


def _failed_codes(events: list[dict[str, Any]]) -> set[str]:
    return {e["code"] for e in events if e["event"] == "integrity.failed"}


def test_integrity_passes_on_the_committed_demo(repo_copy: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, events = _integrity([], capsys)
    assert code == 0
    assert events[-1]["message"] == "integrity: all 5 checks passed"


def test_integrity_detects_a_changed_checksum_file(repo_copy: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo_copy / "ui" / "sample_run.json.sha256").write_text("0" * 64 + "  sample_run.json\n", encoding="utf-8")
    code, events = _integrity([], capsys)
    assert code == 1
    assert _failed_codes(events) == {"RRG-E400"}


def test_integrity_detects_an_edited_report(repo_copy: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run = repo_copy / "ui" / "sample_run.json"
    run.write_text(run.read_text(encoding="utf-8").replace('"High"', '"Low"', 1), encoding="utf-8")
    code, events = _integrity([], capsys)
    assert code == 1
    # The file no longer matches its checksum, its seal, nor a fresh run.
    assert _failed_codes(events) == {"RRG-E400", "RRG-E401", "RRG-E402"}


def test_integrity_detects_a_stale_benchmark(repo_copy: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bench = repo_copy / "ui" / "benchmark_blind.json"
    text = bench.read_text(encoding="utf-8")
    bench.write_text(text.replace('"found": ', '"found": 1', 1), encoding="utf-8")
    code, events = _integrity([], capsys)
    assert code == 1
    assert _failed_codes(events) == {"RRG-E402"}
    assert any(e.get("target") == "ui/benchmark_blind.json" for e in events if e["event"] == "integrity.failed")


# ---- integrity check: deployed demo -------------------------------------------------------------
@pytest.fixture
def served(repo_copy: Path) -> Iterator[tuple[str, Path]]:
    """The copied ui/ served with the vercel.json headers, as tools/serve_ui.py does."""
    rules = load_rules(repo_copy / "ui" / "vercel.json")

    class Handler(SimpleHTTPRequestHandler):
        def end_headers(self) -> None:
            for key, value in headers_for(self.path.split("?", 1)[0], rules).items():
                self.send_header(key, value)
            super().end_headers()

        def log_message(self, format: str, *args: object) -> None:
            return

    yield from _serve(partial(Handler, directory=str(repo_copy / "ui")), repo_copy)


class _QuietServer(ThreadingHTTPServer):
    """A client that stops reading (the integrity size cap does) resets the connection mid-write.

    That is the expected outcome, not a server fault: socketserver would print a traceback to stderr,
    which these tests read as JSON log lines. Every other error is still reported.
    """

    def handle_error(self, request: Any, client_address: Any) -> None:
        if isinstance(sys.exc_info()[1], (ConnectionResetError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


def _serve(handler: Any, root: Path) -> Iterator[tuple[str, Path]]:
    server = _QuietServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", root
    finally:
        server.shutdown()
        server.server_close()


def test_integrity_passes_against_a_faithful_deployment(
    served: tuple[str, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    url, _ = served
    code, events = _integrity(["--base-url", url], capsys)
    assert code == 0, _failed_codes(events)
    checked = {e["target"] for e in events if e.get("check") == "content"}
    assert checked == {"/"} | {f"/{name}" for name in integrity.PUBLISHED}


def test_integrity_detects_a_tampered_deployed_file(
    served: tuple[str, Path], capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    url, root = served
    # Serve a different app.js than the repository holds: compare against an untouched ui/ copy.
    shutil.copytree(root / "ui", tmp_path / "repo_ui")
    (root / "ui" / "app.js").write_text("alert(1)\n", encoding="utf-8")
    code, events = _integrity(["--base-url", url, "--ui", "repo_ui"], capsys)
    assert code == 1
    assert _failed_codes(events) == {"RRG-E403"}


def test_integrity_detects_missing_security_headers(repo_copy: Path, capsys: pytest.CaptureFixture[str]) -> None:
    class Bare(SimpleHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

    gen = _serve(partial(Bare, directory=str(repo_copy / "ui")), repo_copy)
    url, _ = next(gen)
    try:
        code, events = _integrity(["--base-url", url], capsys)
    finally:
        gen.close()
    assert code == 1
    assert _failed_codes(events) == {"RRG-E404"}
    headers = {e["header"] for e in events if e["event"] == "integrity.failed"}
    assert {"Content-Security-Policy", "Strict-Transport-Security", "X-Frame-Options"} <= headers


def test_integrity_refuses_redirects_and_reports_unreachable_demo(
    served: tuple[str, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    target, root = served  # a faithful copy: following the redirect would make every check pass

    class Redirect(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(302)
            self.send_header("Location", target + self.path)
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            return

    gen = _serve(Redirect, root)
    url, _ = next(gen)
    try:
        code, events = _integrity(["--base-url", url], capsys)
    finally:
        gen.close()
    assert code == 1
    assert _failed_codes(events) == {"RRG-E405"}
    # Nothing listens on the port any more.
    code, events = _integrity(["--base-url", url], capsys)
    assert _failed_codes(events) == {"RRG-E405"}


def test_integrity_detects_a_weakened_header_value(repo_copy: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rules = load_rules(repo_copy / "ui" / "vercel.json")

    class Weak(SimpleHTTPRequestHandler):
        def end_headers(self) -> None:
            for key, value in headers_for(self.path.split("?", 1)[0], rules).items():
                weak = "default-src *" if key == "Content-Security-Policy" else value
                self.send_header(key, weak)
            super().end_headers()

        def log_message(self, format: str, *args: object) -> None:
            return

    gen = _serve(partial(Weak, directory=str(repo_copy / "ui")), repo_copy)
    url, _ = next(gen)
    try:
        code, events = _integrity(["--base-url", url], capsys)
    finally:
        gen.close()
    assert code == 1
    assert {e["header"] for e in events if e["event"] == "integrity.failed"} == {"Content-Security-Policy"}


@pytest.mark.parametrize(
    "url",
    [
        "http://example.org",
        "ftp://example.org",
        "https://user:pw@example.org",
        "https://example.org/?q=1",
        "https://",
        "file:///etc/passwd",
    ],
)
def test_integrity_only_accepts_plain_https_origins(
    repo_copy: Path, capsys: pytest.CaptureFixture[str], url: str
) -> None:
    code, events = _integrity(["--base-url", url], capsys)
    assert code == errors.EXIT_USAGE
    assert events[0]["code"] == "RRG-E001"


@pytest.mark.parametrize("via_symlink", [False, True])
def test_integrity_refuses_paths_outside_the_working_directory(
    repo_copy: Path, capsys: pytest.CaptureFixture[str], via_symlink: bool
) -> None:
    outside = repo_copy.resolve().parent
    assert outside != repo_copy.resolve()
    assert outside.is_dir()
    assert not outside.is_symlink()
    target = outside
    if via_symlink:
        target = repo_copy / "outside-link"
        target.symlink_to(outside, target_is_directory=True)
    code, events = _integrity(["--ui", str(target)], capsys)
    assert code == errors.EXIT_USAGE
    assert events[0]["code"] == ("RRG-E012" if via_symlink else "RRG-E013")


# ---- scheduled check ----------------------------------------------------------------------------
def test_integrity_workflow_runs_daily_and_on_demand() -> None:
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "integrity.yml").read_text(encoding="utf-8"))
    triggers = wf.get(True, wf.get("on"))
    assert "workflow_dispatch" in triggers
    [schedule] = triggers["schedule"]
    minute, _hour, *rest = schedule["cron"].split()
    assert rest == ["*", "*", "*"], "daily"
    assert minute not in {"0", "30"}, "avoid the congested top and half of the hour"
    text = (ROOT / ".github" / "workflows" / "integrity.yml").read_text(encoding="utf-8")
    assert "python -m ops.integrity" in text
    assert "DEMO_URL: ${{ inputs.base_url || vars.DEMO_URL }}" in text, "the URL reaches the script through env only"
    assert '--base-url "$DEMO_URL"' in text  # quoted, and validated by ops.integrity (https only)


def test_only_the_alert_job_can_write_and_only_on_failure() -> None:
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "integrity.yml").read_text(encoding="utf-8"))
    assert wf["permissions"] == {"contents": "read"}
    assert "permissions" not in wf["jobs"]["integrity"]
    alert = wf["jobs"]["alert"]
    assert alert["permissions"] == {"issues": "write"}
    assert alert["if"] == "failure()"
    assert alert["needs"] == "integrity"
    assert all("uses" not in step for step in alert["steps"]), "no third-party code runs with write access"


def test_network_access_is_confined_to_the_integrity_check() -> None:
    for path in (ROOT / "ops").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if path.name != "integrity.py":
            assert "urllib" not in text, path
            assert "socket" not in text, path
        assert "subprocess" not in text, path


def test_integrity_check_never_writes_files() -> None:
    text = (ROOT / "ops" / "integrity.py").read_text(encoding="utf-8")
    for call in ("write_text", "write_bytes", '"w"', "'w'", "mkdir", "unlink", "rmtree"):
        assert call not in text, call


def test_log_format_is_honoured_even_when_parsing_fails(in_tmp: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = _cli(["--log-format=json", "--as-of", "nope"], capsys)
    assert code == errors.EXIT_USAGE
    assert _json_lines(err)[0]["code"] == "RRG-E001"


def test_integrity_treats_an_unreadable_report_as_a_broken_seal(
    repo_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run = repo_copy / "ui" / "sample_run.json"
    run.write_text("not json\n", encoding="utf-8")
    digest = hashlib.sha256(run.read_bytes()).hexdigest()
    (repo_copy / "ui" / "sample_run.json.sha256").write_text(f"{digest}  sample_run.json\n", encoding="utf-8")
    code, events = _integrity([], capsys)
    assert code == 1
    assert _failed_codes(events) == {"RRG-E401", "RRG-E402"}


def test_integrity_caps_the_size_of_a_response(
    served: tuple[str, Path], capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(integrity, "MAX_RESPONSE_BYTES", 64)
    url, _ = served
    code, events = _integrity(["--base-url", url], capsys)
    assert code == 1
    assert _failed_codes(events) == {"RRG-E405"}
