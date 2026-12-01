"""Structured run events: human-readable lines, or one JSON object per line for log collectors.

Privacy contract (tested in tests/test_operations.py):
- only the fields listed in ALLOWED_FIELDS can be emitted; anything else is a programming error;
- no field carries a value read from the input rows (account names, executives, amounts);
  a validation anomaly is logged by file, row, column and expectation, never by its value;
- paths appear as typed on the command line, never resolved to absolute paths;
- the PII salt is never passed to this module.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from typing import Any, TextIO

FORMATS = ("text", "json")
ALLOWED_FIELDS = frozenset(
    {
        # run context
        "as_of",
        "status",
        "duration_ms",
        "report",
        "report_sha256",
        "report_body_sha256",
        "engine_sha256",
        # results
        "findings",
        "by_severity",
        "anomalies",
        # one validation anomaly (no value)
        "file",
        "row",
        "column",
        "expected",
        # failures
        "exit_code",
        "error_class",
        # integrity checks
        "check",
        "target",
        "header",
    }
)


class EventLog:
    """Text mode: info lines on stdout, errors on stderr. JSON mode: every event on stderr."""

    def __init__(self, fmt: str = "text", out: TextIO | None = None, err: TextIO | None = None) -> None:
        if fmt not in FORMATS:
            raise ValueError(f"log format must be one of {FORMATS}")
        self.fmt = fmt
        self.out = out if out is not None else sys.stdout
        self.err = err if err is not None else sys.stderr

    def emit(
        self,
        level: str,
        event: str,
        message: str,
        *,
        code: str | None = None,
        text: str | None = None,
        **fields: Any,
    ) -> None:
        """Write one event. `text` replaces `message` in text mode only (for a terminal-friendly line)."""
        unknown = set(fields) - ALLOWED_FIELDS
        if unknown:
            raise ValueError(f"field(s) not allowed in logs: {sorted(unknown)}")
        if self.fmt == "json":
            record = {
                "ts": datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                "level": level,
                "event": event,
                "code": code,
                "message": message,
                **fields,
            }
            stream = self.err
            line = json.dumps(record, ensure_ascii=False, allow_nan=False)
        else:
            stream = self.out if level == "info" else self.err
            line = (message if text is None else text) + (f" [{code}]" if code else "")
        stream.write(line + "\n")
        stream.flush()

    def record_info(self, event: str, message: str, *, text: str | None = None, **fields: Any) -> None:
        self.emit("info", event, message, text=text, **fields)

    def record_error(self, event: str, message: str, *, code: str, text: str | None = None, **fields: Any) -> None:
        self.emit("error", event, message, code=code, text=text, **fields)
