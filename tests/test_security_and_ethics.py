"""AppSec and governance guarantees: injection, traversal, resource limits, integrity, privacy."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import pytest

from engine import schema
from engine.audit import dumps, export_csv, neutralize, pseudonym, redact, verify
from engine.cli import main
from engine.report import build
from engine.schema import ContractError, load_contract, load_dataset

from .conftest import AS_OF, ROOT, SAMPLE, edit_csv, sample_manifest

SALT = "a-secret-salt-of-32-bytes-123456"


def anomalies(folder):
    ds, errs = load_dataset(folder)
    assert ds is None
    return [e.to_dict() for e in errs]


# ---------------------------------------------------------------------------------- CSV injection
@pytest.mark.parametrize("payload", ["=CMD|' /C calc'!A0", "+SUM(1,2)", "-2+3", '@HYPERLINK("x")', "\t=1+1", "\r=1+1"])
def test_formula_injection_rejected_at_input(sample_copy, payload):
    edit_csv(sample_copy / "crm_deals.csv", lambda h, rows: rows[0].update(account_name=payload))
    (e,) = [a for a in anomalies(sample_copy) if a["column"] == "account_name"]
    assert e["expected"].startswith("text not starting with =")


def test_formula_injection_rejected_in_owner_and_billing_name(sample_copy):
    edit_csv(sample_copy / "crm_deals.csv", lambda h, rows: rows[0].update(owner="=1+1"))
    edit_csv(sample_copy / "billing_invoices.csv", lambda h, rows: rows[0].update(account_name="@SUM(A1)"))
    cols = {(a["file"], a["column"]) for a in anomalies(sample_copy)}
    assert {("crm_deals.csv", "owner"), ("billing_invoices.csv", "account_name")} <= cols


def test_export_neutralizes_formulas_even_if_they_reach_the_report(tmp_path):
    doc = build(SAMPLE, AS_OF)
    doc["findings"][0]["account_name"] = "=CMD|' /C calc'!A0"
    doc["findings"][1]["recommended_action"] = '@HYPERLINK("http://x")'
    out = tmp_path / "f.csv"
    assert export_csv(doc, out) == sample_manifest()["counts"]["expected_findings"]
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert rows[0]["account_name"] == "'=CMD|' /C calc'!A0"
    assert rows[1]["recommended_action"].startswith("'@")
    assert all(not r[c].startswith(("=", "+", "-", "@")) for r in rows for c in r if r[c])
    assert neutralize("Acme Ltd") == "Acme Ltd"
    assert neutralize(None) is None


# --------------------------------------------------------------------------------- path traversal
@pytest.mark.parametrize(
    "args",
    [
        ["--data", "../sample_data", "--out", "run.json"],
        ["--data", "sample_data", "--out", "../run.json"],
        ["--data", "sample_data", "--out", "out/../../run.json"],
        ["--data", "/etc", "--out", "run.json"],
        ["--data", "sample_data", "--out", "/tmp/run.json"],
        ["--data", "sample_data", "--out", "run.txt"],
        ["--data", "missing_dir", "--out", "run.json"],
    ],
)
def test_cli_refuses_unsafe_paths(in_tmp, capsys, args):
    assert main([*args[:2], "--as-of", "2026-11-30", *args[2:]]) == 2
    err = capsys.readouterr().err
    assert err.startswith("error: ")
    assert str(in_tmp) not in err
    assert not (in_tmp.parent / "run.json").exists()


def test_cli_refuses_symlinked_data_folder(in_tmp):
    (in_tmp / "link").symlink_to(in_tmp / "sample_data")
    assert main(["--data", "link", "--as-of", "2026-11-30", "--out", "run.json"]) == 2


def test_symlinked_input_file_is_rejected(sample_copy, tmp_path):
    real = tmp_path / "elsewhere.csv"
    (sample_copy / "fx_rates.csv").rename(real)
    (sample_copy / "fx_rates.csv").symlink_to(real)
    assert {
        "file": "fx_rates.csv",
        "row": None,
        "column": None,
        "value": None,
        "expected": "a regular file, not a symbolic link",
    } in anomalies(sample_copy)


# ------------------------------------------------------------------------------- resource limits
def test_oversized_file_is_rejected_before_parsing(sample_copy, monkeypatch):
    monkeypatch.setattr(schema, "MAX_FILE_BYTES", 1024)
    errs = [a for a in anomalies(sample_copy) if a["expected"] == "a file of at most 1024 bytes"]
    assert {a["file"] for a in errs} >= {"billing_invoices.csv", "fx_rates.csv"}


def test_too_many_rows_is_rejected(sample_copy, monkeypatch):
    monkeypatch.setattr(schema, "MAX_DATA_ROWS", 10)
    assert any(a["file"] == "crm_deals.csv" and a["expected"] == "at most 10 data rows" for a in anomalies(sample_copy))


def test_default_limits_are_50_mb_and_250k_rows():
    assert schema.MAX_FILE_BYTES == 50 * 1024 * 1024
    assert schema.MAX_DATA_ROWS == 250_000


# ----------------------------------------------------------------------------- JSON hardening
@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity"])
def test_non_standard_json_constants_are_rejected(tmp_path, token):
    text = (ROOT / "contracts" / "crm_deals.contract.json").read_text(encoding="utf-8")
    (tmp_path / "crm_deals.contract.json").write_text(
        text.replace('"version": "1.1.0"', f'"version": {token}'), encoding="utf-8"
    )
    with pytest.raises(ContractError):
        load_contract("crm_deals", tmp_path)
    with pytest.raises(ValueError, match="non-standard JSON constant"):
        verify(json.dumps({"audit_trail": {"report_body_sha256": ""}, "x": token}).replace(f'"{token}"', token))


def test_report_cannot_contain_nan():
    with pytest.raises(ValueError, match="not JSON compliant"):
        dumps({"x": float("nan")})


def test_errors_never_expose_absolute_paths(sample_copy):
    edit_csv(sample_copy / "crm_deals.csv", lambda h, rows: rows[0].update(stage="won"))
    doc = build(sample_copy, AS_OF)
    assert doc["status"] == "blocked"
    assert str(sample_copy) not in json.dumps(doc)
    assert "/" not in doc["data_checks"]["anomalies"][0]["file"]


# ---------------------------------------------------------------------------------- integrity
def test_sha256_fingerprints_and_sealed_report(in_tmp):
    assert main(["--data", "sample_data", "--as-of", "2026-11-30", "--out", "out/run.json"]) == 0
    text = (in_tmp / "out" / "run.json").read_text(encoding="utf-8")
    doc = json.loads(text)
    trail = doc["audit_trail"]
    for name in ("crm_deals.csv", "billing_invoices.csv", "bank_settlements.csv", "revops_policy.csv", "fx_rates.csv"):
        assert trail["inputs"][name] == hashlib.sha256((in_tmp / "sample_data" / name).read_bytes()).hexdigest()
    assert set(trail["contracts"]) == {p.name for p in (ROOT / "contracts").glob("*.json")}
    assert len(trail["engine_source"]) == 64
    assert verify(text)
    sidecar = (in_tmp / "out" / "run.json.sha256").read_text(encoding="utf-8")
    assert sidecar == f"{hashlib.sha256(text.encode()).hexdigest()}  run.json\n"
    assert str(in_tmp) not in text


def test_tampering_breaks_the_seal(in_tmp):
    main(["--data", "sample_data", "--as-of", "2026-11-30", "--out", "run.json"])
    doc = json.loads((in_tmp / "run.json").read_text(encoding="utf-8"))
    doc["findings"][0]["amount_at_risk"] = "1.00"
    assert not verify(json.dumps(doc))


def test_changing_one_input_byte_changes_its_fingerprint(sample_copy):
    before = build(sample_copy, AS_OF)["audit_trail"]["inputs"]["revops_policy.csv"]
    edit_csv(sample_copy / "revops_policy.csv", lambda h, rows: rows[0].update(description="changed"))
    assert build(sample_copy, AS_OF)["audit_trail"]["inputs"]["revops_policy.csv"] != before


def test_inputs_opened_read_only_and_data_folder_untouched(sample_copy, monkeypatch):
    def snapshot():
        return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in sample_copy.iterdir()}

    before = snapshot()
    modes = []
    original = Path.open

    def spy(self, mode="r", *args, **kwargs):
        if self.parent == sample_copy:
            modes.append(mode)
        return original(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", spy)
    build(sample_copy, AS_OF)
    assert modes
    assert set(modes) <= {"r", "rb"}
    assert snapshot() == before


# ------------------------------------------------------------------------------------- privacy
def _run_redacted(in_tmp, salt: str, out: str) -> dict:
    (in_tmp / "salt.txt").write_text(salt + "\n", encoding="utf-8")
    assert (
        main(
            [
                "--data",
                "sample_data",
                "--as-of",
                "2026-11-30",
                "--out",
                out,
                "--redact-pii",
                "--pii-salt-file",
                "salt.txt",
            ]
        )
        == 0
    )
    return json.loads((in_tmp / out).read_text(encoding="utf-8"))


def test_redact_pii_removes_names_and_is_deterministic_per_salt(in_tmp):
    a = _run_redacted(in_tmp, SALT, "a.json")
    b = _run_redacted(in_tmp, SALT, "b.json")
    c = _run_redacted(in_tmp, SALT[::-1], "c.json")
    text = (in_tmp / "a.json").read_text(encoding="utf-8")
    with (SAMPLE / "crm_deals.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            assert row["account_name"] not in text
            assert row["owner"] not in text
    assert SALT not in text
    names = [f["account_name"] for f in a["findings"] if f["account_name"]]
    assert names
    assert all(n.startswith("ACCT-") and len(n) == 17 for n in names)
    assert all(f["account_executive"].startswith("AE-") for f in a["findings"] if f["account_executive"])
    assert [f["account_name"] for f in a["findings"]] == [f["account_name"] for f in b["findings"]]
    assert [f["account_name"] for f in a["findings"]] != [f["account_name"] for f in c["findings"]]
    assert a["privacy"]["pii_redaction"] is True
    assert SALT not in json.dumps(a["privacy"])
    assert [f["owner"] for f in a["findings"]] == [f["owner"] for f in build(SAMPLE, AS_OF)["findings"]]


def test_redact_pii_requires_a_strong_salt(in_tmp, monkeypatch, capsys):
    monkeypatch.delenv("REVOPS_PII_SALT", raising=False)
    assert main(["--data", "sample_data", "--as-of", "2026-11-30", "--out", "r.json", "--redact-pii"]) == 2
    monkeypatch.setenv("REVOPS_PII_SALT", "short")
    assert main(["--data", "sample_data", "--as-of", "2026-11-30", "--out", "r.json", "--redact-pii"]) == 2
    monkeypatch.setenv("REVOPS_PII_SALT", SALT)
    assert main(["--data", "sample_data", "--as-of", "2026-11-30", "--out", "r.json", "--redact-pii"]) == 0
    assert "at least 16 bytes" in capsys.readouterr().err


def test_pseudonym_depends_on_field_kind():
    s = SALT.encode()
    assert pseudonym("Acme", s, "account_name") != pseudonym("Acme", s, "account_executive").replace("AE", "ACCT")
    assert pseudonym(None, s, "account_name") is None


# ---------------------------------------------------------------------------------- governance
def test_ethics_document_covers_required_points():
    text = (ROOT / "ETHICS.md").read_text(encoding="utf-8")
    for needle in (
        "exposure to verify",
        "not a confirmed accounting loss",
        "No finding is an accusation",
        "Regulation (EU) 2016/679",
        "Data Protection Act, 2019",
        "Law No. 2024/017",
        "Known limits of v1",
        "closing rate",
    ):
        assert needle in text, needle


def test_run_json_carries_disclaimer_and_banner():
    doc = build(SAMPLE, AS_OF)
    assert "exposure to verify" in doc["disclaimer"]["en"]
    assert "accusation" in doc["disclaimer"]["en"]
    assert doc["banner"] == (
        "Synthetic Demo Data · Deterministic Rule Engine · Amount at risk = unverified exposure requiring human review."
    )


def test_engine_makes_no_network_import():
    for p in (ROOT / "engine").rglob("*.py"):
        text = p.read_text(encoding="utf-8")
        for mod in ("socket", "urllib", "http.client", "requests", "ftplib", "smtplib", "subprocess"):
            assert f"import {mod}" not in text, (p, mod)
            assert f"from {mod}" not in text, (p, mod)


def test_redact_refuses_a_short_salt_even_when_called_directly() -> None:
    with pytest.raises(ValueError, match="at least 16 bytes"):
        redact({"findings": []}, b"short")


def test_cli_export_writes_a_formula_safe_register(in_tmp: Path) -> None:
    assert (
        main(
            [
                "--data",
                "sample_data",
                "--as-of",
                "2026-11-30",
                "--out",
                "out/run.json",
                "--export-csv",
                "out/findings.csv",
            ]
        )
        == 0
    )
    rows = list(csv.DictReader((in_tmp / "out" / "findings.csv").open(encoding="utf-8")))
    assert len(rows) == sample_manifest()["counts"]["expected_findings"]
    assert rows[0]["severity"] == "High"
