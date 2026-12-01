"""Command line entry point.

    python -m engine.cli --data sample_data --as-of 2026-11-30 --out output/run.json
    python -m engine.cli ... --redact-pii --pii-salt-file secrets/salt.txt --export-csv output/findings.csv

Exit codes: 0 report produced, 1 inputs blocked by validation (fail-closed), 2 usage or unsafe path.
All paths must stay inside the working directory.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import date

from .audit import MIN_SALT_BYTES, export_csv, write_report
from .paths import UnsafePathError, safe_path
from .report import build

EXIT_OK, EXIT_BLOCKED, EXIT_USAGE = 0, 1, 2
SALT_ENV = "REVOPS_PII_SALT"


def _iso_date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected YYYY-MM-DD") from exc


class UsageError(ValueError):
    """A command-line argument is invalid (exit code 2)."""


def _salt(args: argparse.Namespace) -> bytes:
    if args.pii_salt_file:
        p = safe_path(args.pii_salt_file, kind="--pii-salt-file", must_exist=True)
        with p.open("rb") as f:
            salt = f.read().strip()
    else:
        salt = os.environ.get(SALT_ENV, "").encode("utf-8")
    if len(salt) < MIN_SALT_BYTES:
        raise UsageError(
            f"--redact-pii needs a salt of at least {MIN_SALT_BYTES} bytes (--pii-salt-file or ${SALT_ENV})"
        )
    return salt


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="engine.cli", description="RevOps Reconciliation Gate")
    ap.add_argument("--data", required=True, help="folder holding the 5 input CSV files")
    ap.add_argument("--as-of", required=True, type=_iso_date, help="reference date, YYYY-MM-DD")
    ap.add_argument("--out", required=True, help="path of the run.json to write")
    ap.add_argument("--redact-pii", action="store_true", help="pseudonymize account_name and account_executive")
    ap.add_argument("--pii-salt-file", help=f"file holding the salt (else ${SALT_ENV})")
    ap.add_argument("--export-csv", help="also write the findings register as a formula-safe CSV")
    args = ap.parse_args(argv)

    try:
        data = safe_path(args.data, kind="--data", must_exist=True)
        out = safe_path(args.out, kind="--out", suffix=".json")
        csv_out = safe_path(args.export_csv, kind="--export-csv", suffix=".csv") if args.export_csv else None
        salt = _salt(args) if args.redact_pii else None
    except (UnsafePathError, UsageError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE

    doc = build(data, args.as_of, pii_salt=salt)
    out.parent.mkdir(parents=True, exist_ok=True)
    digest = write_report(doc, out)
    if csv_out:
        csv_out.parent.mkdir(parents=True, exist_ok=True)
        export_csv(doc, csv_out)
    shown = args.out  # as typed: never print a resolved absolute path
    if doc["status"] == "blocked":
        n = len(doc["data_checks"]["anomalies"])
        print(
            f"BLOCKED: {n} validation anomal{'y' if n == 1 else 'ies'}; no rule was run. See {shown}", file=sys.stderr
        )
        for a in doc["data_checks"]["anomalies"][:20]:
            print(
                f"  {a['file']} row {a['row']} [{a['column']}] {a['value']!r}: expected {a['expected']}",
                file=sys.stderr,
            )
        return EXIT_BLOCKED
    s = doc["summary"]
    print(
        f"{doc['data_checks']['label']} | findings: {s['findings']} (High {s['by_severity']['High']}, "
        f"Medium {s['by_severity']['Medium']}, Low {s['by_severity']['Low']}) -> {shown} (sha256 {digest[:16]}…)"
    )
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
