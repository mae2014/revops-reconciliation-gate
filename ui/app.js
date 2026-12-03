/* RevOps Reconciliation Gate — static viewer for run.json.
 *
 * Security rules for this file:
 *  - every value that comes from a report is written with textContent or as an SVG attribute,
 *    never parsed as HTML (no innerHTML, outerHTML, insertAdjacentHTML, document.write, eval);
 *  - the report lives in memory only (no localStorage, sessionStorage, cookies or IndexedDB);
 *  - the only network reads are same-origin demo files, as the page's CSP allows.
 */
"use strict";

(() => {
  const SVG = "http://www.w3.org/2000/svg";
  const CURRENCIES = ["EUR", "USD", "GBP"];
  const SEVERITIES = ["High", "Medium", "Low"];
  const RULES = ["R1_UNBILLED_WON", "R2_CONTRACT_INVOICE_MISMATCH", "R3_UNAUTHORIZED_DISCOUNT",
    "R4_FAILED_PAYMENT_DUNNING", "R5_INVOICE_CASH_GAP", "R6_FX_RATE_DISCREPANCY", "R7_UNAPPLIED_CASH",
    "R8_DUPLICATE_INVOICE", "R9_BILLING_GAP"];

  const T = {
    en: {
      subtitle: "Contract, invoice and cash controls",
      demo: "Demo · Synthetic data", local: "Local file · in memory only",
      load: "Load run.json", openDemo: "Open demo", purge: "Clear session",
      views: { overview: "Overview", exceptions: "Exceptions register", queue: "Billing support queue",
        benchmark: "Benchmark", audit: "Audit and governance" },
      asOf: "As of", findings: "findings", blocked: "Blocked: no rule was run", consolidated: "Consolidated in EUR",
      closing: "at the closing rate of", signedBilled: "Signed → billed (ARR)", billedCollected: "Billed → collected (due to date)",
      contracted: "Contracted ARR", billed: "Billed ARR", billedDue: "Billed, due", collected: "Collected",
      notBilled: "not billed", notCollected: "not collected", nothingDue: "Nothing due yet", rate: "collection rate",
      kpis: "Key figures by currency", kpi: "Figure", byRule: "Findings by rule", rule: "Rule", count: "Findings",
      atRiskEur: "At risk (EUR)", anomalies: "Validation anomalies", file: "File", row: "Row", column: "Column",
      value: "Value", expected: "Expected",
      overviewLead: "What was signed, what was billed and what was collected, and the exposure each rule found. Every amount at risk still needs a human review.",
      exLead: "Every finding, ranked by severity then by amount in EUR. Select a row to see the evidence.",
      severity: "Severity", currency: "Currency", owner: "Owner", all: "All", entity: "Entity", account: "Account",
      amount: "Amount at risk", action: "Recommended action", shown: (n, t) => `${n} of ${t} shown`,
      noMatch: "No finding matches these filters. Clear one filter to widen the list.",
      evidence: "Values compared", sources: "Source rows", key: "Key", line: "CSV line",
      accountExec: "Account executive", deal: "Deal",
      queueLead: "Failed payments and cash gaps to work today, most urgent first. Each ticket carries the account context and the next action.",
      queueEmpty: "No open payment incident in this report.",
      failure: "Failure reason", daysPastDue: "Days past due", attempts: "Attempts", mrr: "MRR impact", situation: "Situation",
      invoiceTotal: "Invoice total", settled: "Cash settled", pending: "Cash pending", converted: "Other-currency cash (converted)",
      outstanding: "Still owed", copy: "Copy ticket", copied: "Copied", close: "Close",
      banner: "Synthetic Demo Data · Deterministic Rule Engine · Amount at risk = unverified exposure requiring human review.",
      benchLead: "The engine runs without the answers; the benchmark then compares its findings to the planted ones. The blind set was built by a separate generator, with other thresholds and another as-of date, and was scored once without changing any rule.",
      blind: "Blind validation set", sample: "Demo set", recall: "Recall", precision: "Precision", severityAgree: "Severity agreement",
      amountsExact: "Amounts exact to the cent", eurGap: "Gap on total EUR exposure", decoys: "Decoys fired", passed: "Pass", failed: "Fail",
      perRule: "Per rule", found: "Found", falsePos: "False positives",
      benchMissing: "Benchmark results are published with the demo only. Run python -m engine.benchmark for your own labelled data.",
      auditLead: "The thresholds this run applied, the fingerprints that tie the report to its exact inputs, and the limits of the method.",
      thresholds: "Active thresholds", key2: "Threshold", fingerprints: "SHA-256 fingerprints", inputs: "Input files", contracts: "Contracts",
      engineSrc: "Engine source", reportBody: "Report body", limits: "Known limits", privacy: "Privacy",
      redacted: "Names are pseudonymized with a secret salt (fingerprint", notRedacted: "Names are shown in clear. Use --redact-pii before sharing a report built on real data.",
      emptyTitle: "No report loaded", emptyBody: "Open the demo to explore the synthetic data, or load a run.json produced by the engine. A loaded file stays in this tab's memory and is gone when you clear the session or close the tab.",
      badFile: "This file is not a run.json from the engine: ", fetchFail: "The demo could not be read. Serve the ui folder over HTTP, for example: python -m http.server 8000 --directory ui",
      sev: { High: "High", Medium: "Medium", Low: "Low" },
      colon: ": ", checks: (p, n) => `Data checks: ${p} of ${n} passed`,
      exposureTotal: "exposure to review, in EUR", findingsN: (n) => `${n} ${n === 1 ? "finding" : "findings"}`,
      shareOf: (p) => `${p} % of total`, exposure: "Exposure",
      flowTitle: "Where the money stops", flowNote: "Consolidated in EUR at the closing rate. The two stages use different bases, so they are shown side by side, not chained.",
      stageSigned: "Signed → billed", stageSignedBase: "Annualized recurring revenue (ARR)",
      stageBilled: "Billed → collected", stageBilledBase: "Invoices due by the as-of date",
      checksTitle: "Data checks", filesValid: "Files valid", anomaliesN: "Validation anomalies",
      pitInvoices: "Invoices issued after the as-of date", pitCash: "Cash received after the as-of date",
      pitWins: "Deals won after the as-of date", ccyExcluded: "Invoices in another currency than the contract",
      excludedNote: "Rows after the as-of date are left out of this run, not lost: they belong to a later control.",
      byCurrency: "All figures by currency", chain: "Evidence chain",
      heroTitle: "Exposure to review", heroBars: "Each bar is one finding, grouped by rule, height by amount in EUR",
      rulesN: (n) => `${n} rules fired`, openRegister: "Open the register",
      ringTitle: "Collection", ringSub: "Cash received on invoices due by the as-of date", ringLabel: "collected",
      flowSub: "Consolidated in EUR at the closing rate; two stages, two bases, never chained.",
      workTitle: "To work today", workSub: "Failed payments and cash gaps, largest first", seeAll: "See the queue",
      ofSource: "of the start", source: { crm: "CRM", billing: "Billing", bank: "Bank", fx: "FX rates" },
      situations: { no_cash: "No cash received", partial: "Partial payment", pending_only: "Covered by pending cash",
        overpaid: "Overpaid", paid_in_other_currency: "Paid in another currency" },
    },
    fr: {
      subtitle: "Contrôles contrat, facture et encaissement",
      demo: "Démo · Données fictives", local: "Fichier local · en mémoire uniquement",
      load: "Charger run.json", openDemo: "Ouvrir la démo", purge: "Effacer la session",
      views: { overview: "Vue d'ensemble", exceptions: "Registre des exceptions", queue: "File support facturation",
        benchmark: "Benchmark", audit: "Audit et gouvernance" },
      asOf: "Au", findings: "constats", blocked: "Bloqué : aucune règle exécutée", consolidated: "Consolidé en EUR",
      closing: "au taux de clôture du", signedBilled: "Signé → facturé (ARR)", billedCollected: "Facturé → encaissé (échu à date)",
      contracted: "ARR contracté", billed: "ARR facturé", billedDue: "Facturé, échu", collected: "Encaissé",
      notBilled: "non facturé", notCollected: "non encaissé", nothingDue: "Rien d'échu pour l'instant", rate: "taux d'encaissement",
      kpis: "Chiffres clés par devise", kpi: "Indicateur", byRule: "Constats par règle", rule: "Règle", count: "Constats",
      atRiskEur: "À risque (EUR)", anomalies: "Anomalies de validation", file: "Fichier", row: "Ligne", column: "Colonne",
      value: "Valeur", expected: "Attendu",
      overviewLead: "Ce qui a été signé, facturé et encaissé, et l'exposition trouvée par chaque règle. Chaque montant à risque doit encore être vérifié par une personne.",
      exLead: "Tous les constats, classés par sévérité puis par montant en EUR. Sélectionnez une ligne pour voir la preuve.",
      severity: "Sévérité", currency: "Devise", owner: "Responsable", all: "Tous", entity: "Entité", account: "Compte",
      amount: "Montant à risque", action: "Action recommandée", shown: (n, t) => `${n} sur ${t} affichés`,
      noMatch: "Aucun constat ne correspond à ces filtres. Retirez un filtre pour élargir la liste.",
      evidence: "Valeurs comparées", sources: "Lignes sources", key: "Clé", line: "Ligne CSV",
      accountExec: "Commercial", deal: "Deal",
      queueLead: "Paiements en échec et écarts d'encaissement à traiter aujourd'hui, les plus urgents d'abord. Chaque ticket porte le contexte du compte et l'action suivante.",
      queueEmpty: "Aucun incident de paiement ouvert dans ce rapport.",
      failure: "Motif d'échec", daysPastDue: "Jours de retard", attempts: "Tentatives", mrr: "Impact MRR", situation: "Situation",
      invoiceTotal: "Total facture", settled: "Encaissé", pending: "En attente", converted: "Encaissé dans une autre devise (converti)",
      outstanding: "Reste dû", copy: "Copier le ticket", copied: "Copié", close: "Fermer",
      banner: "Données de démonstration synthétiques · Moteur de règles déterministe · Montant à risque = exposition non vérifiée, à revoir par une personne.",
      benchLead: "Le moteur s'exécute sans les réponses ; le benchmark compare ensuite ses constats aux cas plantés. Le jeu en aveugle vient d'un générateur séparé, avec d'autres seuils et une autre date de référence, et a été noté une seule fois sans modifier aucune règle.",
      blind: "Jeu de validation en aveugle", sample: "Jeu de démo", recall: "Rappel", precision: "Précision", severityAgree: "Sévérités concordantes",
      amountsExact: "Montants exacts au centime", eurGap: "Écart sur l'exposition totale en EUR", decoys: "Leurres déclenchés", passed: "Réussi", failed: "Échec",
      perRule: "Par règle", found: "Trouvés", falsePos: "Faux positifs",
      benchMissing: "Les résultats du benchmark ne sont publiés qu'avec la démo. Lancez python -m engine.benchmark sur vos propres données annotées.",
      auditLead: "Les seuils appliqués par ce rapport, les empreintes qui le lient à ses entrées exactes, et les limites de la méthode.",
      thresholds: "Seuils actifs", key2: "Seuil", fingerprints: "Empreintes SHA-256", inputs: "Fichiers d'entrée", contracts: "Contrats",
      engineSrc: "Code du moteur", reportBody: "Corps du rapport", limits: "Limites connues", privacy: "Confidentialité",
      redacted: "Les noms sont pseudonymisés avec un sel secret (empreinte", notRedacted: "Les noms apparaissent en clair. Utilisez --redact-pii avant de partager un rapport construit sur des données réelles.",
      emptyTitle: "Aucun rapport chargé", emptyBody: "Ouvrez la démo pour explorer les données fictives, ou chargez un run.json produit par le moteur. Un fichier chargé reste dans la mémoire de cet onglet et disparaît quand vous effacez la session ou fermez l'onglet.",
      badFile: "Ce fichier n'est pas un run.json du moteur : ", fetchFail: "La démo n'a pas pu être lue. Servez le dossier ui en HTTP, par exemple : python -m http.server 8000 --directory ui",
      sev: { High: "Élevée", Medium: "Moyenne", Low: "Faible" },
      colon: " : ", checks: (p, n) => `Contrôles des données : ${p} sur ${n} réussis`,
      exposureTotal: "d'exposition à vérifier, en EUR", findingsN: (n) => `${n} constat${n > 1 ? "s" : ""}`,
      shareOf: (p) => `${p} % du total`, exposure: "Exposition",
      flowTitle: "Où l'argent s'arrête", flowNote: "Consolidé en EUR au taux de clôture. Les deux étapes n'ont pas la même base : elles sont montrées côte à côte, pas enchaînées.",
      stageSigned: "Signé → facturé", stageSignedBase: "Revenu récurrent annualisé (ARR)",
      stageBilled: "Facturé → encaissé", stageBilledBase: "Factures échues à la date de référence",
      checksTitle: "Contrôles des données", filesValid: "Fichiers valides", anomaliesN: "Anomalies de validation",
      pitInvoices: "Factures émises après la date de référence", pitCash: "Encaissements reçus après la date de référence",
      pitWins: "Deals gagnés après la date de référence", ccyExcluded: "Factures dans une autre devise que le contrat",
      excludedNote: "Les lignes postérieures à la date de référence sont écartées de ce contrôle, pas perdues : elles relèvent d'un contrôle ultérieur.",
      byCurrency: "Tous les chiffres par devise", chain: "Chaîne de preuves",
      heroTitle: "Exposition à vérifier", heroBars: "Chaque barre est un constat, groupé par règle, hauteur selon le montant en EUR",
      rulesN: (n) => `${n} règles déclenchées`, openRegister: "Ouvrir le registre",
      ringTitle: "Encaissement", ringSub: "Cash reçu sur les factures échues à la date de référence", ringLabel: "encaissé",
      flowSub: "Consolidé en EUR au taux de clôture ; deux étapes, deux bases, jamais enchaînées.",
      workTitle: "À traiter aujourd'hui", workSub: "Paiements en échec et écarts d'encaissement, les plus gros d'abord", seeAll: "Voir la file",
      ofSource: "du départ", source: { crm: "CRM", billing: "Facturation", bank: "Banque", fx: "Taux de change" },
      situations: { no_cash: "Aucun encaissement", partial: "Paiement partiel", pending_only: "Couvert par un encaissement en attente",
        overpaid: "Trop-perçu", paid_in_other_currency: "Payé dans une autre devise" },
      limits: { fx_closing_rate: "La consolidation en EUR utilise le seul taux de clôture de la date de référence, pas les taux des dates de transaction.",
        no_dunning_history: "R4 voit le statut actuel de la facture, pas l'historique des relances.",
        no_revenue_recognition: "Les ARR sont des rythmes de facturation, pas du chiffre d'affaires IFRS 15 / ASC 606.",
        no_ml: "Aucun apprentissage automatique : chaque constat vient d'une règle écrite et testée.",
        status_at_export: "Les statuts (payée, annulée, en échec) sont lus tels qu'exportés : utiliser un export pris à la date de référence.",
        calendar_month_matching: "Les périodes sont rapprochées par mois calendaire ; un contrat facturé sur un autre cycle (signé le 31, facturé le 1er) montre un écart d'une période (R9).",
        one_invoice_one_period: "Une facture prépayée couvrant plusieurs périodes apparaît surfacturée (R2), avec les périodes suivantes non facturées (R9).",
        no_contract_end_date: "L'export CRM n'a pas de date de fin : un contrat gagné doit être facturé jusqu'à la date de référence (R1, R9)." },
      trailNote: "report_body_sha256 couvre ce document avec ce champ vide ; run.json.sha256 couvre le fichier tel qu'écrit.",
    },
  };

  const RULE_NAMES = {
    en: { R1_UNBILLED_WON: "Won deal never invoiced", R2_CONTRACT_INVOICE_MISMATCH: "Invoice differs from contract",
      R3_UNAUTHORIZED_DISCOUNT: "Discount above cap, not approved", R4_FAILED_PAYMENT_DUNNING: "Failed or past-due payment",
      R5_INVOICE_CASH_GAP: "Paid invoice without matching cash", R6_FX_RATE_DISCREPANCY: "Conversion away from reference rate",
      R7_UNAPPLIED_CASH: "Cash not applied to a valid invoice", R8_DUPLICATE_INVOICE: "Same period billed twice",
      R9_BILLING_GAP: "Billing stopped or skipped periods" },
    fr: { R1_UNBILLED_WON: "Deal gagné jamais facturé", R2_CONTRACT_INVOICE_MISMATCH: "Facture différente du contrat",
      R3_UNAUTHORIZED_DISCOUNT: "Remise au-dessus du plafond, non approuvée", R4_FAILED_PAYMENT_DUNNING: "Paiement en échec ou en retard",
      R5_INVOICE_CASH_GAP: "Facture payée sans encaissement correspondant", R6_FX_RATE_DISCREPANCY: "Conversion éloignée du taux de référence",
      R7_UNAPPLIED_CASH: "Encaissement non affecté à une facture valide", R8_DUPLICATE_INVOICE: "Même période facturée deux fois",
      R9_BILLING_GAP: "Facturation interrompue ou périodes sautées" },
  };
  const OWNERS_FR = { "Billing Lead": "Responsable facturation", "Treasury": "Trésorerie", "AR / Billing Ops": "Recouvrement / ops facturation",
    "VP Sales": "Direction commerciale", "Billing Support": "Support facturation" };
  const KPI_ORDER = ["contracted_arr", "billed_arr", "arr_gap", "collected_cash", "billed_due_to_date", "net_collection_rate_pct",
    "revenue_leakage_at_risk", "customer_liability_at_risk", "to_verify_amount", "collections_at_risk", "unapplied_cash_amount",
    "billing_integrity_at_risk"];
  const KPI_NAMES = {
    en: { contracted_arr: "Contracted ARR", billed_arr: "Billed ARR", arr_gap: "ARR not billed", collected_cash: "Cash credited",
      billed_due_to_date: "Billed and due", net_collection_rate_pct: "Net collection rate", revenue_leakage_at_risk: "Revenue leakage to verify",
      customer_liability_at_risk: "Possibly owed to customers", to_verify_amount: "Reconciliations to complete",
      collections_at_risk: "Collections at risk", unapplied_cash_amount: "Unapplied cash", billing_integrity_at_risk: "Duplicate billing exposure" },
    fr: { contracted_arr: "ARR contracté", billed_arr: "ARR facturé", arr_gap: "ARR non facturé", collected_cash: "Cash crédité",
      billed_due_to_date: "Facturé et échu", net_collection_rate_pct: "Taux d'encaissement net", revenue_leakage_at_risk: "Fuite de revenus à vérifier",
      customer_liability_at_risk: "Possiblement dû aux clients", to_verify_amount: "Rapprochements à compléter",
      collections_at_risk: "Impayés à vérifier", unapplied_cash_amount: "Cash non affecté", billing_integrity_at_risk: "Exposition double facturation" },
  };
  const KPI_DEFS_FR = {
    contracted_arr: "Somme de contracted_mrr × 12 sur les deals gagnés à la date de référence.",
    billed_arr: "Dernière facture non annulée de chaque deal gagné, annualisée, si sa période court encore à la date de référence. Les factures dans une autre devise que le contrat sont exclues.",
    arr_gap: "ARR contracté − ARR facturé.",
    collected_cash: "Mouvements encaissés affectés à une facture en vigueur, par devise créditée. Le cash sur une facture annulée ou pas encore émise est du cash non affecté (R7).",
    billed_due_to_date: "Totaux TTC des factures non annulées échues au plus tard à la date de référence, dans la devise du contrat. Les doublons (R8) et les factures sans deal gagné (R2) sont exclus : le client ne les doit pas.",
    net_collection_rate_pct: "Cash reçu sur ces factures / facturé échu × 100.",
    revenue_leakage_at_risk: "Ce que l'entreprise aurait dû facturer ou encaisser (R1, R9, R3, R2 sous-facturé, R5 sans encaissement ou partiel, R6 sous le taux). À vérifier, pas une perte.",
    customer_liability_at_risk: "Ce que l'entreprise doit peut-être rendre (R2 surfacturé, ou sans obligation une fois le cash reçu, R5 trop-perçu, R6 au-dessus du taux).",
    to_verify_amount: "Rapprochements incomplets dont le sens n'est pas encore connu (R2 mauvaise devise, ou sans obligation avant tout encaissement, R5 en attente ou payé dans une autre devise).",
    collections_at_risk: "Montants restant dus sur les factures échues impayées (R4).",
    unapplied_cash_amount: "Cash encaissé non affecté à une facture valide (R7).",
    billing_integrity_at_risk: "Périodes facturées deux fois (R8).",
  };
  const ACTIONS_FR = [
    [/^Invoice the (\d+) due (monthly|annual) period\(s\) of (\S+) or record why billing is on hold\.$/,
      (m) => `Facturer ${m[1]} période(s) ${m[2] === "monthly" ? "mensuelle(s)" : "annuelle(s)"} échue(s) de ${m[3]} ou consigner pourquoi la facturation est suspendue.`],
    [/^Invoice the (\d+) unbilled period\(s\) of (\S+), or record the cancellation or pause in the CRM\.$/,
      (m) => `Facturer les ${m[1]} période(s) non facturée(s) de ${m[2]}, ou consigner la résiliation ou la pause dans le CRM.`],
    [/^Check the deal stage with Sales; if the deal is not won, void or credit the invoice\.$/, () => "Vérifier l'étape du deal avec les ventes ; si le deal n'est pas gagné, annuler la facture ou émettre un avoir."],
    [/^Record the payment currency on the settlement and confirm the conversion with the customer; then close the invoice\.$/, () => "Renseigner la devise du paiement sur l'encaissement et confirmer la conversion avec le client ; puis clôturer la facture."],
    [/^The cash was applied to a void invoice: apply it to the live invoice or refund it\.$/, () => "Le cash a été affecté à une facture annulée : l'affecter à la facture en vigueur ou le rembourser."],
    [/^The cash arrived before its invoice was issued: hold it as a prepayment and apply it\.$/, () => "Le cash est arrivé avant l'émission de sa facture : le conserver comme acompte puis l'affecter."],
    [/^Reissue the invoice in the contract currency and void the wrong one\.$/, () => "Réémettre la facture dans la devise du contrat et annuler la mauvaise."],
    [/^Credit and reissue the invoice at the contract amount; fix the price in billing\.$/, () => "Émettre un avoir et refacturer au montant du contrat ; corriger le prix dans l'outil de facturation."],
    [/^Discount was rejected but the deal was signed: escalate/, () => "La remise a été refusée mais le deal a été signé : escalader à la direction commerciale et décider d'un avenant."],
    [/^Obtain and record a VP approval, or amend the contract to the cap\.$/, () => "Obtenir et consigner l'approbation de la direction commerciale, ou ramener le contrat au plafond."],
    [/^Ask the customer for another card or a bank transfer; retry after confirmation\.$/, () => "Demander au client une autre carte ou un virement ; relancer après confirmation."],
    [/^Agree a payment date or plan with the customer before the next retry\.$/, () => "Convenir d'une date ou d'un échéancier avec le client avant la prochaine tentative."],
    [/^Send the update-payment-method link; retry once the card is updated\.$/, () => "Envoyer le lien de mise à jour du moyen de paiement ; relancer une fois la carte mise à jour."],
    [/^Check the bank remittance with the customer and send a reminder with the payment details\.$/, () => "Vérifier l'avis de virement avec le client et envoyer un rappel avec les coordonnées de paiement."],
    [/^Reopen the invoice and trace the payment with the bank; chase the customer if none\.$/, () => "Rouvrir la facture et retrouver le paiement avec la banque ; relancer le client s'il n'existe pas."],
    [/^Reopen the invoice for the unpaid balance and contact the customer\.$/, () => "Rouvrir la facture pour le solde impayé et contacter le client."],
    [/^Keep the invoice under watch until the pending debit settles\.$/, () => "Surveiller la facture jusqu'à l'encaissement du prélèvement en attente."],
    [/^Confirm the overpayment and refund or credit the customer\.$/, () => "Confirmer le trop-perçu et rembourser ou créditer le client."],
    [/^Ask the bank for the conversion details and claim the difference/, () => "Demander à la banque le détail de la conversion et réclamer l'écart, ou convenir de la source de taux avec le client."],
    [/^Confirm the conversion with the bank: the customer may have overpaid\.$/, () => "Confirmer la conversion avec la banque : le client a peut-être trop payé."],
    [/^Identify the payer from the bank remittance and apply the cash to the right invoice\.$/, () => "Identifier le payeur à partir de l'avis bancaire et affecter le cash à la bonne facture."],
    [/^Void the duplicate before the customer pays it\.$/, () => "Annuler le doublon avant que le client ne le paie."],
    [/^Refund or credit the duplicate payment and void the duplicate\.$/, () => "Rembourser ou créditer le paiement en double et annuler le doublon."],
  ];

  // Exposure -> its KPI key in run.json (labels come from KPI_NAMES).
  const EXPOSURES = [["revenue_leakage", "revenue_leakage_at_risk"], ["collections", "collections_at_risk"],
    ["to_verify", "to_verify_amount"], ["unapplied_cash", "unapplied_cash_amount"],
    ["duplicate_billing", "billing_integrity_at_risk"], ["customer_liability", "customer_liability_at_risk"]];
  const EXPOSURE_HUE = { revenue_leakage: "#076cfc", collections: "#f26b1d", to_verify: "#7b5cf0", unapplied_cash: "#14a38b",
    duplicate_billing: "#e0483e", customer_liability: "#e8a33a" };
  const SOURCE_KIND = { "crm_deals.csv": "crm", "billing_invoices.csv": "billing", "bank_settlements.csv": "bank", "fx_rates.csv": "fx" };

  const state = { animate: true, lang: "en", view: "overview", run: null, source: null, benchmarks: null,
    filters: { severity: "", rule: "", currency: "", owner: "", exposure: "" }, demoError: null, fileError: null };

  // ------------------------------------------------------------------ safe DOM helpers
  function el(tag, opts, ...children) {
    const node = document.createElement(tag);
    if (opts) {
      for (const [k, v] of Object.entries(opts)) {
        if (v === undefined || v === null || v === false) continue;
        if (k === "class") node.className = v;
        else if (k === "on") for (const [ev, fn] of Object.entries(v)) node.addEventListener(ev, fn);
        else node.setAttribute(k, String(v));
      }
    }
    for (const c of children.flat()) {
      if (c === null || c === undefined || c === false) continue;
      node.append(c instanceof Node ? c : document.createTextNode(String(c)));
    }
    return node;
  }
  function svg(tag, attrs) {
    const node = document.createElementNS(SVG, tag);
    for (const [k, v] of Object.entries(attrs || {})) if (v !== null && v !== undefined) node.setAttribute(k, String(v));
    return node;
  }
  const t = () => T[state.lang];
  const sevLabel = (s) => t().sev[s] || s;
  const ruleCode = (r) => r.slice(0, 2);
  const ruleName = (r) => (RULE_NAMES[state.lang][r] || r);
  const ownerLabel = (o) => (state.lang === "fr" ? (OWNERS_FR[o] || o) : o);
  function action(text) {
    if (state.lang !== "fr" || !text) return text;
    let prefix = "", body = text;
    if (body.startsWith("Escalate today. ")) { prefix = "Escalader aujourd'hui. "; body = body.slice(16); }
    for (const [re, fn] of ACTIONS_FR) { const m = body.match(re); if (m) return prefix + fn(m); }
    return text;
  }
  function money(v, ccy) {
    if (v === null || v === undefined) return "—";
    const [i, d] = String(v).split(".");
    const neg = i.startsWith("-");
    const digits = neg ? i.slice(1) : i;
    const sep = state.lang === "fr" ? " " : ",";
    const grouped = digits.replace(/\B(?=(\d{3})+(?!\d))/g, sep);
    const dec = d !== undefined ? (state.lang === "fr" ? "," : ".") + d : "";
    return `${neg ? "−" : ""}${grouped}${dec}${ccy ? " " + ccy : ""}`;
  }
  // ISO date as the reader writes it: 30/11/2026 in French, 2026-11-30 (unambiguous) in English.
  const date = (iso) => (state.lang === "fr" && /^\d{4}-\d{2}-\d{2}$/.test(iso || "") ? iso.split("-").reverse().join("/") : iso);
  const pct = (v) => (v === null || v === undefined ? "—" : money(v) + " %");
  const num = (v) => Number(v); // bar geometry only: every displayed amount comes from run.json as text
  // An amount with its cents set apart; the text stays exactly the one money() writes.
  function amount(v, ccy, cls) {
    const text = money(v, ccy);
    const sep = state.lang === "fr" ? "," : ".";
    const at = text.lastIndexOf(sep);
    if (v === null || v === undefined || at < 0) return el("span", { class: "amt" + (cls ? " " + cls : "") }, text);
    const end = ccy ? text.length - ccy.length - 1 : text.length;
    return el("span", { class: "amt" + (cls ? " " + cls : "") }, text.slice(0, at),
      el("span", { class: "cents" }, text.slice(at, end)), ccy ? text.slice(end) : "");
  }
  // Exact sum of decimal strings with two places (integer cents), so a total never drifts by a cent.
  function sumCents(values) {
    let cents = 0n;
    for (const v of values) {
      const m = /^(-?)(\d+)\.(\d{2})$/.exec(String(v));
      if (!m) return null;
      const c = BigInt(m[2]) * 100n + BigInt(m[3]);
      cents += m[1] ? -c : c;
    }
    const neg = cents < 0n, a = neg ? -cents : cents;
    return `${neg ? "-" : ""}${a / 100n}.${String(a % 100n).padStart(2, "0")}`;
  }
  const table = (...parts) => el("div", { class: "tablewrap" }, el("table", null, ...parts));
  const ruleLabel = (r) => [el("span", { class: "code" }, ruleCode(r)), ruleName(r)];

  // ------------------------------------------------------------------ loading
  function isRun(doc) {
    if (!doc || typeof doc !== "object") return "not a JSON object";
    if (typeof doc.schema_version !== "string") return "schema_version missing";
    if (!Array.isArray(doc.findings)) return "findings missing";
    if (!doc.data_checks || typeof doc.data_checks !== "object") return "data_checks missing";
    return null;
  }
  async function getJSON(path) {
    const res = await fetch(path, { credentials: "omit", cache: "no-store" });
    if (!res.ok) throw new Error(String(res.status));
    return res.json();
  }
  async function openDemo() {
    try {
      const [run, blind, sample] = await Promise.all([getJSON("sample_run.json"), getJSON("benchmark_blind.json"),
        getJSON("benchmark_sample.json")]);
      const bad = isRun(run);
      if (bad) throw new Error(bad);
      Object.assign(state, { run, source: "demo", benchmarks: { blind, sample }, demoError: null, fileError: null, animate: true });
    } catch (e) {
      Object.assign(state, { run: null, source: null, benchmarks: null, demoError: t().fetchFail });
    }
    render();
  }
  function loadFile(file) {
    const reader = new FileReader();
    reader.onload = () => {
      let doc = null, err = null;
      try { doc = JSON.parse(String(reader.result)); err = isRun(doc); } catch (e) { err = "invalid JSON"; }
      if (err) { Object.assign(state, { fileError: t().badFile + err }); render(); return; }
      Object.assign(state, { run: doc, source: "local", benchmarks: null, fileError: null, demoError: null,
        filters: { severity: "", rule: "", currency: "", owner: "", exposure: "" } });
      render();
    };
    reader.readAsText(file);
  }
  function purge() {
    Object.assign(state, { run: null, source: null, benchmarks: null, demoError: null, fileError: null,
      filters: { severity: "", rule: "", currency: "", owner: "", exposure: "" } });
    document.getElementById("file-input").value = "";
    closeDrawer();
    render();
  }

  // ------------------------------------------------------------------ chrome
  function renderChrome() {
    document.documentElement.lang = state.lang;
    document.getElementById("subtitle").textContent = t().subtitle;
    document.getElementById("context-date").textContent = state.run ? `${t().asOf} ${date(state.run.as_of_date)}` : "";
    const badge = document.getElementById("source-badge");
    badge.hidden = !state.source;
    badge.textContent = state.source === "demo" ? t().demo : state.source === "local" ? t().local : "";
    badge.className = "badge" + (state.source === "local" ? " local" : "");
    document.getElementById("load-label").textContent = t().load;
    document.getElementById("demo-btn").textContent = t().openDemo;
    document.getElementById("purge-btn").textContent = t().purge;
    document.getElementById("banner").textContent = t().banner;
    document.getElementById("drawer-close").textContent = t().close;
    for (const b of document.querySelectorAll("[data-lang]")) b.setAttribute("aria-pressed", String(b.dataset.lang === state.lang));
    for (const b of document.querySelectorAll("[data-view]")) {
      b.textContent = t().views[b.dataset.view];
      if (b.dataset.view === state.view) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
    }
  }

  function render() {
    renderChrome();
    const main = document.getElementById("main");
    main.replaceChildren();
    if (!state.run) { main.append(emptyState()); return; }
    const views = { overview: viewOverview, exceptions: viewExceptions, queue: viewQueue, benchmark: viewBenchmark, audit: viewAudit };
    main.append(...[].concat(views[state.view]()).filter((n) => n !== null && n !== undefined));
    hideTip();
    if (state.animate && !still()) { main.classList.remove("swap"); void main.offsetWidth; main.classList.add("swap"); }
    stagger(main);
    state.animate = false;
  }

  function emptyState() {
    const box = el("section", { class: "empty" }, el("h2", null, t().emptyTitle), el("p", null, t().emptyBody));
    for (const msg of [state.demoError, state.fileError]) if (msg) box.append(el("p", { class: "status blocked", role: "alert" }, msg));
    return box;
  }

  function header(title, lead, extra) {
    const run = state.run;
    const checks = run.data_checks || {};
    const ok = run.status === "ok";
    return [
      el("div", { class: "head" },
        el("div", null, el("p", { class: "lead" }, lead), el("h2", null, title)),
        el("div", { class: "head-side" },
          el("span", { class: "status" + (checks.files_passed === checks.files_checked ? "" : " blocked") },
            t().checks(checks.files_passed, checks.files_checked)),
          el("span", { class: "status" + (ok ? "" : " blocked") },
            ok ? t().findingsN(run.summary ? run.summary.findings : 0) : t().blocked),
          extra || null)),
      state.fileError ? el("p", { class: "status blocked", role: "alert" }, state.fileError) : null,
    ];
  }

  // ------------------------------------------------------------------ motion
  // Motion is decoration, never data: every figure ends on the exact text from run.json, and nothing moves
  // when the reader asks for reduced motion. Styles are set through the CSSOM, which the CSP allows.
  const still = () => !state.animate || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  function tween(ms, step, done) {
    if (still()) { step(1); if (done) done(); return; }
    const start = performance.now();
    const frame = (now) => {
      const k = Math.min(1, (now - start) / ms);
      step(1 - Math.pow(1 - k, 3));
      if (k < 1) requestAnimationFrame(frame); else if (done) done();
    };
    requestAnimationFrame(frame);
  }
  // A figure that counts up to its value, then is replaced by the exact amount node.
  function counter(v, ccy, cls, delay) {
    const final = () => amount(v, ccy, cls);
    if (still() || v === null || v === undefined) return final();
    const node = el("span", { class: "amt " + (cls || "") }, money("0.00", ccy));
    const target = num(v);
    setTimeout(() => tween(1200, (k) => { node.textContent = money((target * k).toFixed(2), ccy); },
      () => node.replaceWith(final())), delay || 0);
    return node;
  }
  function stagger(root) {
    const items = root.querySelectorAll(".reveal");
    if (still()) { items.forEach((n) => n.classList.add("in")); return; }
    items.forEach((n, i) => {
      n.style.transitionDelay = `${i * 90}ms`;
      requestAnimationFrame(() => requestAnimationFrame(() => n.classList.add("in")));
    });
  }
  function delayed(node, cls, ms) {
    if (still()) return node;
    node.classList.add(cls);
    node.style.animationDelay = `${ms}ms`;
    return node;
  }
  // Depth: the hero tilts toward the pointer and its layers drift at different speeds, also on scroll.
  function depth(card) {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    card.addEventListener("pointermove", (e) => {
      const r = card.getBoundingClientRect();
      const x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
      card.style.setProperty("--px", x.toFixed(3));
      card.style.setProperty("--py", y.toFixed(3));
      card.style.setProperty("--tilt-y", `${(x * 4).toFixed(2)}deg`);
      card.style.setProperty("--tilt-x", `${(-y * 3).toFixed(2)}deg`);
    });
    card.addEventListener("pointerleave", () => ["--px", "--py", "--tilt-x", "--tilt-y"].forEach((k) => card.style.removeProperty(k)));
  }
  window.addEventListener("scroll", () => {
    const hero = document.querySelector(".hero");
    if (hero) hero.style.setProperty("--scroll", Math.min(40, window.scrollY * 0.12).toFixed(1));
  }, { passive: true });
  function showTip(target, title, value) {
    const tip = document.getElementById("tip");
    tip.replaceChildren(el("span", null, title), el("strong", null, value));
    const r = target.getBoundingClientRect();
    tip.style.left = `${r.left + r.width / 2}px`;
    tip.style.top = `${r.top}px`;
    tip.hidden = false;
  }
  const hideTip = () => { document.getElementById("tip").hidden = true; };
  // A card whose top-right corner is cut out to hold a round button (design-system.md, "Notched card").
  function notched(span, button, ...content) {
    return el("div", { class: `notch-wrap ${span} reveal` }, el("section", { class: "card notch" }, ...content), button);
  }
  const arrow = () => { const s0 = svg("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }); s0.append(svg("path", { d: "M7 17L17 7M9 7h8v8" })); return s0; };

  // ------------------------------------------------------------------ overview
  // Hero: the total, and one bar per finding grouped by rule (orange-banking density, real rows only).
  function heroCard(run) {
    const by = run.summary.at_risk_eur_by_exposure || {};
    const total = sumCents(EXPOSURES.map(([e]) => by[e] || "0.00"));
    const fired = RULES.filter((r) => (run.summary.by_rule || {})[r]);
    const W = 1000, H = 170, base = 168, gap = 4, groupGap = 18;
    const labels = el("div", { class: "bar-labels", "aria-hidden": "true" });
    const items = [];
    for (const r of fired) {
      const list = run.findings.filter((f) => f.rule_id === r).sort((a2, b2) => num(b2.amount_at_risk_reporting_eur) - num(a2.amount_at_risk_reporting_eur));
      items.push({ r, list });
    }
    const n = run.findings.length;
    const bw = Math.max(4, (W - groupGap * (items.length - 1) - gap * (n - items.length)) / Math.max(1, n));
    const max = Math.max(1, ...run.findings.map((f) => Math.sqrt(num(f.amount_at_risk_reporting_eur))));
    const chart = svg("svg", { class: "bars", viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none", role: "img", "aria-label": t().heroBars });
    for (const y of [0.25, 0.5, 0.75]) chart.append(svg("line", { x1: 0, x2: W, y1: base * y, y2: base * y }));
    let x = 0, i = 0;
    const top = run.findings.reduce((m, f) => (num(f.amount_at_risk_reporting_eur) > num(m.amount_at_risk_reporting_eur) ? f : m), run.findings[0]);
    for (const { r, list } of items) {
      const start = x;
      for (const f of list) {
        const h = Math.max(6, (Math.sqrt(num(f.amount_at_risk_reporting_eur)) / max) * (base - 8));
        const bar = svg("rect", { x: x.toFixed(1), y: (base - h).toFixed(1), width: bw.toFixed(1), height: h.toFixed(1), rx: Math.min(4, bw / 2),
          class: f === top ? "hi" : null });
        if (!still()) { bar.classList.add("grow"); bar.style.animationDelay = `${300 + i * 25}ms`; }
        bar.addEventListener("pointerenter", () => showTip(bar, `${ruleCode(r)} · ${f.entity_id}`, money(f.amount_at_risk_reporting_eur, "EUR")));
        bar.addEventListener("pointerleave", hideTip);
        bar.addEventListener("click", () => { hideTip(); openDrawer(f); });
        chart.append(bar);
        x += bw + gap; i += 1;
      }
      x += groupGap - gap;
      const label = el("span", null, ruleCode(r));
      label.style.left = `${(((start + x - groupGap) / 2) / W * 100).toFixed(2)}%`;
      labels.append(label);
    }
    const card = el("section", { class: "hero span-8 reveal" },
      el("div", { class: "layer-front" },
        el("div", { class: "hero-top" }, el("h3", null, t().heroTitle),
          el("button", { type: "button", class: "round", "aria-label": t().openRegister, on: { click: () => goFiltered({}) } }, arrow())),
        el("span", { class: "figure" }, counter(total, "EUR", "", 200)),
        el("div", { class: "chips" }, el("span", { class: "chip" }, t().findingsN(n)), el("span", { class: "chip" }, t().rulesN(fired.length)))),
      el("div", { class: "layer-back" }, chart, labels));
    depth(card);
    return card;
  }
  // Dark card: net collection rate as a ring (Growly).
  function ringCard(k) {
    const card = el("section", { class: "card dark span-4 reveal" },
      el("div", { class: "card-head" }, el("div", null, el("h3", null, t().ringTitle), el("p", null, t().ringSub))));
    if (k.net_collection_rate_pct === null) { card.append(el("p", null, t().nothingDue)); return card; }
    const R = 52, C = 2 * Math.PI * R, rate = Math.max(0, Math.min(100, num(k.net_collection_rate_pct)));
    const ring = svg("svg", { class: "ring", viewBox: "0 0 120 120", "aria-hidden": "true" });
    const defs = svg("defs"); const g = svg("linearGradient", { id: "ringGrad", x1: 0, y1: 0, x2: 1, y2: 1 });
    g.append(svg("stop", { offset: "0%", "stop-color": "#76b2ff" }), svg("stop", { offset: "100%", "stop-color": "#076cfc" }));
    defs.append(g); ring.append(defs, svg("circle", { class: "track", cx: 60, cy: 60, r: R }));
    const arc = svg("circle", { class: "val", cx: 60, cy: 60, r: R, "stroke-dasharray": C.toFixed(2), "stroke-dashoffset": C.toFixed(2) });
    ring.append(arc);
    setTimeout(() => tween(1400, (q) => arc.setAttribute("stroke-dashoffset", (C * (1 - (rate / 100) * q)).toFixed(2))), still() ? 0 : 450);
    const label = el("div", { class: "ring-label" },
      el("span", { class: "figure" }, still() ? pct(k.net_collection_rate_pct) : (() => {
        const s0 = el("span", null, pct("0.00"));
        setTimeout(() => tween(1400, (q) => { s0.textContent = pct((rate * q).toFixed(2)); }, () => { s0.textContent = pct(k.net_collection_rate_pct); }), 450);
        return s0; })()),
      el("span", null, t().ringLabel));
    card.append(el("div", { class: "ring-wrap" }, ring, label),
      el("dl", { class: "pairs" },
        el("div", null, el("dt", null, t().billedDue), el("dd", null, amount(k.billed_due_to_date, "EUR"))),
        el("div", null, el("dt", null, t().collected), el("dd", null, amount(k.collected_on_due_to_date, "EUR"))),
        el("div", null, el("dt", null, t().notCollected), el("dd", null, amount(k.collection_gap_to_date, "EUR")))));
    return card;
  }
  // Kindstep metric row: one column per exposure, with a dot histogram of its own findings.
  function stripCard(run) {
    const by = run.summary.at_risk_eur_by_exposure || {};
    const total = num(sumCents(EXPOSURES.map(([e]) => by[e] || "0.00"))) || 1;
    const strip = el("div", { class: "strip" });
    EXPOSURES.forEach(([e, kpi], idx) => {
      const own = run.findings.filter((f) => f.exposure === e).map((f) => num(f.amount_at_risk_reporting_eur)).sort((a2, b2) => b2 - a2);
      const cols = 16, rows = 5, dots = svg("svg", { class: "dots", viewBox: `0 0 ${cols * 10} ${rows * 7}`, preserveAspectRatio: "xMinYMid meet", "aria-hidden": "true" });
      const maxOwn = Math.max(1, ...own);
      for (let c = 0; c < cols; c++) {
        const v = own[c];
        const lit = v === undefined ? 0 : Math.max(1, Math.round((Math.sqrt(v) / Math.sqrt(maxOwn)) * rows));
        for (let rr = 0; rr < rows; rr++) {
          const on = rows - rr <= lit;
          const dot = svg("circle", { cx: c * 10 + 4, cy: rr * 7 + 3, r: 2.3 });
          if (on) dot.style.fill = EXPOSURE_HUE[e];
          if (on && !still()) { dot.classList.add("pop"); dot.style.animationDelay = `${500 + idx * 80 + c * 30 + (rows - rr) * 25}ms`; }
          dots.append(dot);
        }
      }
      const v = by[e] || "0.00";
      const share = money(((num(v) / total) * 100).toFixed(1));
      const body = [el("span", { class: "name" }, el("span", { class: "dot", "data-x": e }), KPI_NAMES[state.lang][kpi]),
        el("span", { class: "figure" }, counter(v, "EUR", "", 300 + idx * 80)), dots,
        el("span", { class: "meta" }, el("b", null, t().findingsN(own.length)), ` · ${t().shareOf(share)}`)];
      strip.append(own.length ? el("button", { type: "button", class: "metric", on: { click: () => goFiltered({ exposure: e }) } }, ...body)
        : el("div", { class: "metric zero" }, ...body));
    });
    for (const d of strip.querySelectorAll("[data-x]")) { d.style.background = EXPOSURE_HUE[d.dataset.x]; }
    return el("section", { class: "card span-12 reveal" }, strip);
  }
  // Growly ribbons: a source block, the share that reached the next system, and the share that stopped.
  function ribbons(fromLabel, from, toLabel, to, gapLabel, gap) {
    const W = 560, H = 200, bx = 104, ex = W - 8;
    const f = Math.max(num(from), 1), shareTo = Math.max(0, Math.min(1, num(to) / f));
    const hTo = Math.max(6, (H - 20) * shareTo), hGap = Math.max(6, (H - 20) - hTo);
    const s0 = svg("svg", { class: "ribbons", viewBox: `0 0 ${W} ${H + 64}`, role: "img",
      "aria-label": `${fromLabel} ${money(from, "EUR")}; ${toLabel} ${money(to, "EUR")}; ${gapLabel} ${money(gap, "EUR")}` });
    const p = (v) => money((v * 100).toFixed(1)) + " %";
    // source block
    s0.append(svg("rect", { class: "src", x: 0, y: 0, width: bx, height: H, rx: 16 }));
    const st = svg("text", { class: "src-text", x: bx / 2, y: H / 2 - 4, "text-anchor": "middle" }); st.textContent = "100 %";
    const ss = svg("text", { class: "src-sub", x: bx / 2, y: H / 2 + 14, "text-anchor": "middle" }); ss.textContent = fromLabel;
    s0.append(st, ss);
    // ribbons: pass goes up and right, stop curves down
    const y1 = 0, y2 = hTo, y3 = H;
    const tY1 = 10, tY2 = 10 + hTo, sY1 = H - hGap + 10, sY2 = H + 10;
    const mid = (bx + ex) / 2;
    const pass = svg("path", { class: "pass", d: `M${bx},${y1} C${mid},${y1} ${mid},${tY1} ${ex - 6},${tY1} L${ex - 6},${tY2} C${mid},${tY2} ${mid},${y2} ${bx},${y2} Z` });
    const stop = svg("path", { class: "stop", d: `M${bx},${y2} C${mid},${y2} ${mid},${sY1} ${ex - 6},${sY1} L${ex - 6},${sY2} C${mid},${sY2} ${mid},${y3} ${bx},${y3} Z` });
    s0.append(delayed(pass, "draw", 500), delayed(stop, "draw", 650));
    s0.append(svg("rect", { class: "end-pass", x: ex - 6, y: tY1, width: 6, height: hTo, rx: 3 }),
      svg("rect", { class: "end-stop", x: ex - 6, y: sY1, width: 6, height: hGap, rx: 3 }));
    const lab = (cls, x, y, text, anchor) => { const n0 = svg("text", { class: cls, x, y, "text-anchor": anchor || "end" }); n0.textContent = text; return n0; };
    s0.append(lab("lbl", ex - 18, tY1 + 26, `${toLabel} · ${p(shareTo)}`), lab("val", ex - 18, tY1 + 52, money(to, "EUR")),
      lab("lbl", ex, sY2 + 26, `${gapLabel} · ${p(1 - shareTo)}`), lab("val", ex, sY2 + 52, money(gap, "EUR")),
      lab("val", 0, H + 36, money(from, "EUR"), "start"));
    return s0;
  }
  function flowCard(k) {
    const stages = [el("section", null, el("p", { class: "stage-title" }, t().stageSigned), el("p", { class: "stage-base" }, t().stageSignedBase),
      ribbons(t().contracted, k.contracted_arr, t().billed, k.billed_arr, t().notBilled, k.arr_gap))];
    if (k.net_collection_rate_pct === null) stages.push(el("section", null, el("p", { class: "stage-title" }, t().stageBilled), el("p", { class: "muted" }, t().nothingDue)));
    else stages.push(el("section", null, el("p", { class: "stage-title" }, t().stageBilled), el("p", { class: "stage-base" }, t().stageBilledBase),
      ribbons(t().billedDue, k.billed_due_to_date, t().collected, k.collected_on_due_to_date, t().notCollected, k.collection_gap_to_date)));
    return el("section", { class: "card span-8 reveal" },
      el("div", { class: "card-head" }, el("div", null, el("h3", null, t().flowTitle), el("p", null, t().flowSub))),
      el("div", { class: "flow-stages" }, ...stages));
  }
  function checksCard(run) {
    const d = run.data_checks || {};
    const pit = d.point_in_time || {};
    const list = el("ul", { class: "checks" });
    const item = (label, value, good) => list.append(el("li", null, el("span", null, label), el("span", { class: "num " + (good ? "ok" : "ko") }, value)));
    item(t().filesValid, `${d.files_passed} / ${d.files_checked}`, d.files_passed === d.files_checked);
    item(t().anomaliesN, String((d.anomalies || []).length), !(d.anomalies || []).length);
    item(t().pitInvoices, String(pit.invoices_issued_after_as_of ?? 0), true);
    item(t().pitCash, String(pit.settlements_after_as_of ?? 0), true);
    item(t().pitWins, String(pit.deals_won_after_as_of ?? 0), true);
    const excluded = ((run.kpis || {}).consolidated_eur || {}).invoices_excluded_currency_mismatch;
    if (excluded !== undefined) item(t().ccyExcluded, String(excluded), true);
    return el("section", { class: "card span-4 reveal" }, el("div", { class: "card-head" }, el("h3", null, t().checksTitle)), list,
      el("p", { class: "note" }, t().excludedNote));
  }
  function rulesCard(run) {
    const eurBy = {};  // bar geometry only; the amount shown is the engine's per-rule total
    for (const f of run.findings) eurBy[f.rule_id] = (eurBy[f.rule_id] || 0) + num(f.amount_at_risk_reporting_eur);
    const eurText = (run.summary && run.summary.at_risk_eur_by_rule) || {};
    const maxEur = Math.max(1, ...Object.values(eurBy));
    const rb = el("tbody");
    RULES.forEach((r, i) => {
      const n = (run.summary.by_rule || {})[r] || 0;
      const bar = el("i", null);
      bar.style.width = `${(((eurBy[r] || 0) / maxEur) * 100).toFixed(1)}%`;
      delayed(bar, "fill", 700 + i * 60);
      rb.append(el("tr", { class: "clickable", tabindex: 0, on: { click: () => goFiltered({ rule: r }), keydown: (e) => { if (e.key === "Enter") goFiltered({ rule: r }); } } },
        el("td", null, ...ruleLabel(r), el("div", { class: "track" }, bar)),
        el("td", { class: "num" }, n),
        el("td", { class: "num" }, amount(eurText[r] || "0.00", "EUR"))));
    });
    return notched("span-8", el("button", { type: "button", class: "round", "aria-label": t().openRegister, on: { click: () => goFiltered({}) } }, arrow()),
      el("div", { class: "card-head" }, el("h3", null, t().byRule)),
      table(el("thead", null, el("tr", null, el("th", null, t().rule), el("th", { class: "num" }, t().count), el("th", { class: "num" }, t().atRiskEur))), rb));
  }
  function workCard(run) {
    const items = run.findings.filter((f) => f.rule_id === "R4_FAILED_PAYMENT_DUNNING" || f.rule_id === "R5_INVOICE_CASH_GAP")
      .sort((a2, b2) => num(b2.amount_at_risk_reporting_eur) - num(a2.amount_at_risk_reporting_eur)).slice(0, 6);
    const list = el("ul", { class: "worklist" });
    for (const f of items) list.append(el("li", { class: f === items[0] ? "focus" : null, tabindex: 0, on: { click: () => openDrawer(f), keydown: (e) => { if (e.key === "Enter") openDrawer(f); } } },
      el("span", { class: "icon " + f.severity }, ruleCode(f.rule_id)),
      el("span", null, el("span", { class: "who" }, f.account_name || f.entity_id), el("span", { class: "what" }, `${f.entity_id} · ${ownerLabel(f.owner)}`)),
      el("span", { class: "num" }, amount(f.amount_at_risk, f.currency))));
    return notched("span-4", el("button", { type: "button", class: "round", "aria-label": t().seeAll, on: { click: () => setView("queue") } }, arrow()),
      el("div", { class: "card-head" }, el("div", null, el("h3", null, t().workTitle), el("p", null, t().workSub))),
      items.length ? list : el("p", { class: "muted" }, t().queueEmpty));
  }
  function viewOverview() {
    const run = state.run;
    const cta = el("button", { type: "button", class: "cta", on: { click: () => goFiltered({}) } }, t().openRegister);
    const out = header(t().views.overview, t().overviewLead, run.status === "ok" ? cta : null);
    if (run.status !== "ok") return out.concat(anomalyTable(run.data_checks.anomalies));
    const k = run.kpis;
    out.push(el("div", { class: "grid" }, heroCard(run), ringCard(k.consolidated_eur), stripCard(run), flowCard(k.consolidated_eur),
      checksCard(run), rulesCard(run), workCard(run)));
    const defs = run.kpi_definitions || {};
    const tbody = el("tbody");
    for (const key of KPI_ORDER) {
      const fmt = (block, ccy) => key === "net_collection_rate_pct" ? pct(block[key]) : amount(block[key], ccy);
      tbody.append(el("tr", null,
        el("td", null, KPI_NAMES[state.lang][key], el("span", { class: "def" }, state.lang === "fr" ? KPI_DEFS_FR[key] : (defs[key] || ""))),
        ...CURRENCIES.map((c) => el("td", { class: "num" }, fmt(k.by_currency[c], c))),
        el("td", { class: "num" }, fmt(k.consolidated_eur, "EUR"))));
    }
    out.push(el("details", { class: "more" }, el("summary", null, t().byCurrency),
      table(el("thead", null, el("tr", null, el("th", null, t().kpi), ...CURRENCIES.map((c) => el("th", { class: "num" }, c)),
        el("th", { class: "num" }, t().consolidated))), tbody)));
    out.push(el("p", { class: "note" }, (run.disclaimer || {})[state.lang] || ""));
    return out;
  }
  function goFiltered(only) {
    state.filters = Object.assign({ severity: "", rule: "", currency: "", owner: "", exposure: "" }, only);
    setView("exceptions");
  }
  function anomalyTable(list) {
    const tb = el("tbody");
    for (const a of list || []) tb.append(el("tr", null, el("td", null, a.file), el("td", { class: "num" }, a.row ?? "—"),
      el("td", null, a.column ?? "—"), el("td", null, a.value ?? "—"), el("td", null, a.expected)));
    return [el("h3", null, t().anomalies), table(el("thead", null, el("tr", null, ...[t().file, t().row, t().column, t().value, t().expected].map((h) => el("th", null, h)))), tb)];
  }

  // ------------------------------------------------------------------ exceptions
  function viewExceptions() {
    const run = state.run;
    const out = header(t().views.exceptions, t().exLead);
    const all = run.findings;
    const owners = [...new Set(all.map((f) => f.owner))].sort();
    const select = (name, label, values, fmt) => el("label", null, label,
      el("select", { "aria-label": label, on: { change: (e) => { state.filters[name] = e.target.value; render(); } } },
        el("option", { value: "" }, t().all),
        ...values.map((v) => { const o = el("option", { value: v }, fmt(v)); if (state.filters[name] === v) o.selected = true; return o; })));
    const f = state.filters;
    const rows = all.filter((x) => (!f.severity || x.severity === f.severity) && (!f.rule || x.rule_id === f.rule)
      && (!f.currency || x.currency === f.currency) && (!f.owner || x.owner === f.owner)
      && (!f.exposure || x.exposure === f.exposure));
    const exposureName = (e) => KPI_NAMES[state.lang][(EXPOSURES.find(([x]) => x === e) || [e, e])[1]] || e;
    out.push(el("div", { class: "filters" },
      select("exposure", t().exposure, EXPOSURES.map(([e]) => e), exposureName),
      select("severity", t().severity, SEVERITIES, sevLabel),
      select("rule", t().rule, RULES, (r) => `${ruleCode(r)} · ${ruleName(r)}`),
      select("currency", t().currency, CURRENCIES, (c) => c),
      select("owner", t().owner, owners, ownerLabel),
      el("span", { class: "count", "aria-live": "polite" }, t().shown(rows.length, all.length))));
    if (!rows.length) { out.push(el("p", { class: "empty" }, t().noMatch)); return out; }
    const tb = el("tbody");
    for (const x of rows) {
      const open = () => openDrawer(x);
      tb.append(el("tr", { class: "clickable", tabindex: 0, on: { click: open, keydown: (e) => { if (e.key === "Enter") open(); } } },
        el("td", null, el("span", { class: "sev " + x.severity }, sevLabel(x.severity))),
        el("td", null, ...ruleLabel(x.rule_id)),
        el("td", null, x.entity_id, x.deal_id && x.deal_id !== x.entity_id ? el("span", { class: "def" }, x.deal_id) : null),
        el("td", null, x.account_name ?? "—"),
        el("td", null, ownerLabel(x.owner)),
        el("td", { class: "num" }, amount(x.amount_at_risk, x.currency),
          x.currency === "EUR" ? null : el("span", { class: "def" }, amount(x.amount_at_risk_reporting_eur, "EUR")))));
    }
    out.push(table(el("thead", null, el("tr", null, ...[t().severity, t().rule, t().entity, t().account, t().owner].map((h) => el("th", null, h)),
      el("th", { class: "num" }, t().amount))), tb));
    return out;
  }

  // ------------------------------------------------------------------ drawer
  let lastFocus = null;
  function openDrawer(x) {
    lastFocus = document.activeElement;
    const d = document.getElementById("drawer");
    document.getElementById("drawer-title").textContent = `${ruleCode(x.rule_id)} · ${x.entity_id}`;
    const body = document.getElementById("drawer-body");
    body.replaceChildren();
    const meta = el("dl", { class: "facts" });
    const add = (k, v) => meta.append(el("dt", null, k), el("dd", null, v ?? "—"));
    add(t().rule, ruleName(x.rule_id));
    add(t().severity, el("span", { class: "sev " + x.severity }, sevLabel(x.severity)));
    add(t().owner, ownerLabel(x.owner));
    add(t().deal, x.deal_id);
    add(t().account, x.account_name);
    add(t().accountExec, x.account_executive);
    add(t().amount, x.currency === "EUR" ? amount(x.amount_at_risk, "EUR")
      : el("span", null, amount(x.amount_at_risk, x.currency), ` (${money(x.amount_at_risk_reporting_eur, "EUR")})`));
    body.append(meta, el("h3", null, t().action), el("p", { class: "action" }, action(x.recommended_action)));
    // The evidence chain: each source row, in the order the engine cites them, from CRM to billing to bank.
    const chain = el("ol", { class: "chain", "aria-label": t().chain });
    const initials = { crm: "CRM", billing: "INV", bank: "BNK", fx: "FX" };
    for (const src of (x.evidence || {}).sources || []) {
      const kind = SOURCE_KIND[src.file] || "";
      chain.append(el("li", null, el("span", { class: "rail" }, el("span", { class: "pin" })),
        el("div", { class: "node " + kind },
          el("span", { class: "badge-k" }, initials[kind] || "CSV"),
          el("span", { class: "key" }, `${(t().source || {})[kind] || src.file} · ${src.key}`),
          el("span", { class: "where" }, `${src.file}, ${state.lang === "fr" ? "ligne" : "line"} ${src.line}`))));
    }
    const cmp = el("dl", { class: "compare" });
    for (const [k, v] of Object.entries((x.evidence || {}).compared || {})) cmp.append(el("dt", null, k), el("dd", null, v === null ? "—" : String(v)));
    body.append(el("h3", null, t().chain), chain, el("h3", null, t().evidence), cmp);
    body.append(el("p", { class: "note" }, (state.run.disclaimer || {})[state.lang] || ""));
    d.hidden = false;
    document.getElementById("drawer-close").focus();
  }
  function closeDrawer() {
    document.getElementById("drawer").hidden = true;
    if (lastFocus && document.body.contains(lastFocus)) lastFocus.focus();
  }

  // ------------------------------------------------------------------ billing support queue
  function viewQueue() {
    const out = header(t().views.queue, t().queueLead);
    const items = state.run.findings.filter((f) => f.rule_id === "R4_FAILED_PAYMENT_DUNNING" || f.rule_id === "R5_INVOICE_CASH_GAP");
    if (!items.length) { out.push(el("p", { class: "empty" }, t().queueEmpty)); return out; }
    const list = el("div", { class: "tickets" });
    for (const x of items) {
      const c = (x.evidence || {}).compared || {};
      const facts = el("dl", null);
      const fact = (k, v) => facts.append(el("div", null, el("dt", null, k), el("dd", null, v ?? "—")));
      fact(t().amount, amount(x.amount_at_risk, x.currency));
      if (x.rule_id === "R4_FAILED_PAYMENT_DUNNING") {
        fact(t().failure, c.last_failure_reason || "—");
        fact(t().daysPastDue, c.days_past_due);
        fact(t().outstanding, amount(c.outstanding, x.currency));
        fact(t().attempts, c.attempt_count);
        fact(t().mrr, amount(c.contracted_mrr, x.currency));
      } else {
        fact(t().situation, t().situations[c.situation] || c.situation);
        fact(t().invoiceTotal, amount(c.invoice_total, x.currency));
        fact(t().settled, amount(c.settled_cash, x.currency));
        fact(t().pending, amount(c.pending_cash, x.currency));
        if (c.other_currency_movements) fact(t().converted, amount(c.other_currency_cash_converted, x.currency));
      }
      const copyBtn = el("button", { type: "button", class: "ghost" }, t().copy);
      copyBtn.addEventListener("click", async () => {
        const text = [`${ruleCode(x.rule_id)} ${x.entity_id} (${x.deal_id || "—"}) ${x.account_name || ""}`,
          `${sevLabel(x.severity)} · ${money(x.amount_at_risk, x.currency)}`, action(x.recommended_action)].join("\n");
        try { await navigator.clipboard.writeText(text); copyBtn.textContent = t().copied; } catch (e) { /* clipboard refused: no-op */ }
      });
      list.append(el("article", { class: "ticket " + x.severity },
        el("header", null, el("h3", null, `${x.entity_id} · ${x.account_name || "—"}`),
          el("span", { class: "sev " + x.severity }, sevLabel(x.severity))),
        el("p", { class: "muted" }, `${ruleName(x.rule_id)} · ${ownerLabel(x.owner)}`),
        facts, el("p", { class: "action" }, action(x.recommended_action)), copyBtn));
    }
    out.push(list);
    return out;
  }

  // ------------------------------------------------------------------ benchmark
  function scoreCard(title, s) {
    if (!s || s.status !== "ok") return el("section", null, el("h3", null, title), el("p", null, "—"));
    const tb = el("tbody");
    for (const [r, v] of Object.entries(s.per_rule)) tb.append(el("tr", null, el("td", null, ...ruleLabel(r)),
      el("td", { class: "num" }, `${v.found} / ${v.expected}`), el("td", { class: "num" }, v.false_positives)));
    return el("section", null,
      el("h3", null, `${title} · ${t().asOf} ${s.as_of_date}`),
      el("p", { class: "ratio" }, `${s.recall.found} / ${s.recall.expected}`, el("small", null, `${t().recall} ${money(s.recall.pct)} %`)),
      el("dl", { class: "muted" },
        el("div", null, `${t().precision}${t().colon}${s.precision.true_positives} / ${s.precision.true_positives + s.precision.false_positives} (${money(s.precision.pct)} %)`),
        el("div", null, `${t().severityAgree}${t().colon}${s.severity_agreement.matching} / ${s.severity_agreement.of}`),
        el("div", null, `${t().amountsExact}${t().colon}${s.amount_exact.matching} / ${s.amount_exact.of}`),
        el("div", null, `${t().eurGap}${t().colon}${money(s.financial.abs_gap_eur, "EUR")}`),
        el("div", null, `${t().decoys}${t().colon}${s.decoys.fired.length} / ${s.decoys.count}`)),
      el("p", { class: "status" + (s.passed ? "" : " blocked") }, s.passed ? t().passed : t().failed),
      table(el("thead", null, el("tr", null, el("th", null, t().perRule), el("th", { class: "num" }, t().found), el("th", { class: "num" }, t().falsePos))), tb));
  }
  function viewBenchmark() {
    const out = [el("div", { class: "head" }, el("div", null, el("p", { class: "lead" }, t().benchLead), el("h2", null, t().views.benchmark)))];
    if (!state.benchmarks) { out.push(el("p", { class: "empty" }, t().benchMissing)); return out; }
    out.push(el("div", { class: "score" }, scoreCard(t().blind, state.benchmarks.blind), scoreCard(t().sample, state.benchmarks.sample)));
    return out;
  }

  // ------------------------------------------------------------------ audit
  function viewAudit() {
    const run = state.run;
    const out = header(t().views.audit, t().auditLead);
    if (run.policy) {
      const tb = el("tbody");
      for (const [k, v] of Object.entries(run.policy)) tb.append(el("tr", null, el("td", null, k), el("td", { class: "num" }, v)));
      out.push(el("h3", null, t().thresholds), table(el("thead", null, el("tr", null, el("th", null, t().key2), el("th", { class: "num" }, t().value))), tb));
    }
    const trail = run.audit_trail || {};
    const tb = el("tbody");
    const row = (group, name, h) => tb.append(el("tr", null, el("td", null, group), el("td", null, name), el("td", { class: "hash" }, h || "—")));
    for (const [n, h] of Object.entries(trail.inputs || {})) row(t().inputs, n, h);
    for (const [n, h] of Object.entries(trail.contracts || {})) row(t().contracts, n, h);
    row(t().engineSrc, "engine/**/*.py", trail.engine_source);
    row(t().reportBody, "run.json", trail.report_body_sha256);
    out.push(el("h3", null, t().fingerprints), table(el("thead", null, el("tr", null, el("th", null, ""), el("th", null, t().file), el("th", null, "SHA-256"))), tb));
    if (trail.note) out.push(el("p", { class: "note" }, state.lang === "fr" ? t().trailNote : trail.note));
    out.push(el("h3", null, t().privacy), el("p", null, run.privacy && run.privacy.pii_redaction
      ? `${t().redacted} ${run.privacy.salt_fingerprint}).` : t().notRedacted));
    const lim = el("tbody");
    for (const l of run.known_limits || []) {
      const text = state.lang === "fr" && t().limits[l.id] ? t().limits[l.id] : l.description;
      lim.append(el("tr", null, el("td", null, l.id), el("td", null, text)));
    }
    out.push(el("h3", null, t().limits), table(lim), el("p", { class: "note" }, (run.disclaimer || {})[state.lang] || ""));
    return out;
  }

  // ------------------------------------------------------------------ wiring
  function setView(v) {
    state.view = v;
    state.animate = true;
    closeDrawer();
    render();
    document.getElementById("main").focus();
  }
  document.addEventListener("DOMContentLoaded", () => {
    for (const b of document.querySelectorAll("[data-view]")) b.addEventListener("click", () => setView(b.dataset.view));
    for (const b of document.querySelectorAll("[data-lang]")) b.addEventListener("click", () => { state.lang = b.dataset.lang; render(); });
    document.getElementById("file-input").addEventListener("change", (e) => { const f = e.target.files[0]; if (f) loadFile(f); });
    document.getElementById("demo-btn").addEventListener("click", openDemo);
    document.getElementById("purge-btn").addEventListener("click", purge);
    document.getElementById("drawer-close").addEventListener("click", closeDrawer);
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !document.getElementById("drawer").hidden) closeDrawer(); });
    const params = new URLSearchParams(location.search);
    if (params.get("lang") === "fr") state.lang = "fr";
    render();
    openDemo(); // demo by default, and for ?sample
  });
})();
