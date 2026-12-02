"""The nine deterministic rules, in evaluation order."""

from . import (
    r1_unbilled_won,
    r2_contract_invoice_mismatch,
    r3_unauthorized_discount,
    r4_failed_payment_dunning,
    r5_invoice_cash_gap,
    r6_fx_rate_discrepancy,
    r7_unapplied_cash,
    r8_duplicate_invoice,
    r9_billing_gap,
)

RULES = (
    r1_unbilled_won,
    r2_contract_invoice_mismatch,
    r3_unauthorized_discount,
    r4_failed_payment_dunning,
    r5_invoice_cash_gap,
    r6_fx_rate_discrepancy,
    r7_unapplied_cash,
    r8_duplicate_invoice,
    r9_billing_gap,
)
