"""Command line entry point.

    python -m engine.cli --data sample_data --as-of 2026-11-30 --out output/run.json

Exit codes: 0 report produced, 1 input blocked by schema validation, 2 usage error.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from .report import build, dumps

EXIT_OK, EXIT_BLOCKED = 0, 1


def _iso_date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected YYYY-MM-DD") from exc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="engine.cli", description="RevOps Reconciliation Gate")
    ap.add_argument("--data", required=True, type=Path, help="folder holding the 4 input CSV files")
    ap.add_argument("--as-of", required=True, type=_iso_date, help="reference date, YYYY-MM-DD")
    ap.add_argument("--out", required=True, type=Path, help="path of the run.json to write")
    args = ap.parse_args(argv)

    doc = build(args.data, args.as_of)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(dumps(doc), encoding="utf-8")
    if doc["status"] == "blocked":
        n = len(doc["data_checks"]["anomalies"])
        print(f"BLOCKED: {n} schema anomal{'y' if n == 1 else 'ies'}; no rule was run. See {args.out}",
              file=sys.stderr)
        for a in doc["data_checks"]["anomalies"][:20]:
            print(f"  {a['file']} row {a['row']} [{a['column']}] {a['value']!r}: expected {a['expected']}",
                  file=sys.stderr)
        return EXIT_BLOCKED
    s = doc["summary"]
    print(f"{doc['data_checks']['label']} | findings: {s['findings']} "
          f"(High {s['by_severity']['High']}, Medium {s['by_severity']['Medium']}, Low {s['by_severity']['Low']})"
          f" -> {args.out}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
