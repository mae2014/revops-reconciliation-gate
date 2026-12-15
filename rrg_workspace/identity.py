"""Deterministic financial identity and source lineage."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

_HASH_PATTERN = re.compile(r"[0-9a-f]{64}")


def _validate_identifier(value: object) -> None:
    if not isinstance(value, str):
        raise TypeError("Identifier must be text")

    if not value or len(value) > 256:
        raise ValueError("Invalid identifier length")

    if value != value.strip():
        raise ValueError("Identifier contains surrounding whitespace")

    if not value.isprintable():
        raise ValueError("Identifier contains non-printable characters")


def _validate_digest(value: object) -> None:
    if not isinstance(value, str):
        raise TypeError("Fingerprint must be text")

    if _HASH_PATTERN.fullmatch(value) is None:
        raise ValueError("Invalid SHA-256 fingerprint")


def _require_type(value: object, expected: type[object]) -> None:
    if type(value) is not expected:
        raise TypeError("Invalid domain type")


def _stable_id(namespace: str, *parts: str) -> str:
    payload = json.dumps(
        [namespace, *parts],
        ensure_ascii=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("ascii")

    return hashlib.sha256(payload).hexdigest()


def fingerprint(content: bytes) -> str:
    _require_type(content, bytes)
    return hashlib.sha256(content).hexdigest()


@dataclass(frozen=True, slots=True)
class SourceScope:
    organization_id: str
    legal_entity_id: str
    source_system_id: str

    def __post_init__(self) -> None:
        for value in self.parts():
            _validate_identifier(value)

    def parts(self) -> tuple[str, str, str]:
        return (
            self.organization_id,
            self.legal_entity_id,
            self.source_system_id,
        )


@dataclass(frozen=True, slots=True)
class RecordIdentity:
    scope: SourceScope
    record_type: str
    external_id: str

    def __post_init__(self) -> None:
        _require_type(self.scope, SourceScope)
        _validate_identifier(self.record_type)
        _validate_identifier(self.external_id)

    @property
    def record_id(self) -> str:
        return _stable_id(
            "rrg.record.v1",
            *self.scope.parts(),
            self.record_type,
            self.external_id,
        )

    def to_wire(self) -> dict[str, str]:
        return {
            "record_id": self.record_id,
            "organization_id": self.scope.organization_id,
            "legal_entity_id": self.scope.legal_entity_id,
            "source_system_id": self.scope.source_system_id,
            "record_type": self.record_type,
            "external_id": self.external_id,
        }


@dataclass(frozen=True, slots=True)
class SourceSnapshot:
    scope: SourceScope
    effective_date: date
    observed_date: date
    content_sha256: str

    def __post_init__(self) -> None:
        _require_type(self.scope, SourceScope)
        _require_type(self.effective_date, date)
        _require_type(self.observed_date, date)
        _validate_digest(self.content_sha256)

        if self.observed_date < self.effective_date:
            raise ValueError("Observation precedes effective date")

    @property
    def snapshot_id(self) -> str:
        return _stable_id(
            "rrg.snapshot.v1",
            *self.scope.parts(),
            self.effective_date.isoformat(),
            self.observed_date.isoformat(),
            self.content_sha256,
        )

    def to_wire(self) -> dict[str, str]:
        return {
            "snapshot_id": self.snapshot_id,
            "organization_id": self.scope.organization_id,
            "legal_entity_id": self.scope.legal_entity_id,
            "source_system_id": self.scope.source_system_id,
            "effective_date": self.effective_date.isoformat(),
            "observed_date": self.observed_date.isoformat(),
            "content_sha256": self.content_sha256,
        }


@dataclass(frozen=True, slots=True)
class RecordVersion:
    identity: RecordIdentity
    snapshot: SourceSnapshot
    payload_sha256: str

    def __post_init__(self) -> None:
        _require_type(self.identity, RecordIdentity)
        _require_type(self.snapshot, SourceSnapshot)
        _validate_digest(self.payload_sha256)

        if self.identity.scope != self.snapshot.scope:
            raise ValueError("Record and snapshot scope mismatch")

    @property
    def version_id(self) -> str:
        return _stable_id(
            "rrg.record-version.v1",
            self.identity.record_id,
            self.snapshot.snapshot_id,
        )

    def to_wire(self) -> dict[str, str]:
        return {
            "version_id": self.version_id,
            "record_id": self.identity.record_id,
            "snapshot_id": self.snapshot.snapshot_id,
            "payload_sha256": self.payload_sha256,
        }


def unique_versions(
    records: Iterable[RecordVersion],
) -> tuple[RecordVersion, ...]:
    indexed: dict[str, RecordVersion] = {}

    for record in records:
        _require_type(record, RecordVersion)

        key = record.version_id
        existing = indexed.get(key)

        if existing is not None and existing != record:
            raise ValueError("Conflicting record versions")

        indexed[key] = record

    return tuple(indexed[key] for key in sorted(indexed))
