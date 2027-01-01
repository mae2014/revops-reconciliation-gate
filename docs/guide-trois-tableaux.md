# Contrôler vos trois tableaux

Vous donnez trois tableaux : vos contrats, vos factures et vos paiements. Vous recevez la liste de ce qui n'a pas été facturé, des
clients que vous pouvez relancer, et de ceux qu'il ne faut **pas** relancer.

**Tout reste sur votre ordinateur.** Rien n'est envoyé, et vos fichiers ne sont pas modifiés. Pour un premier essai, prenez une copie,
sur quelques mois, avec des noms de clients remplacés. La licence couvre l'usage non commercial : voir [LICENSE](../LICENSE).

> Cet outil est une version d'essai. Il a été testé sur des données inventées seulement. Vérifiez chaque point avant d'agir.

## Le plus simple : l'application

1. Dans le dossier du projet, double-cliquez sur `INSTALLER-MAC.command` (Mac) ou `INSTALLER-WINDOWS.bat` (Windows). Il faut
   [Python](https://www.python.org/downloads/) 3.11 ou plus récent ; l'installateur vous le dit s'il manque.
2. Si l'ordinateur bloque le fichier. Sur Mac : Réglages Système > Confidentialité et sécurité > **Ouvrir quand même**. Sur Windows :
   Informations complémentaires > **Exécuter quand même**.
3. Ouvrez l'icône **Reconciliation Gate**, puis choisissez votre dossier. Gate vous montre les colonnes qu'il a comprises. Confirmez.

Ensuite, laissez Gate ouvert : dès que vous enregistrez un fichier, il recommence. Votre seuil d'alerte est dans **Réglages**.
Pour l'enlever, mettez l'icône à la corbeille.

Les étapes 1 à 3 ci-dessous valent aussi pour l'application. L'étape 4 est la version en ligne de commande.

## 1. Préparez les fichiers

Mettez vos fichiers Excel (`.xlsx`) ou CSV dans un même dossier. Un seul classeur avec trois feuilles convient aussi.

**Le nom des fichiers et des feuilles est libre** : Gate reconnaît chaque tableau à ses colonnes. Si deux tableaux se ressemblent, il
s'arrête et vous demande d'en garder un seul.

| Tableau | Colonnes nécessaires | Colonnes facultatives |
| --- | --- | --- |
| Contrats | N° contrat, Client, Facturable, Échéance ou livraison, Montant HT, Devise | Preuve, Note |
| Factures | N° facture, Date, Client, N° contrat, HT, TVA, Devise, Échéance | Observation, Période |
| Paiements | Date, Libellé, Client, Crédit, Devise, Mode | Statut, Frais, Retenue à la source, Attestation reçue le |

Vos autres colonnes sont ignorées. L'ordre n'a pas d'importance. Un titre au-dessus du tableau ne gêne pas.

Dans Excel, évitez quatre choses que Gate refuse, parce qu'elles trompent :

- **Le texte barré.** Écrivez `annulée`, ou supprimez la ligne.
- **Les cellules fusionnées.** Remplissez chaque ligne.
- **Une TVA calculée avec des décimales**, par exemple 192,5 XAF affiché 193. Utilisez `ARRONDI`.
- **Les erreurs**, comme `#REF!` ou `#N/A`.

## 2. Ajoutez quatre informations

Vos tableaux ne les contiennent sans doute pas, et l'outil ne peut pas les deviner :

1. **Facturable** : à date, à la livraison, ou à l'étape.
2. **Frais** : ce que l'opérateur a gardé sur un paiement mobile. Mettez 0 s'il n'y en a pas.
3. **Retenue à la source** : la somme que votre client a gardée pour l'impôt.
4. **Attestation reçue le** : la date où vous avez reçu son attestation.

## 3. Écrivez ces notes de cette façon

| Où | Ce que vous écrivez | Ce que ça veut dire |
| --- | --- | --- |
| Contrats, Note | `nouveau prix 5600000 (OK direction)` | La baisse de prix est approuvée |
| Contrats, Note | `nouveau prix 5600000 (à valider)` | Personne n'a encore approuvé |
| Factures, Observation | `annulée` | La facture ne compte plus |
| Factures, Observation | `avoir sur FAC-028`, avec des montants négatifs | Un avoir |
| Paiements, Statut | `en cours`, `rejeté`, ou rien | En route, revenu impayé, ou reçu |

Écrivez **XAF** ou **XOF**, pas FCFA : ce sont deux monnaies.

## 4. Lancez le contrôle

Depuis le dossier du projet, où `mes-tableaux` est votre dossier :

```bash
python3 -m onboarding carnets mes-tableaux --date 2026-11-30
```

La date est celle de vos tableaux. Pour voir un exemple avec une entreprise inventée :

```bash
python3 -m onboarding carnets scenarios/douala/exports --date 2026-11-30
```

## 5. Lisez le résultat

- **Ce que Gate a lu et supposé.** À lire en premier.
- **Répartitions proposées, à confirmer.** Un virement couvre plusieurs factures : l'outil propose, vous décidez.
- **Facturation**, puis **paiements**. Chaque ligne dit quoi faire.

Si une ligne est fausse, le contrôle continue sans elle et commence par **CONTRÔLE PARTIEL** :

- **Ligne fausse dans les contrats ou les factures** : le client concerné sort du contrôle. Rien n'est dit sur lui.
- **Ligne fausse dans les paiements** : la relance de ce client est suspendue, car il a peut-être payé.
- **Paiement faux et sans nom de client** : toutes les relances sont suspendues.

Gate donne le fichier, la colonne et la ligne à corriger. Corrigez, puis relancez : une autre erreur du même client peut
alors apparaître. Si une ligne fausse ne mène à aucun client, l'outil s'arrête.

## Ce que l'outil ne fait pas encore

- Lire un ancien fichier `.xls`, ou réunir plusieurs feuilles du même tableau, par exemple une par mois.
- Comprendre une couleur ou un commentaire dans Excel.
- Répartir un virement qui ne couvre pas toutes les factures citées : il vous dit de demander au client.
- Gérer un remboursement, ou un avoir sur une facture de plusieurs lignes.
- Reconnaître un client dont le nom est mal orthographié. Il suspend alors la relance, par prudence.
