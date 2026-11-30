"""The five deterministic rules, in evaluation order."""

from . import (r1_unbilled_won, r2_contract_invoice_mismatch, r3_unauthorized_discount,
               r4_failed_payment_dunning, r5_invoice_cash_gap)

RULES = (r1_unbilled_won, r2_contract_invoice_mismatch, r3_unauthorized_discount,
         r4_failed_payment_dunning, r5_invoice_cash_gap)
