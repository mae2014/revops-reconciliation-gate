"""Catalogue of every error code the engine and the integrity check can emit.

Each code is stable: it may be documented, searched in logs and cited in the runbook. A code is
never reused for another meaning. `docs/error-codes.md` is generated from this table
(`python -m engine.errors > docs/error-codes.md`) and a test keeps both in sync.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

EXIT_OK, EXIT_BLOCKED, EXIT_USAGE, EXIT_INTERNAL = 0, 1, 2, 3


@dataclass(frozen=True)
class ErrorCode:
    code: str
    exit_code: int
    title: str
    cause: str
    fix: str


_CODES = (
    ErrorCode(
        "RRG-E001",
        EXIT_USAGE,
        "Invalid command-line argument",
        "A required option is missing, an option is unknown, or a value has the wrong format "
        "(for example a date that is not YYYY-MM-DD).",
        "Run the command with --help and correct the argument.",
    ),
    ErrorCode(
        "RRG-E002",
        EXIT_USAGE,
        "PII salt missing or too short",
        "--redact-pii was given without a salt of at least 16 bytes in --pii-salt-file or $REVOPS_PII_SALT.",
        "Generate a random salt (for example `openssl rand -hex 32`), keep it outside the repository "
        "and pass it again. Use the same salt to obtain the same pseudonyms across runs.",
    ),
    ErrorCode(
        "RRG-E011",
        EXIT_USAGE,
        "Path contains '..'",
        "A path option tries to leave its folder through a parent reference.",
        "Pass a path inside the working directory, without '..'.",
    ),
    ErrorCode(
        "RRG-E012",
        EXIT_USAGE,
        "Path is a symbolic link",
        "The path given is itself a symbolic link; a link could redirect reads or writes elsewhere.",
        "Pass the real file or folder instead of the link.",
    ),
    ErrorCode(
        "RRG-E013",
        EXIT_USAGE,
        "Path outside the working directory",
        "An absolute path, or a path that resolves outside the folder the command runs from, was given.",
        "Run the command from the project folder and pass relative paths.",
    ),
    ErrorCode(
        "RRG-E014",
        EXIT_USAGE,
        "Path does not exist",
        "The input folder or salt file is missing.",
        "Check the spelling and the folder the command runs from.",
    ),
    ErrorCode(
        "RRG-E015",
        EXIT_USAGE,
        "Wrong file extension",
        "An output path does not end with the required extension (.json for --out, .csv for --export-csv).",
        "Use the expected extension.",
    ),
    ErrorCode(
        "RRG-E016",
        EXIT_USAGE,
        "Output would overwrite inputs",
        "--out, its .sha256 file or --export-csv points inside the --data folder, contracts/ or engine/. "
        "Writing there could replace an input file or the engine's own configuration.",
        "Write reports to a separate folder, for example output/.",
    ),
    ErrorCode(
        "RRG-E100",
        EXIT_BLOCKED,
        "Inputs blocked by validation",
        "At least one input file breaks its data contract (missing column, bad type, unknown key, "
        "missing FX rate...). No rule was run and no finding was produced: the engine fails closed.",
        "Read data_checks.anomalies in the report: each anomaly names the file, row, column and what was "
        "expected. Fix the source export and run again; never edit the contract to make data pass.",
    ),
    ErrorCode(
        "RRG-E200",
        EXIT_INTERNAL,
        "Data contract unreadable or invalid",
        "A file in contracts/ is missing, is not valid JSON, or declares a rule or type the engine "
        "does not implement. Contracts are part of the release and should never change at run time.",
        "Restore contracts/ from the release (`git checkout -- contracts/`) and compare its SHA-256 "
        "with audit_trail.contracts of a known good report.",
    ),
    ErrorCode(
        "RRG-E300",
        EXIT_INTERNAL,
        "File could not be read or written",
        "The salt file could not be read, or the report or CSV could not be written (disk full, "
        "read-only folder, permission denied). Only the error class is logged, never the OS path.",
        "Free space or choose a writable output folder inside the working directory, then run again.",
    ),
    ErrorCode(
        "RRG-E400",
        EXIT_BLOCKED,
        "Report does not match its checksum file",
        "The SHA-256 of a report differs from its .sha256 sidecar: the file was modified or truncated "
        "after it was written.",
        "Treat the report as untrusted. Regenerate it from the inputs (`make ui-sync` for the demo).",
    ),
    ErrorCode(
        "RRG-E401",
        EXIT_BLOCKED,
        "Report seal broken",
        "The report body no longer matches audit_trail.report_body_sha256: a field was edited after sealing.",
        "Treat the report as untrusted and regenerate it from the inputs.",
    ),
    ErrorCode(
        "RRG-E402",
        EXIT_BLOCKED,
        "Demo files drifted from the engine",
        "Regenerating the demo report or a benchmark from the committed data gives different bytes than "
        "the files in ui/: the engine, the contracts or the data changed without `make ui-sync`.",
        "Run `make ui-sync`, review the diff, and commit it through a pull request.",
    ),
    ErrorCode(
        "RRG-E403",
        EXIT_BLOCKED,
        "Live demo serves different files",
        "A file downloaded from the deployed demo differs from the same file in the repository: the "
        "deployment is stale, or was altered outside the pipeline.",
        "Redeploy from main. If main is already deployed, follow the 'compromised deployment' procedure "
        "in docs/runbook.md.",
    ),
    ErrorCode(
        "RRG-E404",
        EXIT_BLOCKED,
        "Live security headers drifted",
        "A response from the deployed demo lacks a security header declared in ui/vercel.json, or "
        "carries a different value.",
        "Check the Vercel project settings (root directory ui) and redeploy; see docs/runbook.md.",
    ),
    ErrorCode(
        "RRG-E405",
        EXIT_BLOCKED,
        "Live demo unreachable",
        "The deployed demo did not answer with HTTP 200 within the time limit, or redirected elsewhere.",
        "Check the Vercel status page and the project's latest deployment; see docs/runbook.md.",
    ),
    ErrorCode(
        "RRG-E900",
        EXIT_INTERNAL,
        "Unexpected internal error",
        "A defect in the engine. Only the error class is logged, never the data being processed.",
        "Rerun with REVOPS_DEBUG=1 to print the traceback locally, then open a private security "
        "advisory or an issue without attaching real data.",
    ),
)

CATALOGUE: dict[str, ErrorCode] = {c.code: c for c in _CODES}


def markdown() -> str:
    lines = [
        "# Error codes",
        "",
        "Generated from `engine/errors.py` by `python -m engine.errors > docs/error-codes.md`; a test "
        "fails if the two differ. Codes are stable and never reused.",
        "",
        "Exit codes: `0` success, `1` blocked (inputs fail validation, or an integrity check fails), "
        "`2` usage error or unsafe path, `3` internal or configuration error.",
        "",
        "| Code | Exit | Meaning | Cause | What to do |",
        "| --- | --- | --- | --- | --- |",
    ]
    lines += [f"| `{c.code}` | {c.exit_code} | {c.title} | {c.cause} | {c.fix} |" for c in _CODES]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.stdout.write(markdown())
