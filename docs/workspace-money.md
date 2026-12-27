# REV-002A - Monetary foundation

Status: implementation candidate.

## Monetary guarantees

- Supported currencies: EUR, USD, GBP.
- Immutable monetary value objects.
- Decimal arithmetic only.
- Finite monetary values.
- Exact two-decimal-place representation.
- No silent rounding.
- Signed amounts permitted.
- Maximum absolute amount: 9999999999999999.99.
- Cross-currency arithmetic rejected.
- Negative zero normalized.
- Arithmetic independent of ambient precision.
- JSON serialization uses decimal strings.
- Invalid inputs rejected.

## Engineering boundary

New package: rrg_workspace.
Standard library only.
No network access.
No payment execution.
No accounting postings.

Legacy engine, contracts, blind corpus,
UI and visual design remain unchanged.

## Architecture dimensions

Affected:
- API and back-end logic.
- Security and validation.
- CI/CD and version control.

All other dimensions remain unchanged
for this implementation increment.
