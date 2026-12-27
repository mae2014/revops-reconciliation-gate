# REV-002B - Financial identity and source lineage

Status: implementation candidate.

## Scope

Deterministic financial identity, source snapshot
identity and record version identity.

## Identity semantics

A record identity is scoped by:

- Organization identifier
- Legal entity identifier
- Source system identifier
- Record type
- External record identifier

Identifiers are non-empty printable strings,
limited to 256 characters.

Leading and trailing whitespace is rejected.

Case and Unicode code points are preserved.
No implicit normalization or case folding.

Identity hashes use SHA-256 over a versioned,
unambiguously serialized sequence of fields.

## Snapshot semantics

Each snapshot has:

- Source scope
- Effective reporting date
- Observation date
- Source content SHA-256

Observation date cannot precede effective date.

Dates have day-level precision in this increment.

The snapshot identifier includes all these fields.

A supplied fingerprint is not proof that the
source is authentic.

## Record version semantics

A record version binds a stable record identity
to a particular source snapshot and payload hash.

Record and snapshot scopes must match.

A stable record may have different versions
across distinct snapshots.

Identical repeated versions are deduplicated.

Conflicting payloads within the same record
and snapshot are rejected.

Batch output is deterministic regardless
of input ordering.

No persistent storage is introduced yet.

## Privacy and security

Identity hashes are not authentication,
authorization or guaranteed anonymization.

No raw financial payload is stored by
this module.

No network access or external dependencies.

## Engineering dimensions

API and back-end logic:
Canonical identity and provenance.

Security:
Input validation and scope checks.

CI/CD:
Unit tests, strict typing and mutation evidence.

Database:
Persistent storage deferred.

Front-end:
Frozen.

Other dimensions unchanged.

## Protected boundaries

Legacy engine, contracts, UI, design system
and historical blind corpus remain unchanged.
