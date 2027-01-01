# Essayer avec vos données

Vous donnez trois exports : vos affaires, vos factures et vos paiements. Vous recevez une page avec les cinq
actions à faire en premier, le montant, la personne concernée et la ligne exacte de votre fichier.

**Tout reste sur votre ordinateur.** Rien n'est envoyé. Pour un premier essai, prenez une copie, sur quelques mois,
avec des noms de clients remplacés. La licence du projet couvre l'usage non commercial : voir [LICENSE](../LICENSE).

## 1. Démarrer

1. **Installez Python**, un programme gratuit : <https://www.python.org/downloads/>. Il faut la version 3.11 ou plus
   récente.
2. **Téléchargez le projet** :
   [fichier ZIP](https://github.com/mae2014/revops-reconciliation-gate/archive/refs/heads/main.zip). Double-cliquez
   dessus pour l'ouvrir. Sur Windows, choisissez « Extraire tout ».
3. **Dans le dossier obtenu, double-cliquez** sur `OUVRIR-MAC.command` ou sur `OUVRIR-WINDOWS.bat`.

La première fois, votre ordinateur peut bloquer ce fichier, car il vient d'internet et n'est pas signé. Ne l'autorisez
que si vous l'avez téléchargé depuis l'adresse ci-dessus. Sur Mac : Réglages Système > Confidentialité et sécurité >
Ouvrir quand même. Sur un ordinateur professionnel, demandez d'abord à votre service informatique.

Une fenêtre s'ouvre et vous pose quelques questions :

- **1** montre un exemple avec des entreprises inventées. Commencez par là.
- **2** crée le dossier `mes-donnees` avec cinq fichiers, puis attend que vous les ayez remplis.

Les trois premiers fichiers sont obligatoires. Remplissez-les, ou remplacez-les par vos exports en
gardant le nom du fichier et en renommant les colonnes. Les colonnes en trop sont ignorées.

Une colonne facultative peut rester vide, mais sur toutes les lignes. Si vous donnez une remise pour une affaire,
mettez 0 et « non requise » pour les autres.

## 2. Que mettre dans chaque fichier

### `affaires.csv` : une ligne par contrat, depuis votre CRM

| Colonne | À mettre |
| --- | --- |
| `numero_affaire` | La référence de l'affaire, telle quelle |
| `client` | Le nom du client |
| `etape` | gagnée, perdue, négociation, proposition, qualifiée ou prospection |
| `date_signature` | Date de signature, ou date prévue si l'affaire est en cours |
| `rythme_facturation` | mensuel ou annuel |
| `devise` | EUR, USD ou GBP |
| `montant_mensuel_ht` | Montant **par mois**, hors taxes, après remise. Contrat annuel : divisez par 12 |
| `remise_pct`, `approbation_remise` | Facultatif, les deux ensemble. Accord : non requise, en attente, approuvée ou refusée |
| `commercial` | Facultatif |

### `factures.csv` : une ligne par facture, depuis votre outil de facturation

| Colonne | À mettre |
| --- | --- |
| `numero_facture`, `numero_affaire` | Les références. L'affaire doit exister dans `affaires.csv` |
| `client` | Le nom du client |
| `debut_periode` | Premier jour de la période facturée. Il sert à distinguer un doublon d'une facture récurrente |
| `date_facture`, `date_echeance` | Les deux dates de la facture |
| `devise`, `montant_ht`, `montant_tva` | Montants sans signe négatif. Mettez 0 s'il n'y a pas de TVA |
| `statut` | payée, ouverte, en retard, échec ou annulée |
| `tentatives_prelevement`, `motif_echec` | Facultatif. Motif : carte refusée, fonds insuffisants ou carte expirée |

### `paiements.csv` : une ligne par encaissement, depuis la banque ou le prestataire de paiement

| Colonne | À mettre |
| --- | --- |
| `numero_paiement` | La référence du mouvement |
| `numero_facture` | La facture payée. Laissez vide si vous ne savez pas : c'est justement un cas à repérer |
| `date_paiement`, `montant_recu`, `devise` | Montant brut reçu, taxes comprises |
| `moyen_paiement` | Facultatif : carte, prélèvement ou virement |
| `statut` | reçu, en attente ou rejeté |
| `devise_demandee`, `montant_demande` | Facultatif, les deux ensemble : ce que le client devait payer avant conversion |

### Facultatif

- `taux_de_change.csv` : utile seulement si vous avez des dollars ou des livres. `taux_pour_1_eur` est le nombre de
  dollars ou de livres pour 1 euro ; `source` est BCE, Fed ou BoE.
- `seuils.csv` : les limites utilisées, déjà remplies. Faites-les valider par votre équipe finance.

## 3. Vérifier

Quand vos fichiers sont enregistrés, revenez dans la fenêtre et appuyez sur Entrée. Donnez la date de vos exports.

Si quelque chose ne va pas, la liste des corrections s'ouvre : fichier, ligne, colonne et explication. Corrigez,
enregistrez, puis appuyez sur Entrée pour réessayer.

| Message | Que faire |
| --- | --- |
| deux lectures possibles : 1234 ou 1,234 | Écrivez `1234,00`. L'outil ne devine jamais un montant |
| impossible de savoir si le jour ou le mois vient en premier | La fenêtre vous pose la question : répondez 1 ou 2 |
| un fichier est ouvert ou protégé | Fermez-le dans Excel, puis réessayez |
| ancien format Excel | Dans Excel : Fichier > Enregistrer sous > Classeur Excel (.xlsx) |
| référence introuvable | Ajoutez la ligne manquante dans l'autre fichier, ou corrigez la référence |
| il manque le taux | Ajoutez le taux de ce jour. L'outil ne prend jamais celui de la veille à votre place |

## 4. Lire le résultat

Le résumé s'ouvre tout seul. Les autres fichiers sont à côté.

Dans `output/mon-rapport/` :

- **`RESUME.html`** : le résumé, à lire en premier.
- **`constats.csv`** : la liste complète, pour Excel.
- `rapport.json` : le rapport signé, à charger dans l'interface. Il utilise des numéros internes ;
  `correspondance.csv` donne vos références.

**Un montant est une piste à vérifier, pas une perte confirmée.** Avant de contacter un client, ouvrez la ligne
indiquée. Et lisez « À savoir » en bas de la page : elle dit ce qui n'a pas pu être contrôlé.

## Ce que l'outil ne fait pas encore

- Les avoirs et les montants négatifs.
- Une facture qui couvre plusieurs périodes : elle ressort comme trop élevée.
- Les contrats résiliés : si l'affaire reste « gagnée », les périodes suivantes ressortent comme oubliées.

## Avec un terminal

Depuis le dossier du projet. Sur Mac, écrivez `python3` ; sur Windows, `py`.

```bash
python3 -m onboarding modeles mes-donnees
python3 -m onboarding verifier mes-donnees --date 2026-11-30
python3 -m onboarding rapport mes-donnees --date 2026-11-30
```

Ajoutez `--dates jma` (jour d'abord) ou `--dates mja` (mois d'abord) si vos dates peuvent se lire de deux façons.
