"""French texts for the engine's validation messages, rules and next steps."""

from __future__ import annotations

import re

_EXPECTED: tuple[tuple[str, str | None], ...] = (
    (r"a non-empty value", "cette case ne peut pas être vide"),
    (r"an existing .*|text matching .*", None),  # references are checked, and named, before the engine
    (r"a unique primary key .*", "ligne en double"),
    (r"a (?:valid calendar )?date .*", "cette date n'existe pas"),
    (
        r"a value >= (.+)",
        "valeur trop petite ; minimum {0}. Les avoirs et montants négatifs ne sont pas pris en charge",
    ),
    (r"a value <= (.+)", "valeur trop grande ; maximum {0}"),
    (r"a decimal number with at most (\d+) decimals", "trop de décimales ; {0} au maximum"),
    (r"a decimal number with a dot separator", "nombre illisible"),
    (r"a whole number.*", "il faut un nombre entier"),
    (r"text not starting with .*", "le texte ne peut pas commencer par =, +, - ou @"),
    (r"at most (\d+) characters", "texte trop long ; {0} caractères au maximum"),
    (r"one of (.+)", "mot non reconnu ; choisissez : {0}"),
    (r".*\(DEAL-R1\)", "une affaire gagnée doit avoir un montant mensuel supérieur à zéro"),
    (r".*\(INV-R1\)", "l'échéance est avant la date de facture"),
    (r".*\(INV-R2\)", "une facture en échec doit avoir un motif d'échec"),
    (r".*\(STL-R1\)", "remplissez la devise demandée et le montant demandé, ou aucun des deux"),
    (r".*\(STL-R2\)", "même devise demandée et reçue : les deux montants doivent être égaux"),
    (r"policy key (\S+) exactly once.*", "le seuil {0} doit apparaître une fois et une seule"),
    (r"unit (\S+) for (\S+)", "l'unité de {1} doit être {0}"),
    (
        r"a EUR/([A-Z]{3}) rate on (\d{4})-(\d\d)-(\d\d) .*",
        "il manque le taux de 1 EUR en {0} au {3}/{2}/{1}. Si aucun taux n'est publié ce jour-là, "
        "votre équipe finance décide lequel s'applique",
    ),
)


def explain(expected: str) -> str | None:
    """French for what the contract expected; None when the onboarding step reports the case itself."""
    for pattern, text in _EXPECTED:
        if hit := re.fullmatch(pattern, expected):
            return text.format(*hit.groups()) if text else None
    return f"valeur refusée par le contrôle ({expected})"


RULES = {
    "R1_UNBILLED_WON": "Contrat signé, jamais facturé",
    "R2_CONTRACT_INVOICE_MISMATCH": "Facture différente du contrat",
    "R3_UNAUTHORIZED_DISCOUNT": "Remise au-dessus du plafond, sans accord",
    "R4_FAILED_PAYMENT_DUNNING": "Facture échue et impayée",
    "R5_INVOICE_CASH_GAP": "Facture notée payée, encaissement différent",
    "R6_FX_RATE_DISCREPANCY": "Taux de change éloigné de la référence",
    "R7_UNAPPLIED_CASH": "Argent reçu sans facture valable",
    "R8_DUPLICATE_INVOICE": "Période facturée deux fois",
    "R9_BILLING_GAP": "Facturation interrompue ou période oubliée",
}
OWNERS = {
    "Billing Lead": "Responsable facturation",
    "VP Sales": "Direction commerciale",
    "Billing Support": "Support facturation",
    "AR / Billing Ops": "Comptabilité clients",
    "Treasury": "Trésorerie",
}
SEVERITIES = {"High": "Haute", "Medium": "Moyenne", "Low": "Basse"}
EXPOSURES = {
    "revenue_leakage": "Revenus peut-être perdus",
    "collections": "À encaisser",
    "to_verify": "Rapprochement à vérifier",
    "unapplied_cash": "Argent reçu à affecter",
    "duplicate_billing": "Facturé en double",
    "customer_liability": "Peut-être dû à des clients",
}

_STEPS: tuple[tuple[str, str], ...] = (
    (
        r"Invoice the (\d+) due (?:monthly|annual) period\(s\) of (\S+) or record why billing is on hold\.",
        "Facturer {0} période(s) échue(s) de {1}, ou noter pourquoi la facturation est suspendue.",
    ),
    (
        r"Invoice the (\d+) unbilled period\(s\) of (\S+), or record the cancellation or pause in the CRM\.",
        "Facturer {0} période(s) oubliée(s) de {1}, ou noter la résiliation ou la pause dans le CRM.",
    ),
    (
        r"Check the deal stage with Sales;.*",
        "Vérifier l'affaire avec les ventes ; si elle n'est pas gagnée, annuler la facture ou faire un avoir.",
    ),
    (
        r"Reissue the invoice in the contract currency.*",
        "Refaire la facture dans la devise du contrat et annuler la mauvaise.",
    ),
    (
        r"Credit and reissue the invoice at the contract amount;.*",
        "Faire un avoir, refacturer au montant du contrat et corriger le prix dans l'outil de facturation.",
    ),
    (
        r"Discount was rejected but the deal was signed:.*",
        "La remise a été refusée mais l'affaire est signée : décider avec la direction commerciale d'un éventuel avenant.",
    ),
    (
        r"Obtain and record a VP approval,.*",
        "Obtenir l'accord écrit de la direction commerciale, ou ramener la remise au plafond.",
    ),
    (r"Ask the customer for another card.*", "Demander une autre carte ou un virement ; relancer après confirmation."),
    (
        r"Agree a payment date or plan.*",
        "Convenir d'une date de paiement avec le client avant toute nouvelle tentative.",
    ),
    (
        r"Send the update-payment-method link;.*",
        "Envoyer le lien de mise à jour de la carte ; relancer une fois la carte à jour.",
    ),
    (
        r"Check the bank remittance with the customer.*",
        "Vérifier l'avis de virement avec le client, puis envoyer un rappel.",
    ),
    (
        r"Pause customer reminders and retries\..*",
        "Ne pas relancer. Rapprocher d'abord le paiement, sa devise et le solde.",
    ),
    (
        r"Pause customer reminders\. Check the invoice currency.*",
        "Ne pas relancer. Vérifier d'abord la devise de la facture et les paiements.",
    ),
    (
        r"Record the payment currency on the settlement.*",
        "Noter la devise du paiement, confirmer la conversion avec le client, puis clore la facture.",
    ),
    (r"Confirm the overpayment.*", "Confirmer le trop-perçu, puis rembourser ou créditer le client."),
    (
        r"Reopen the invoice and trace the payment.*",
        "Rouvrir la facture et chercher le paiement avec la banque ; contacter le client s'il n'existe pas.",
    ),
    (r"Keep the invoice under watch.*", "Surveiller la facture jusqu'à l'arrivée du paiement en attente."),
    (r"Reopen the invoice for the unpaid balance.*", "Rouvrir la facture pour le solde et contacter le client."),
    (
        r"Ask the bank for the conversion details.*",
        "Demander à la banque le détail de la conversion et réclamer l'écart.",
    ),
    (
        r"Confirm the conversion with the bank:.*",
        "Confirmer la conversion avec la banque : le client a peut-être trop payé.",
    ),
    (r"Identify the payer.*", "Identifier le payeur et affecter l'argent à la bonne facture."),
    (
        r"The cash was applied to a void invoice:.*",
        "Affecter ce paiement à la bonne facture, ou le rembourser : la facture est annulée.",
    ),
    (r"The cash arrived before its invoice.*", "Garder ce paiement comme acompte : la facture n'est pas encore émise."),
    (r"Void the duplicate before.*", "Annuler le doublon avant que le client ne le paie."),
    (r"Refund or credit the duplicate.*", "Rembourser ou créditer le doublon payé, puis l'annuler."),
)
_URGENT = "Escalate today. "


def step(action: str) -> str:
    """The next step in French. An unknown one is shown as the engine wrote it, never dropped."""
    body = action.removeprefix(_URGENT)
    for pattern, text in _STEPS:
        if hit := re.fullmatch(pattern, body):
            return ("Urgent, à traiter aujourd'hui. " if body != action else "") + text.format(*hit.groups())
    return action
