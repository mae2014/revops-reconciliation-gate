"""Command line entry point.

    python -m engine.cli --data sample_data --as-of 2026-11-30 --out output/run.json
    python -m engine.cli ... --redact-pii --pii-salt-file secrets/salt.txt --export-csv output/findings.csv
    python -m engine.cli ... --log-format json      # one JSON event per line on stderr

Exit codes: 0 report produced, 1 inputs blocked by validation (fail-closed), 2 usage or unsafe path,
3 internal or configuration error. Every failure carries a code from engine/errors.py.
All paths must stay inside the working directory.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import traceback
from datetime import date
from pathlib import Path
from typing import NoReturn

from .audit import ENGINE_DIR, MIN_SALT_BYTES, export_csv, write_report
from .errors import EXIT_BLOCKED, EXIT_INTERNAL, EXIT_OK, EXIT_USAGE
from .events import FORMATS, EventLog
from .paths import UnsafePathError, safe_path
from .report import build
from .schema import CONTRACTS_DIR, ContractError

SALT_ENV = "REVOPS_PII_SALT"
DEBUG_ENV = "REVOPS_DEBUG"
MAX_ANOMALY_LINES = 20

__all__ = ["EXIT_BLOCKED", "EXIT_INTERNAL", "EXIT_OK", "EXIT_USAGE", "UsageError", "main"]


class UsageError(ValueError):
    """A command-line argument is invalid (exit code 2)."""

    def __init__(self, message: str, code: str = "RRG-E001") -> None:
        super().__init__(message)
        self.code = code


class _Parser(argparse.ArgumentParser):
    """argparse exits on its own; raise instead so the error is logged with its code."""

    def error(self, message: str) -> NoReturn:
        raise UsageError(message)


def _iso_date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected YYYY-MM-DD") from exc


def _salt(args: argparse.Namespace) -> bytes:
    if args.pii_salt_file:
        p = safe_path(args.pii_salt_file, kind="--pii-salt-file", must_exist=True)
        with p.open("rb") as f:
            salt = f.read().strip()
    else:
        salt = os.environ.get(SALT_ENV, "").encode("utf-8")
    if len(salt) < MIN_SALT_BYTES:
        raise UsageError(
            f"--redact-pii needs a salt of at least {MIN_SALT_BYTES} bytes (--pii-salt-file or ${SALT_ENV})",
            "RRG-E002",
        )
    return salt


def _refuse_overwriting_inputs(data: Path, outputs: list[Path]) -> None:
    """Outputs may never land in the input folder or in the engine's own contracts and code."""
    protected = (data, CONTRACTS_DIR, ENGINE_DIR)
    for path in outputs:
        for folder in protected:
            if path == folder or folder in path.parents:
                raise UsageError(
                    "an output path points inside the input data folder, contracts/ or engine/; "
                    "write reports to a separate folder such as output/",
                    "RRG-E016",
                )


def _parser() -> _Parser:
    ap = _Parser(prog="engine.cli", description="RevOps Reconciliation Gate")
    ap.add_argument("--data", required=True, help="folder holding the 5 input CSV files")
    ap.add_argument("--as-of", required=True, type=_iso_date, help="reference date, YYYY-MM-DD")
    ap.add_argument("--out", required=True, help="path of the run.json to write")
    ap.add_argument("--redact-pii", action="store_true", help="pseudonymize account_name and account_executive")
    ap.add_argument("--pii-salt-file", help=f"file holding the salt (else ${SALT_ENV})")
    ap.add_argument("--export-csv", help="also write the findings register as a formula-safe CSV")
    ap.add_argument("--log-format", choices=FORMATS, default="text", help="text (default) or json lines")
    return ap


def _log_format(argv: list[str]) -> str:
    """Read --log-format before full parsing, so even argument errors are logged in the chosen format."""
    for i, arg in enumerate(argv):
        if arg == "--log-format" and i + 1 < len(argv) and argv[i + 1] in FORMATS:
            return argv[i + 1]
        if arg.startswith("--log-format=") and arg.split("=", 1)[1] in FORMATS:
            return arg.split("=", 1)[1]
    return "text"


def _fail(log: EventLog, code: str, exit_code: int, message: str) -> int:
    log.record_error("run.failed", message, code=code, text=f"error: {message}", exit_code=exit_code)
    return exit_code


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    log = EventLog(_log_format(argv))
    started = time.perf_counter()
    try:
        return _run(argv, log, started)
    except UsageError as exc:
        return _fail(log, exc.code, EXIT_USAGE, str(exc))
    except UnsafePathError as exc:
        return _fail(log, exc.code, EXIT_USAGE, str(exc))
    except ContractError as exc:
        return _fail(log, "RRG-E200", EXIT_INTERNAL, str(exc))
    except OSError as exc:
        # The OS message can contain an absolute path: log the error class only.
        return _fail(log, "RRG-E300", EXIT_INTERNAL, f"could not read or write a file ({type(exc).__name__})")
    except Exception as exc:
        if os.environ.get(DEBUG_ENV) == "1":
            traceback.print_exc()
        log.record_error(
            "run.failed",
            "unexpected internal error",
            code="RRG-E900",
            text=f"error: unexpected internal error ({type(exc).__name__}); set {DEBUG_ENV}=1 for the traceback",
            exit_code=EXIT_INTERNAL,
            error_class=type(exc).__name__,
        )
        return EXIT_INTERNAL


def _run(argv: list[str], log: EventLog, started: float) -> int:
    args = _parser().parse_args(argv)
    data = safe_path(args.data, kind="--data", must_exist=True)
    out = safe_path(args.out, kind="--out", suffix=".json")
    # The checksum file is written too: it gets the same checks (no symlink, inside the cwd).
    sidecar = safe_path(args.out + ".sha256", kind="--out checksum", suffix=".sha256")
    csv_out = safe_path(args.export_csv, kind="--export-csv", suffix=".csv") if args.export_csv else None
    _refuse_overwriting_inputs(data, [p for p in (out, sidecar, csv_out) if p is not None])
    salt = _salt(args) if args.redact_pii else None

    doc = build(data, args.as_of, pii_salt=salt)
    out.parent.mkdir(parents=True, exist_ok=True)
    digest = write_report(doc, out, sidecar)
    if csv_out:
        csv_out.parent.mkdir(parents=True, exist_ok=True)
        export_csv(doc, csv_out)
    shown = args.out  # as typed: never print a resolved absolute path
    trail = doc["audit_trail"]
    context = {
        "as_of": args.as_of.isoformat(),
        "report": shown,
        "report_sha256": digest,
        "report_body_sha256": trail["report_body_sha256"],
        "engine_sha256": trail["engine_source"],
        "duration_ms": round((time.perf_counter() - started) * 1000),
    }
    if doc["status"] == "blocked":
        anomalies = doc["data_checks"]["anomalies"]
        n = len(anomalies)
        message = f"BLOCKED: {n} validation anomal{'y' if n == 1 else 'ies'}; no rule was run. See {shown}"
        log.record_error("run.blocked", message, code="RRG-E100", status="blocked", anomalies=n, **context)
        for a in anomalies[:MAX_ANOMALY_LINES]:
            # The offending value is in the report only, never in logs (it may be personal data).
            where = f"{a['file']} row {a['row']} [{a['column']}]"
            log.emit(
                "error",
                "validation.anomaly",
                f"{where}: expected {a['expected']}",
                text=f"  {where}: expected {a['expected']}",
                file=a["file"],
                row=a["row"],
                column=a["column"],
                expected=a["expected"],
            )
        return EXIT_BLOCKED
    s = doc["summary"]
    sev = s["by_severity"]
    message = (
        f"{doc['data_checks']['label']} | findings: {s['findings']} (High {sev['High']}, "
        f"Medium {sev['Medium']}, Low {sev['Low']}) -> {shown} (sha256 {digest[:16]}…)"
    )
    log.record_info("run.completed", message, status=doc["status"], findings=s["findings"], by_severity=sev, **context)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
