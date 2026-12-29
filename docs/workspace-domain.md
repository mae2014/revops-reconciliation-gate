# FINANCIAL DOMAIN SPECIFICATION

Project: G01-P03
Work package: REV-002
Date: 2026-12-15
Status: initial implementation contract
Release target: 2026-12-30

## 1. Architecture boundary

Proposed new Python package: rrg_workspace/

Keep legacy engine/, contracts/ and existing
demo assets unchanged during initial development.

The new package requires its own versioned
contracts, source fingerprints and tests.

Python standard library only for initial scope.
No network access from the financial core.
Local-first architecture.
No UI modifications.

Existing ADRs remain authoritative for the legacy
engine. New workspace architecture requires
explicit decisions rather than silent overrides.

## 2. Domain entities

Organization
LegalEntity
ReportingPeriod
SourceSnapshot
Customer
Contract
ContractEvent
BillingObligation
Invoice
InvoiceLine
BillingAllocation
Settlement
PaymentAllocation
Reversal
FXRate
ControlPolicy
ReconciliationRun
MatchGroup
FinancialException
EvidenceReference
InvestigationCase
ResolutionAction
VerificationRecord
AuditEvent

## 3. Monetary invariants

- Monetary arithmetic uses Decimal.
- No floating point monetary calculations.
- Currency is explicit on every monetary amount.
- Currency precision and rounding are specified.
- Amounts in different currencies are not added.
- Missing FX rates are not fabricated.
- Native and reporting amounts remain distinct.
- Amounts are serialized as decimal strings.
- Reporting currency and conversion date are explicit.

Currency scope: EUR, USD, GBP, KES, XAF and XOF.
XAF and XOF have no minor unit.
Additional currencies require tested precision rules.

## 4. Identity and source lineage

Every financial object has a stable identifier.

Source identifiers are scoped by:
- Organization
- Legal entity
- Source system
- Source record type
- External record identifier

A repeated identical import is idempotent.
A conflicting duplicate must not silently overwrite
a previously imported financial record.

Each imported record carries its source snapshot
and original record reference.

## 5. Point-in-time semantics

Distinguish business effective date,
source observation date and reporting cutoff.

An event effective after the reporting cutoff
must not influence that period.

A historically accurate view requires
contemporaneous snapshots or sufficient
dated event history.

When the required history is unavailable,
historical reconstruction is unsupported.

Do not invent missing historical states.

## 6. Contract and obligation semantics

Contract start and end boundaries are explicit.
Cancellation and suspension affect only supported
obligations according to documented policy.

Billing obligations represent scheduled amounts,
not accounting revenue recognition.

Multi-period invoices require explicit allocation.
Do not infer proration or contractual amendments
without a supported policy.

## 7. Allocation semantics

Support:
- One payment to one invoice.
- One payment to multiple invoices.
- Multiple payments to one invoice.
- Multiple payments to multiple invoices.
- Partial allocation.
- Unallocated residual.
- Explicitly linked reversal.

Allocation amounts must be positive.

An allocation may not exceed available
payment capacity or invoice balance.

Cross-currency allocation requires both native
amounts, reference rate, rate date and provenance.

A reversal references the original movement or
allocation. It must not be counted twice.

Ambiguous candidates remain unresolved.

Do not treat amount equality alone as conclusive
evidence of a transaction match.

## 8. Financial exposure semantics

Keep separate:
- Revenue leakage to verify
- Customer liability
- Collections risk
- Unapplied cash
- Duplicate billing
- Unresolved reconciliation
- Verified recovery

Exposure is not confirmed accounting loss.

Potential recovery is not realized recovery.

Findings must identify the underlying economic
obligation or transaction.

Do not aggregate overlapping or incompatible
exposure categories into a misleading total.

## 9. Evidence requirements

Each result includes:
- Rule or operation identifier
- Source record references
- Monetary inputs
- Applied policy
- Currency conversion, when applicable
- Calculation result
- Source snapshot fingerprints
- Engine or workspace version

Hashes support reproducibility and corruption
detection, not independent source authenticity.

## 10. Operational case lifecycle

Detected
Triaged
Assigned
Under Investigation
Action Proposed
Remediation in Progress
Pending Verification
Verified and Closed
Reopened

Alternative dispositions are explicit:
- Confirmed false positive
- Approved exception
- Accepted risk
- Duplicate case

Verified closure requires supporting evidence.

The local evaluation release may record actor
responsibilities but must not claim enforced
independent multi-user authorization.

## 11. Interface contract

Financial computations remain authoritative
in the financial core.

Frontend receives versioned results and
documented commands.

Every command must specify:
- Preconditions
- Input schema
- Output schema
- Error semantics
- State transition
- Evidence requirements
- Idempotency behavior where applicable

UI design remains owned by Mae and Claude Code.

## 12. December release boundary

Mandatory candidate scope:
- Canonical domain model
- Financial allocation
- Supported historical reconstruction
- Contract obligations
- Exposure attribution
- Evidence
- Local investigations and verification
- Versioned interface contract

Deferred unless separately validated:
- Enterprise ERP connectors
- Multi-tenant deployment
- SSO and enterprise authorization
- Complex securities reconciliation
- Full general ledger coverage
- Accounting revenue recognition

## 13. Acceptance gates

Legacy financial engine unchanged.
Legacy blind corpus unchanged.
Protected UI unchanged.
All existing quality gates preserved.

New package included in strict type checking
and branch coverage measurement.

New financial invariants receive unit,
integration and adversarial tests.

Changed financial behavior requires new
specification-based validation data.

No unsupported production-readiness claims.
