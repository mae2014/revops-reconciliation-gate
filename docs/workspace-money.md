# REV-002A - Monetary foundation

Status: implementation candidate.

## Monetary guarantees

- Supported currencies: EUR, USD, GBP, KES, XAF, XOF.
- Minor units: two decimals, and none for XAF and XOF. 999.50 XAF is refused, not rounded.
- XAF and XOF are two currencies. They are never added or compared, whatever their rate.
- Immutable monetary value objects.
- Decimal arithmetic only.
- Finite monetary values.
- Exact representation at the precision of the currency.
- No silent rounding.
- Signed amounts permitted.
- Maximum absolute amount: 9999999999999999.99, or 9999999999999999 without decimals.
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
