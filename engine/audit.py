"""Audit trail: SHA-256 fingerprints, report sealing, PII pseudonymization, safe CSV export."""

from __future__ import annotations

import copy
import csv
import hashlib
import json
from pathlib import Path
from typing import Any, NoReturn

from .schema import CONTRACTS_DIR, FILE_ORDER, FORMULA_PREFIXES, load_contract

ENGINE_DIR = Path(__file__).resolve().parent
MIN_SALT_BYTES = 16
REDACTED_FIELDS = {"account_name": "ACCT", "account_executive": "AE"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:  # read-only
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def input_hashes(data_dir: Path) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for name in FILE_ORDER:
        fname = load_contract(name)["file"]
        p = Path(data_dir) / fname
        out[fname] = sha256_file(p) if p.is_file() and not p.is_symlink() else None
    return out


def contract_hashes() -> dict[str, str]:
    return {p.name: sha256_file(p) for p in sorted(CONTRACTS_DIR.glob("*.json"))}


def engine_hash() -> str:
    h = hashlib.sha256()
    for p in sorted(ENGINE_DIR.rglob("*.py")):
        h.update(p.relative_to(ENGINE_DIR).as_posix().encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()


# ---- report sealing -----------------------------------------------------------------------------
def dumps(doc: dict[str, Any]) -> str:
    # allow_nan=False: a NaN or Infinity can never be written (there are no floats anyway)
    return json.dumps(doc, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def _body_hash(doc: dict[str, Any]) -> str:
    body = copy.deepcopy(doc)
    body["audit_trail"]["report_body_sha256"] = ""
    return hashlib.sha256(dumps(body).encode("utf-8")).hexdigest()


def seal(doc: dict[str, Any]) -> dict[str, Any]:
    doc["audit_trail"]["report_body_sha256"] = _body_hash(doc)
    return doc


def verify(text: str) -> bool:
    """True when the report body matches its sealed SHA-256 (no field changed since sealing)."""
    doc: dict[str, Any] = json.loads(text, parse_constant=_reject_constant)
    sealed: str = doc["audit_trail"]["report_body_sha256"]
    return sealed == _body_hash(doc)


def _reject_constant(token: str) -> NoReturn:
    raise ValueError(f"non-standard JSON constant {token!r}")


def write_report(doc: dict[str, Any], out: Path, sidecar: Path | None = None) -> str:
    """Write run.json and a sha256sum-compatible sidecar; return the file digest.

    Bytes are written as is (LF line endings on every OS), so the digest always matches the file.
    """
    data = dumps(doc).encode("utf-8")
    out.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    sidecar = sidecar or out.with_name(out.name + ".sha256")
    sidecar.write_bytes(f"{digest}  {out.name}\n".encode())
    return digest


# ---- pseudonymization ---------------------------------------------------------------------------
def pseudonym(value: str | None, salt: bytes, kind: str) -> str | None:
    if value is None:
        return None
    digest = hashlib.sha256(salt + b"\x1f" + kind.encode() + b"\x1f" + value.encode("utf-8")).hexdigest()
    return f"{REDACTED_FIELDS[kind]}-{digest[:12]}"


def redact(doc: dict[str, Any], salt: bytes) -> dict[str, Any]:
    if len(salt) < MIN_SALT_BYTES:
        raise ValueError(f"the PII salt must be at least {MIN_SALT_BYTES} bytes")
    for f in doc.get("findings", []):
        for kind in REDACTED_FIELDS:
            f[kind] = pseudonym(f.get(kind), salt, kind)
    # A blocked run shows each offending cell. Any cell can hold a name (a value typed in the
    # wrong column), so every value is pseudonymized; file, row and column still locate it.
    for a in doc.get("data_checks", {}).get("anomalies", []):
        if a.get("value") is not None:
            a["value"] = _redacted_value(a["value"], salt)
    doc["privacy"] = {
        "pii_redaction": True,
        "fields": sorted([*REDACTED_FIELDS, "data_checks.anomalies[].value"]),
        "method": "SHA-256(salt, field, value) truncated to 12 hex; the salt is never written to any output",
        "salt_fingerprint": hashlib.sha256(b"revops-salt-fingerprint\x1f" + salt).hexdigest()[:12],
    }
    return doc


def _redacted_value(value: str, salt: bytes) -> str:
    digest = hashlib.sha256(salt + b"\x1fanomaly\x1f" + value.encode("utf-8")).hexdigest()
    return f"REDACTED-{digest[:12]}"


# ---- safe CSV export ----------------------------------------------------------------------------
EXPORT_COLUMNS = (
    "severity",
    "rule_id",
    "owner",
    "entity_type",
    "entity_id",
    "deal_id",
    "account_name",
    "account_executive",
    "amount_at_risk",
    "currency",
    "amount_at_risk_reporting_eur",
    "recommended_action",
)
TEXT_COLUMNS = {"owner", "entity_id", "deal_id", "account_name", "account_executive", "recommended_action"}


def neutralize(value: Any) -> Any:
    """Prefix a quote so a spreadsheet shows the text instead of evaluating a formula."""
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def export_csv(doc: dict[str, Any], path: Path) -> int:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(EXPORT_COLUMNS)
        for row in doc.get("findings", []):
            w.writerow([neutralize(row.get(c)) if c in TEXT_COLUMNS else row.get(c) for c in EXPORT_COLUMNS])
    return len(doc.get("findings", []))
