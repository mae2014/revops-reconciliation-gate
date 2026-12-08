"""Integrity check of the demo: run daily by .github/workflows/integrity.yml and by `make integrity`.

    python -m ops.integrity                                   # repository checks only
    python -m ops.integrity --base-url https://<demo-host>    # plus the deployed demo

Repository checks
  RRG-E400  ui/sample_run.json matches ui/sample_run.json.sha256
  RRG-E401  its sealed body hash (audit_trail.report_body_sha256) still matches its content
  RRG-E402  regenerating the report and both benchmarks from the committed data gives the same bytes
Deployed demo checks (only with --base-url)
  RRG-E405  every published file answers HTTP 200 without redirect
  RRG-E403  every published file is byte-identical to the repository copy
  RRG-E404  every response carries the security headers declared in ui/vercel.json, with the same value

Exit codes: 0 all checks passed, 1 at least one check failed, 2 usage error.
The check only reads: it never writes a file and never sends data anywhere.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, NoReturn
from urllib.parse import urlsplit

from engine.audit import dumps, verify
from engine.benchmark import score
from engine.errors import EXIT_BLOCKED, EXIT_OK, EXIT_USAGE
from engine.events import FORMATS, EventLog
from engine.paths import UnsafePathError, safe_path
from engine.report import build

from .headers import UI_DIR, Rules, headers_for, load_rules

DEFAULT_AS_OF = date(2026, 11, 30)
# Every file the demo serves. index.html is also served at "/".
PUBLISHED = (
    "index.html",
    "app.js",
    "styles.css",
    "favicon.svg",
    "sample_run.json",
    "sample_run.json.sha256",
    "benchmark_sample.json",
    "benchmark_blind.json",
    "fonts/Urbanist.woff2",
    "fonts/Geist.woff2",
    "fonts/GeistMono.woff2",
    "fonts/Urbanist-OFL.txt",
    "fonts/Geist-OFL.txt",
    "fonts/GeistMono-OFL.txt",
)
TIMEOUT_SECONDS = 15
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


@dataclass
class Result:
    failures: list[str] = field(default_factory=list)
    passed: int = 0


class _Checker:
    def __init__(self, log: EventLog) -> None:
        self.log = log
        self.result = Result()

    def ok(self, check: str, target: str) -> None:
        self.result.passed += 1
        self.log.record_info("integrity.ok", f"ok   {check}: {target}", check=check, target=target)

    def fail(self, code: str, check: str, target: str, message: str, **extra: Any) -> None:
        self.result.failures.append(code)
        self.log.record_error(
            "integrity.failed",
            f"{check}: {target}: {message}",
            code=code,
            text=f"FAIL {check}: {target}: {message}",
            check=check,
            target=target,
            **extra,
        )


# ---- repository checks --------------------------------------------------------------------------
def check_repository(c: _Checker, ui: Path, sample: Path, blind: Path, as_of: date) -> None:
    run_path = ui / "sample_run.json"
    run_bytes = run_path.read_bytes()
    sidecar = (ui / "sample_run.json.sha256").read_text(encoding="utf-8").split()
    if sidecar[:2] == [hashlib.sha256(run_bytes).hexdigest(), "sample_run.json"]:
        c.ok("checksum", "ui/sample_run.json")
    else:
        c.fail("RRG-E400", "checksum", "ui/sample_run.json", "SHA-256 differs from ui/sample_run.json.sha256")

    try:
        sealed = verify(run_bytes.decode("utf-8"))
    except (ValueError, KeyError, TypeError):
        sealed = False
    if sealed:
        c.ok("seal", "ui/sample_run.json")
    else:
        c.fail("RRG-E401", "seal", "ui/sample_run.json", "report body does not match its sealed hash")

    expected = {
        "ui/sample_run.json": dumps(build(sample, as_of)),
        "ui/benchmark_sample.json": dumps(score(sample)),
        "ui/benchmark_blind.json": dumps(score(blind)),
    }
    for name, text in expected.items():
        if (ui / Path(name).name).read_text(encoding="utf-8") == text:
            c.ok("drift", name)
        else:
            c.fail("RRG-E402", "drift", name, "differs from a fresh run on the committed data (run make ui-sync)")


# ---- deployed demo checks -----------------------------------------------------------------------
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> NoReturn:
        raise urllib.error.URLError("redirect refused: the demo must answer directly")


def validate_base_url(url: str) -> str:
    parts = urlsplit(url)
    local = parts.hostname in LOCAL_HOSTS
    if parts.scheme != "https" and not (parts.scheme == "http" and local):
        raise ValueError("--base-url must use https (http is accepted for localhost only)")
    if not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("--base-url must be a plain origin such as https://example.org")
    return url.rstrip("/")


def fetch(url: str) -> tuple[int, dict[str, str], bytes]:
    """GET without cookies, credentials or redirects; body capped at MAX_RESPONSE_BYTES."""
    opener = urllib.request.build_opener(_NoRedirect)
    request = urllib.request.Request(url, headers={"User-Agent": "revops-integrity-check/1"})  # noqa: S310
    with opener.open(request, timeout=TIMEOUT_SECONDS) as response:  # scheme checked in validate_base_url
        body = response.read(MAX_RESPONSE_BYTES + 1)
        headers = {k.lower(): v for k, v in response.headers.items()}
        return response.status, headers, body


def check_deployment(c: _Checker, base: str, ui: Path, rules: Rules) -> None:
    targets = [("/", ui / "index.html")] + [(f"/{name}", ui / name) for name in PUBLISHED]
    for path, local in targets:
        url = base + path
        try:
            status, headers, body = fetch(url)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            c.fail("RRG-E405", "reachable", path, f"no answer ({type(exc).__name__})")
            continue
        if status != 200 or len(body) > MAX_RESPONSE_BYTES:
            c.fail("RRG-E405", "reachable", path, f"HTTP {status}")
            continue
        if body == local.read_bytes():
            c.ok("content", path)
        else:
            c.fail("RRG-E403", "content", path, "differs from the repository copy")
        drift = [key for key, value in sorted(headers_for(path, rules).items()) if headers.get(key.lower()) != value]
        if drift:
            for key in drift:
                c.fail("RRG-E404", "headers", path, f"{key} missing or different", header=key)
        else:
            c.ok("headers", path)


# ---- command line -------------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="ops.integrity", description="Integrity check of the demo")
    ap.add_argument("--ui", default="ui")
    ap.add_argument("--data", default="sample_data")
    ap.add_argument("--blind", default="blind_test_data")
    ap.add_argument("--as-of", type=date.fromisoformat, default=DEFAULT_AS_OF)
    ap.add_argument("--base-url", help="origin of the deployed demo, for example https://example.org")
    ap.add_argument("--log-format", choices=FORMATS, default="text")
    args = ap.parse_args(argv)
    log = EventLog(args.log_format)
    try:
        ui = safe_path(args.ui, kind="--ui", must_exist=True)
        sample = safe_path(args.data, kind="--data", must_exist=True)
        blind = safe_path(args.blind, kind="--blind", must_exist=True)
        base = validate_base_url(args.base_url) if args.base_url else None
    except UnsafePathError as exc:
        log.record_error("run.failed", str(exc), code=exc.code, text=f"error: {exc}", exit_code=EXIT_USAGE)
        return EXIT_USAGE
    except ValueError as exc:
        log.record_error("run.failed", str(exc), code="RRG-E001", text=f"error: {exc}", exit_code=EXIT_USAGE)
        return EXIT_USAGE

    c = _Checker(log)
    check_repository(c, ui, sample, blind, args.as_of)
    if base:
        check_deployment(c, base, ui, load_rules(ui / "vercel.json"))
    failed = len(c.result.failures)
    if failed:
        log.record_error(
            "integrity.summary",
            f"integrity: {failed} check(s) failed, {c.result.passed} passed",
            code=c.result.failures[0],
            exit_code=EXIT_BLOCKED,
        )
        return EXIT_BLOCKED
    log.record_info("integrity.summary", f"integrity: all {c.result.passed} checks passed", exit_code=EXIT_OK)
    return EXIT_OK


__all__ = ["PUBLISHED", "UI_DIR", "check_deployment", "check_repository", "fetch", "main", "validate_base_url"]

if __name__ == "__main__":
    sys.exit(main())
