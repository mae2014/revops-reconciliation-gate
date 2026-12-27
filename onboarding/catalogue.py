"""What a client is asked for: files, columns, accepted words and declared assumptions."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Column:
    """One contract column. `label` is the client's column name; `default` applies when the column is absent."""

    name: str
    label: str
    kind: str  # text, key, ref, date, amount, number, word
    default: str | None = None
    hidden: bool = False  # required by the contract but read by no rule: never asked


@dataclass(frozen=True)
class Source:
    contract: str
    file: str
    columns: tuple[Column, ...]
    optional: bool = False

    def column(self, name: str) -> Column:
        return next(c for c in self.columns if c.name == name)


def _c(name: str, label: str, kind: str = "text", default: str | None = None, *, hidden: bool = False) -> Column:
    return Column(name, label, kind, default, hidden)


NO_OWNER = "Non renseigné"

SOURCES = (
    Source(
        "crm_deals",
        "affaires.csv",
        (
            _c("deal_id", "numero_affaire", "key"),
            _c("account_name", "client"),
            _c("stage", "etape", "word"),
            _c("close_date", "date_signature", "date"),
            _c("billing_cycle", "rythme_facturation", "word"),
            _c("currency", "devise", "word"),
            _c("contracted_mrr", "montant_mensuel_ht", "amount"),
            _c("discount_pct", "remise_pct", "number", "0"),
            _c("approval_status", "approbation_remise", "word", "not_required"),
            _c("owner", "commercial", "text", NO_OWNER),
            _c("plan_tier", "formule", "text", "growth", hidden=True),
            _c("payment_terms_days", "delai_paiement_jours", "number", "30", hidden=True),
        ),
    ),
    Source(
        "billing_invoices",
        "factures.csv",
        (
            _c("invoice_id", "numero_facture", "key"),
            _c("deal_id", "numero_affaire", "ref"),
            _c("account_name", "client"),
            _c("billing_period_start", "debut_periode", "date"),
            _c("issue_date", "date_facture", "date"),
            _c("due_date", "date_echeance", "date"),
            _c("currency", "devise", "word"),
            _c("billed_amount", "montant_ht", "amount"),
            _c("tax_amount", "montant_tva", "amount"),
            _c("status", "statut", "word"),
            _c("attempt_count", "tentatives_prelevement", "number", "0"),
            _c("last_failure_reason", "motif_echec", "word", ""),
        ),
    ),
    Source(
        "bank_settlements",
        "paiements.csv",
        (
            _c("settlement_id", "numero_paiement", "key"),
            _c("invoice_id", "numero_facture", "ref"),
            _c("settlement_date", "date_paiement", "date"),
            _c("settled_amount", "montant_recu", "amount"),
            _c("currency", "devise", "word"),
            _c("payment_method", "moyen_paiement", "word", "bank_transfer"),
            _c("status", "statut", "word"),
            _c("instructed_currency", "devise_demandee", "word", ""),
            _c("instructed_amount", "montant_demande", "amount", ""),
        ),
    ),
    Source(
        "fx_rates",
        "taux_de_change.csv",
        (
            _c("rate_date", "date", "date"),
            _c("base_currency", "devise_base", "word", "EUR", hidden=True),
            _c("quote_currency", "devise", "word"),
            _c("fx_rate", "taux_pour_1_eur", "number"),
            _c("source", "source", "word"),
        ),
        optional=True,
    ),
    Source(
        "revops_policy",
        "seuils.csv",
        (
            _c("policy_key", "seuil"),
            _c("value", "valeur", "number"),
            _c("unit", "unite"),
            _c("owner", "responsable"),
            _c("description", "description"),
        ),
        optional=True,
    ),
)
BY_CONTRACT = {s.contract: s for s in SOURCES}

DEFAULT_POLICY = (
    ("max_discount_pct_without_approval", "15", "percent", "VP Sales", "Remise maximale sans accord, en %"),
    ("max_days_close_to_invoice", "3", "days", "Billing Lead", "Jours admis entre la signature et la facture"),
    ("dunning_critical_attempts", "2", "attempts", "Billing Lead", "Tentatives avant de passer en urgent"),
    ("dunning_critical_days_past_due", "7", "days", "Billing Lead", "Jours de retard avant de passer en urgent"),
    ("amount_tolerance", "0.01", "currency_amount", "Finance Controller", "Écart de montant toléré"),
    ("fx_tolerance_pct", "1.00", "percent", "Treasury", "Écart de change toléré, en %"),
)

# Pairs that only make sense together: both columns present, or both absent.
PAIRS = {
    "crm_deals": ("discount_pct", "approval_status"),
    "bank_settlements": ("instructed_currency", "instructed_amount"),
}

# What the client must know when an optional column is absent. Nothing is said for harmless ones.
ASSUMPTIONS = {
    "discount_pct": "Pas de colonne de remise : les remises non autorisées (R3) ne sont pas contrôlées.",
    "owner": "Pas de colonne « commercial » : le nom est noté « Non renseigné ».",
    "attempt_count": "Pas de nombre de tentatives : l'urgence d'un impayé dépend seulement du retard.",
    "payment_method": "Pas de moyen de paiement : le rapport indique « virement » sans l'avoir vérifié.",
    "instructed_currency": "Pas de montant demandé au payeur : les écarts de change (R6) ne sont pas contrôlés.",
    "fx_rates": "Pas de taux de change : tout doit être en euros.",
    "revops_policy": "Pas de fichier de seuils : les seuils par défaut du projet sont utilisés.",
}

_CURRENCY = {"EUR": ("€", "euro", "euros"), "USD": (), "GBP": ()}
WORDS: dict[str, dict[str, tuple[str, ...]]] = {
    "crm_deals.stage": {
        "closed_won": ("gagnée", "gagné", "signée", "signé"),
        "closed_lost": ("perdue", "perdu"),
        "prospecting": ("prospection",),
        "qualified": ("qualifiée", "qualifié"),
        "proposal": ("proposition",),
        "negotiation": ("négociation",),
    },
    "crm_deals.billing_cycle": {"monthly": ("mensuel", "mensuelle"), "annual": ("annuel", "annuelle")},
    "crm_deals.approval_status": {
        "not_required": ("non requise", "non requis"),
        "pending": ("en attente",),
        "approved": ("approuvée", "approuvé", "acceptée"),
        "rejected": ("refusée", "refusé"),
    },
    "billing_invoices.status": {
        "paid": ("payée", "payé"),
        "open": ("ouverte", "émise", "envoyée"),
        "past_due": ("en retard",),
        "failed": ("échec", "échouée"),
        "void": ("annulée", "annulé"),
    },
    "billing_invoices.last_failure_reason": {
        "card_declined": ("carte refusée",),
        "insufficient_funds": ("fonds insuffisants", "provision insuffisante"),
        "expired_card": ("carte expirée",),
    },
    "bank_settlements.payment_method": {
        "card": ("carte",),
        "sepa_debit": ("prélèvement", "prélèvement sepa"),
        "ach_debit": (),
        "bank_transfer": ("virement",),
    },
    "bank_settlements.status": {
        "settled": ("reçu", "encaissé"),
        "pending": ("en attente", "en cours"),
        "reversed": ("annulé", "rejeté"),
    },
    "crm_deals.currency": _CURRENCY,
    "billing_invoices.currency": _CURRENCY,
    "bank_settlements.currency": _CURRENCY,
    "bank_settlements.instructed_currency": _CURRENCY,
    "fx_rates.quote_currency": {"USD": (), "GBP": ()},
    "fx_rates.base_currency": {"EUR": ("€", "euro")},
    "fx_rates.source": {"ECB_REF": ("BCE", "ECB"), "FED_REF": ("Fed",), "BOE_REF": ("BoE",), "SYNTHETIC_REF": ()},
}


def plain(text: str) -> str:
    """Compare words without case, accents, spaces, hyphens or underscores."""
    folded = unicodedata.normalize("NFKD", text.casefold())
    return "".join(ch for ch in folded if not unicodedata.combining(ch) and ch not in " _-\u00a0\u202f\t")


def choices(key: str) -> str:
    """The accepted words, the client's language first."""
    return ", ".join(aliases[0] if aliases else word for word, aliases in WORDS[key].items())
