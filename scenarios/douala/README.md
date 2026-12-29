# Une entreprise fictive à Douala

**Tout est inventé :** l'entreprise, ses clients, ses montants et la retenue à la source de 5 %, qui n'est pas un taux
légal. Ces fichiers servent à construire et à montrer la suite de Gate, sans données réelles.

L'entreprise vend du matériel, assure des contrats d'entretien et installe des équipements. Nous contrôlons ses comptes
au **30 novembre 2026**. Elle a 34 clients : 9 n'ont aucun problème, 24 portent chacun un cas à résoudre, et le dernier
est la maison mère d'un autre client.

## Ce qu'il y a dans le dossier

| Dossier ou fichier | Ce que c'est |
| --- | --- |
| `exports/` | Ce qu'un client enverrait vraiment : trois tableaux tenus à la main |
| `records/` | Les mêmes faits, rangés proprement : contrats, montants à facturer, avenants, factures, avoirs, paiements |
| `cases.csv` | Les 24 cas, avec leur titre |
| `expected.csv` | Le corrigé : ce qu'il faut trouver, le montant, et si l'on peut relancer le client |

Les `exports/` contiennent des désordres volontaires : dates écrites de trois façons, montants avec espaces ou points, noms
en majuscules ou sans accents, une ligne collée deux fois, un paiement sans numéro de facture, et des paiements mobiles
affichés après déduction des frais.

## Les 24 cas

Huit cas sont des pièges : tout est en ordre, et un bon outil doit se taire.

| Cas | Situation | À trouver |
| --- | --- | --- |
| D01 | Contrat de 100 000 EUR facturé 92 000 et payé 85 000 | 8 000 à facturer, 7 000 à encaisser |
| D02 | Matériel livré, jamais facturé | 4 800 000 XAF à facturer |
| D03 | Livraison prévue après la date du contrôle | Rien |
| D04 | Baisse de prix approuvée avant la facture | Rien |
| D05 | Baisse de prix appliquée, jamais approuvée | 400 000 XAF à justifier |
| D06 | Retour de matériel, avoir et baisse de prix approuvée | Rien |
| D07 | Avoir accordé sans accord sur le prix | 400 000 XAF à justifier |
| D08 | La même livraison facturée deux fois | Doublon de 1 600 000 XAF, ne pas relancer |
| D09 | Entretien assuré, facturation arrêtée en juillet | Deux trimestres de 600 000 XAF |
| D10 | Étape de chantier sans procès-verbal | À instruire, sans montant |
| D11 | Contrat en XOF, facture en XAF | À instruire, sans montant |
| D12 | Montant en shillings avec des centimes | Rien |
| D13 | Un virement pour deux factures | 115 000 XAF à affecter |
| D14 | Une facture payée en deux fois | Rien |
| D15 | Retenue à la source, attestation reçue | Rien |
| D16 | Retenue à la source, attestation manquante | 200 000 XAF, réclamer l'attestation |
| D17 | Paiement mobile, frais déduits par l'opérateur | Rien |
| D18 | Virement parti, pas encore reçu | 954 000 XAF, ne pas relancer |
| D19 | Vrai retard de paiement | 1 862 000 XAF, relance possible |
| D20 | Le client a payé l'ancienne facture, annulée puis remplacée | Paiement à rattacher, ne pas relancer |
| D21 | Paiement reçu sans numéro de facture | Demander au client ce qu'il règle |
| D22 | La maison mère paie pour sa filiale | Demander une confirmation, ne pas relancer |
| D23 | Facture ouverte, pas encore échue | Rien |
| D24 | Chèque rejeté | 954 000 XAF, relance possible |

## Limites

- **Le moteur publié ne lit pas ces fichiers.** `python -m rrg_workspace` lit `records/`, et `python -m onboarding carnets` lit
  `exports/`. Les deux donnent les mêmes réponses sur les 24 cas.
- **Le corrigé est public.** Il sert à développer. Il ne remplace pas un test en aveugle : un auteur séparé devra écrire
  un autre jeu, à partir de la spécification seulement.
- **Les hypothèses comptables sont à valider** par un comptable de chaque pays : TVA à 19,25 % calculée ligne par ligne, délai de cinq
  jours pour facturer, trente jours pour payer, retenue et traitement des avoirs.

## Lancer le contrôle

```bash
python -m rrg_workspace scenarios/douala/records --date 2026-11-30
python -m onboarding carnets scenarios/douala/exports --date 2026-11-30
```

Les règles suivies sont écrites dans [billing-review.md](../../specs/workspace/v0.2/billing-review.md) pour la facturation et
[cash-review.md](../../specs/workspace/v0.2/cash-review.md) pour les paiements.

## Refaire les fichiers

```bash
python tools/generate_douala.py
python -m pytest -q tests/test_douala.py
```

Les tests recalculent chaque réponse du corrigé à partir des fichiers et la comparent.
