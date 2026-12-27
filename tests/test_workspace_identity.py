from dataclasses import FrozenInstanceError, replace
from datetime import date, datetime

import pytest

from rrg_workspace.identity import (
    RecordIdentity,
    RecordVersion,
    SourceScope,
    SourceSnapshot,
    fingerprint,
    unique_versions,
)

SCOPE = SourceScope("GROUP-01", "ENTITY-01", "ERP-01")
DAY = date(2026, 11, 30)
NEXT_DAY = date(2026, 12, 1)


def identity(scope=SCOPE):
    return RecordIdentity(scope, "invoice", "INV-001")


def snapshot(scope=SCOPE, content=b"source-export"):
    return SourceSnapshot(
        scope,
        DAY,
        NEXT_DAY,
        fingerprint(content),
    )


def version(payload=b"invoice-record"):
    return RecordVersion(
        identity(),
        snapshot(),
        fingerprint(payload),
    )


def test_identity_is_deterministic():
    assert identity().record_id == identity().record_id
    assert len(identity().record_id) == 64


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("organization_id", "GROUP-02"),
        ("legal_entity_id", "ENTITY-02"),
        ("source_system_id", "ERP-02"),
    ],
)
def test_scope_separates_financial_identity(field, value):
    other = replace(SCOPE, **{field: value})
    assert identity(other).record_id != identity().record_id


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("record_type", "settlement"),
        ("external_id", "INV-002"),
        ("external_id", "inv-001"),
    ],
)
def test_record_identity_includes_all_dimensions(field, value):
    assert replace(identity(), **{field: value}).record_id != identity().record_id


def test_structured_serialization_prevents_separator_collisions():
    a = SourceScope("A|B", "C", "ERP")
    b = SourceScope("A", "B|C", "ERP")

    assert identity(a).record_id != identity(b).record_id


def test_unicode_is_not_silently_normalized():
    a = replace(identity(), external_id="\u00e9")
    b = replace(identity(), external_id="e\u0301")

    assert a.record_id != b.record_id


@pytest.mark.parametrize(
    "value",
    [
        "",
        "X" * 257,
        " INV-1",
        "INV-1 ",
        "INV\n1",
        "INV\x001",
    ],
)
def test_invalid_identifiers(value):
    with pytest.raises(ValueError, match=r"Identifier|identifier"):
        SourceScope(value, "ENTITY", "ERP")


@pytest.mark.parametrize("value", [None, 1, True])
def test_non_text_identifier(value):
    with pytest.raises(TypeError, match="Identifier must be text"):
        SourceScope(value, "ENTITY", "ERP")


def test_invalid_record_scope():
    with pytest.raises(TypeError, match="Invalid domain type"):
        RecordIdentity("invalid", "invoice", "INV-1")


def test_fingerprint_is_exact():
    assert fingerprint(b"abc") == ("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")

    assert fingerprint(b"abc") != fingerprint(b"abc\n")


def test_fingerprint_rejects_non_bytes():
    with pytest.raises(TypeError, match="Invalid domain type"):
        fingerprint("abc")


@pytest.mark.parametrize(
    "digest",
    ["", "abc", "G" * 64, "A" * 64, "a" * 65],
)
def test_invalid_digest(digest):
    with pytest.raises(ValueError, match="Invalid SHA-256"):
        replace(snapshot(), content_sha256=digest)


def test_non_text_digest():
    with pytest.raises(TypeError, match="Fingerprint must be text"):
        replace(snapshot(), content_sha256=None)


def test_snapshot_rejects_future_effective_date():
    with pytest.raises(ValueError, match="Observation precedes"):
        SourceSnapshot(
            SCOPE,
            NEXT_DAY,
            DAY,
            fingerprint(b"source"),
        )


def test_snapshot_rejects_datetime_instead_of_date():
    with pytest.raises(TypeError, match="Invalid domain type"):
        replace(
            snapshot(),
            effective_date=datetime.fromisoformat("2026-11-30T12:00:00"),
        )


def test_snapshot_identity_is_deterministic():
    assert snapshot().snapshot_id == snapshot().snapshot_id
    assert len(snapshot().snapshot_id) == 64


def test_snapshot_distinguishes_source_content():
    assert snapshot(content=b"a").snapshot_id != snapshot(content=b"b").snapshot_id


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("effective_date", date(2026, 11, 29)),
        ("observed_date", date(2026, 12, 2)),
        ("scope", SourceScope("GROUP-02", "ENTITY-01", "ERP-01")),
    ],
)
def test_snapshot_identity_includes_context(field, value):
    assert replace(snapshot(), **{field: value}).snapshot_id != snapshot().snapshot_id


def test_record_version_rejects_cross_scope_reference():
    other = SourceScope("GROUP-01", "ENTITY-02", "ERP-01")

    with pytest.raises(ValueError, match="scope mismatch"):
        RecordVersion(
            identity(),
            snapshot(other),
            fingerprint(b"record"),
        )


def test_record_identity_remains_stable_across_snapshots():
    a = version()
    b = replace(a, snapshot=snapshot(content=b"new-export"))

    assert a.identity.record_id == b.identity.record_id
    assert a.version_id != b.version_id
    assert len(unique_versions([a, b])) == 2


def test_duplicate_import_is_idempotent():
    a = version()

    assert unique_versions([a, a, version()]) == (a,)


def test_conflicting_record_version_is_rejected():
    a = version(b"original")
    b = version(b"changed")

    assert a.version_id == b.version_id

    with pytest.raises(ValueError, match="Conflicting record versions"):
        unique_versions([a, b])


def test_batch_is_order_independent():
    a = version()
    b = replace(a, snapshot=snapshot(content=b"second"))

    assert unique_versions([a, b]) == unique_versions([b, a])


def test_empty_batch():
    assert unique_versions([]) == ()


def test_invalid_record_batch():
    with pytest.raises(TypeError, match="Invalid domain type"):
        unique_versions([None])


def test_identity_wire_contract():
    wire = identity().to_wire()

    assert wire == {
        "record_id": identity().record_id,
        "organization_id": "GROUP-01",
        "legal_entity_id": "ENTITY-01",
        "source_system_id": "ERP-01",
        "record_type": "invoice",
        "external_id": "INV-001",
    }


def test_snapshot_wire_contract():
    wire = snapshot().to_wire()

    assert wire == {
        "snapshot_id": snapshot().snapshot_id,
        "organization_id": "GROUP-01",
        "legal_entity_id": "ENTITY-01",
        "source_system_id": "ERP-01",
        "effective_date": "2026-11-30",
        "observed_date": "2026-12-01",
        "content_sha256": fingerprint(b"source-export"),
    }


def test_record_version_wire_contract():
    a = version()

    assert a.to_wire() == {
        "version_id": a.version_id,
        "record_id": a.identity.record_id,
        "snapshot_id": a.snapshot.snapshot_id,
        "payload_sha256": a.payload_sha256,
    }


def test_record_identity_is_immutable():
    a = identity()

    with pytest.raises(FrozenInstanceError):
        a.external_id = "REPLACEMENT"
