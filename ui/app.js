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
      views: { report: "Report preview", source: "Source record", overview: "Overview", exposure: "Exposure", exceptions: "Exceptions register", queue: "Billing support queue",
        controls: "Control library", data: "Data sources and quality", integrity: "Identification and integrity",
        benchmark: "Benchmark", audit: "Audit and governance" },
      asOf: "As of", findings: "findings", blocked: "Blocked: no rule was run", consolidated: "Consolidated in EUR",
      closing: "at the closing rate of", signedBilled: "Signed → billed (ARR)", billedCollected: "Billed → collected (due to date)",
      contracted: "Contracted ARR", billed: "Billed ARR", billedDue: "Billed, due", collected: "Collected",
      notBilled: "not billed", notCollected: "not collected", nothingDue: "Nothing due yet", rate: "collection rate",
      kpis: "Key figures by currency", kpi: "Figure", byRule: "Findings by rule", rule: "Rule", count: "Findings",
      atRiskEur: "At risk (EUR)", anomalies: "Validation anomalies", file: "File", row: "Row", column: "Column",
      value: "Value", expected: "Expected",
      overviewLead: "What was signed, billed and collected, and what each control found. Every amount at risk is to be reviewed by a person.",
      exLead: "Every finding, ranked by severity then by amount in EUR. Select a row to see the evidence.",
      severity: "Severity", currency: "Currency", owner: "Owner", all: "All", entity: "Entity", account: "Account",
      amount: "Amount at risk", action: "Recommended action", shown: (n, t) => `${n} of ${t} shown`,
      noMatch: "No finding matches these filters. Clear one filter to widen the list.",
      evidence: "Values compared", sources: "Source rows", key: "Key", line: "CSV line",
      accountExec: "Account executive", deal: "Deal",
      queueLead: "Failed payments and unmatched receipts to handle, the most urgent first.",
      queueEmpty: "No open payment incident in this report.",
      failure: "Failure reason", daysPastDue: "Days past due", attempts: "Attempts", mrr: "MRR impact", situation: "Situation",
      invoiceTotal: "Invoice total", settled: "Cash settled", pending: "Cash pending", converted: "Other-currency cash (converted)",
      outstanding: "Still owed", copy: "Copy ticket", copied: "Copied", close: "Close",
      banner: "Deterministic Rule Engine · Amount at risk = unverified exposure requiring human review.",
      identity: { demo: "Synthetic demonstration data", local: "Local report — source authenticity not independently verified" },
      benchLead: "The engine runs without the answers; the benchmark then compares its findings to the planted ones. The blind set was built by a separate generator, with other thresholds and another as-of date, and was scored once without changing any rule.",
      blind: "Blind validation set", sample: "Demo set", recall: "Recall", precision: "Precision", severityAgree: "Severity agreement",
      amountsExact: "Amounts exact to the cent", eurGap: "Gap on total EUR exposure", decoys: "Decoys fired", passed: "Pass", failed: "Fail",
      perRule: "Per rule", found: "Found", falsePos: "False positives",
      benchMissing: "Benchmark results are published with the demo only. Run python -m engine.benchmark for your own labelled data.",
      auditLead: "The thresholds this run applied, the fingerprints that tie the report to its exact inputs, and the limits of the method.",
      thresholds: "Active thresholds", key2: "Threshold", fingerprints: "SHA-256 fingerprints", inputs: "Input files", contracts: "Contracts",
      engineSrc: "Engine source", reportBody: "Report body", limits: "Known limits", limitId: "Identifier", limitDescription: "Description", privacy: "Privacy", fpGroup: "Fingerprint group",
      redacted: "Names are pseudonymized with a secret salt (fingerprint", notRedacted: "Names are shown in clear. Use --redact-pii before sharing a report built on real data.",
      emptyTitle: "No report loaded", emptyBody: "Open the demo to explore the synthetic data, or load a run.json produced by the engine. A loaded file stays in this tab's memory and is gone when you clear the session or close the tab.",
      badFile: "This report was not opened, and the report on screen is unchanged: ",
      tooLarge: (mib) => `the file is larger than the ${mib} MiB limit`, renderFail: "it could not be displayed",
      kind: { structure: "structure", consistency: "financial consistency", read: "file" }, shareFindings: "Share of findings", fetchFail: "The demo could not be read. Serve the ui folder over HTTP, for example: python -m http.server 8000 --directory ui",
      sev: { High: "High", Medium: "Medium", Low: "Low" },
      colon: ": ", checks: (p, n) => `Data checks: ${p} of ${n} passed`,
      exposureTotal: "exposure to review, in EUR", findingsN: (n) => `${nf(n)} ${n === 1 ? "finding" : "findings"}`,
      shareOf: (p) => `${p} % of total`, exposure: "Exposure",
      flowTitle: "Where the money stops", flowNote: "Consolidated in EUR at the closing rate. The two stages use different bases, so they are shown side by side, not chained.",
      stageSigned: "Signed → billed", stageSignedBase: "Annualized recurring revenue (ARR)",
      stageBilled: "Billed → collected", stageBilledBase: "Invoices due by the as-of date",
      checksTitle: "Data checks", filesValid: "Files valid", anomaliesN: "Validation anomalies",
      pitInvoices: "Invoices issued after the as-of date", pitCash: "Cash received after the as-of date",
      pitWins: "Deals won after the as-of date", ccyExcluded: "Invoices in another currency than the contract",
      excludedNote: "Rows dated after the cut-off are set aside, not lost: they belong to the next control.",
      byCurrency: "All figures by currency", chain: "Evidence chain",
      heroTitle: "Exposure to review", heroBars: "Each bar is one finding, grouped by rule, height by amount in EUR",
      rulesN: (n) => `${n} rules fired`, openRegister: "Open the register",
      ringTitle: "Collection", ringSub: "Cash received on invoices due by the as-of date", ringLabel: "collected",
      flowSub: "In EUR, at the closing rate.",
      workTitle: "To work today", workSub: "Failed payments and cash gaps, largest first", seeAll: "See the queue",
      ofSource: "of the start", source: { crm: "CRM", billing: "Billing", bank: "Bank", fx: "FX rates" },
      navMonitor: "Monitor", navProof: "Proof", attn: "Human review required",
      decideHead: (leak, n, high) => `${leak} EUR of revenue leakage to verify. ${nf(n)} findings to review, ${nf(high)} rated high.`,
      largest: "Largest items, in EUR", openFinding: "Open finding", statExposure: "Revenue leakage to verify", statFindings: "Findings",
      statRate: "Collection rate", todo: "To do", todoLargest: "Review the largest", todoRegister: "Open the register", todoQueue: "Work the queue",
      exposureT: "Exposure by type", exposureS: "Each exposure is totalled separately. One mark = 5 % of findings.",
      toReview: "To review", toReviewS: "The largest findings, by amount in EUR", viewAll: "View all",
      done: "Done", checksPassed: (p, n) => `${p} of ${n} data checks passed`, readLimits: "Read the known limits", techT: "Technical details", sevBy: "By severity", amountTerm: "The amount at risk", sevNote: "Severity is set by each control's own criteria; high severity is handled first.",
      searchPh: "Search a finding, an account or an owner", filter: "Filter", nOfM: (n, m) => `${nf(n)} of ${nf(m)} findings`, pageShown: (n, m) => `Showing ${nf(n)} of ${nf(m)}`, pageMore: (n) => `Show ${nf(n)} more`,
      selectOne: "Select a finding on the left.", nextStep: "Next step", inEur: "In EUR, at the closing rate", entityT: "Entity",
      details: "Details", runTitle: (d) => `Control as of ${d}`, keys: "Use ↑ ↓ to move through the list, Home and End to jump to its ends.",
      navControls: "Controls",
      expLead: "Six exposures, each totalled separately: amounts owed to the company and amounts it owes are never added together. Each amount remains to be reviewed.",
      expNoTotal: "Not additive", expOpen: "Open exposure", expMeaning: "What it means", expDefinition: "How the engine totals it",
      expByCcy: "By currency, in the currency of each finding", expByCcyS: "Not converted, so the currencies are not added together. The consolidated figure above uses the closing rate.",
      expByRule: "Rules behind it", expLargest: "Largest findings in this exposure", expNone: "No finding in this exposure in this run.",
      openN: (n) => `Open the ${nf(n)} ${n === 1 ? "finding" : "findings"}`, backTo: (x) => `Back to ${x}`,
      ctlLead: "The nine controls applied to this report, and what each one found.",
      ctlOwner: "Accountable function", ctlDefinition: "Definition", ctlTrigger: "Triggers when", ctlAmount: "Amount at risk", ctlSeverity: "Severity",
      ctlThresholds: "Thresholds applied in this run", ctlNoThreshold: "This control uses no configurable threshold.",
      ctlExposures: "Exposures it can produce", ctlResult: "Result in this run", ctlSpec: "Source: contracts/README.md, section Rules. Thresholds are read from the report; they are changed in revops_policy.csv, not here.",
      ctlFired: "Findings", ctlClear: "No finding", ctlNotRun: "Not run", ctlNotRunS: "The data checks blocked this run, so no control was run.",
      ctlClearS: "This control found nothing in this run. That covers only what the rule checks (see its definition and the known limits).",
      ctlFiles: "Input files cited as evidence", sevSplit: "By severity",
      dataLead: "The files used for this control, whether each one is valid, and the rows set aside by the cut-off date. If a file is not valid, no control is run.",
      dataSources: "Source files", dataSourcesS: "Each file is checked against its contract in contracts/ before any rule runs.",
      rows: "Rows", contract: "Contract", status: "Status", fingerprint: "SHA-256",
      dataPassed: "Matches its contract", dataFailed: (n) => `${nf(n)} ${n === 1 ? "anomaly" : "anomalies"}`,
      dataErrors: "Validation errors", dataErrorsS: "Rows that do not match the expected format.",
      dataNoErrors: "No validation error: every file matched its contract.", pitTitle: "Set aside by the cut-off date", allFiles: "All files",
      dataBlocked: (n) => `Blocked: ${n} validation ${n === 1 ? "error" : "errors"}. Correct the source files and run the engine again; nothing below the data checks was computed.`,
      intLead: "Checks that the report on screen is exactly the one the engine produced.",
      intFile: "File fingerprint", intFileS: "Is the file loaded the one the engine wrote?",
      intBody: "Report seal", intBodyS: "Has the content been changed since it was produced?",
      intPublished: "Published fingerprint", intSidecar: "Compare with a run.json.sha256 file", intFileTech: "SHA-256 of the exact bytes loaded; the engine writes the same digest to run.json.sha256.", intBodyTech: "SHA-256 of the report with report_body_sha256 left empty, recomputed here from the parsed report.", intSidecarBtn: "Load run.json.sha256",
      intComputed: "Computed here", intExpected: "Expected", intMatch: "Matches", intMismatch: "Does not match", intNotComputed: "Not computed",
      intNoCrypto: "This browser did not compute the fingerprint: it needs a secure page (HTTPS or localhost).",
      evidenceReading: "Checking this file…", evidenceReadError: "The file could not be read. Select it again.",
      intBadSidecar: "This file is not a sha256 checksum: expected 64 hexadecimal characters.",
      intMismatchBody: "The seal recomputed here differs from the one in the report: the body was changed after the engine sealed it, or it was written by another serializer. Check it with the engine before relying on it.",
      intScope: "A matching fingerprint means the bytes agree with the reference supplied. The same person can produce both. The origin and completeness of the data remain unverified.",
      intInputs: "Input and contract fingerprints, as recorded by the engine",
      intIdentT: "Identification", intIdent: "Identified as", intVersion: "Report format and engine", intAuth: "Independent verification",
      intAuthDemo: "Not applicable: synthetic data published with this viewer", intAuthLocal: "Not performed: the viewer cannot establish where a local report came from",
      intSig: "Source signature", intSigNone: "Not available: the engine does not sign its reports", intAuthTag: "Source authenticity not verified",
      pos: (i, n) => `Finding ${nf(i)} of ${nf(n)}`, fxRate: (c, r, d) => `1 EUR = ${r} ${c}, closing rate of ${d}`, fxSource: "Rate read from the report (kpis.fx_closing_rates), taken by the engine from fx_rates.csv",
      fxMissing: (c) => `Converted from ${c} by the engine; the report states no closing rate for ${c}`, fxRateCol: "Closing rate (1 EUR =)",
      fxLimit: "One closing rate for every date, not the transaction-date rate (known limit fx_closing_rate).",
      qByExp: "Tickets by exposure", qExpTotal: "EUR totals by exposure, as the engine computed them over all rules",
      sameCcy: "Already in EUR", inputFp: "Input SHA-256", openAudit: "See every fingerprint in Audit",
      qAll: "All", qSearch: "Search an account or an entity", qCount: (n) => `${nf(n)} tickets`, qNone: "No ticket matches.", readMore: "Read more", readLess: "Read less",
      sessionT: "This session", sessionS: "What the viewer did since this page opened. Nothing is kept once it closes.",
      evSearch: "Search the events", evNone: "No event matches.", actor: "Viewer",
      ev: { demo: "Demo report opened", local: "Local report opened", refused: "Report refused", purge: "Session cleared" },
      loading: "Checking the report… The report on screen stays until the new one is validated.", loadingFirst: "Opening the report…",
      noFindings: "This report is valid and has no finding: the nine controls ran and none fired. That covers only what each rule checks (see the known limits).",
      srcLead: "The row a finding cites, as the report records it. The report holds the citation, not the row: its content is shown only from a copy you load and that matches the engine's fingerprint.",
      srcCite: "Citation", srcLine: "Line in the file", srcKey: "Key", srcRecorded: "SHA-256 recorded by the engine", srcUnknown: "This report cites no such file.",
      srcCitedBy: "Findings citing this row", srcAnoms: "Validation anomalies on this row", srcNone: "No finding cites this row.",
      srcRowT: "Row content", srcRowS: "Load the same file from your copy of the inputs. It is read in this tab only, checked against the SHA-256 the engine recorded, and never sent anywhere.",
      srcLoad: (f) => `Load ${f}`, srcMatch: "SHA-256 matches the fingerprint in this report.", srcNotLoaded: "Not loaded. The original file is not part of the report.",
      srcMismatch: "File rejected because its SHA-256 differs from the report. The row is hidden.",
      srcNoCrypto: "This browser cannot compute SHA-256 here (it needs HTTPS or localhost), so the row is not shown.",
      srcNoHash: "The report records no SHA-256 for this file, so a loaded copy cannot be checked and the row is not shown.",
      srcNoLine: (n) => `The file has no record on line ${n}.`, srcKeyMissing: (k) => `The record on that line does not contain ${k}: the citation and the file disagree, so the row is not shown.`,
      srcTooLarge: "This file is larger than the 50 MB the contracts allow.", srcNotText: "This file is not UTF-8 text.", openRecord: "Open the record",
      anT: "Validation anomaly", anOf: (i, n) => `Anomaly ${i} of ${n}`, anValue: "Value as written", anExpected: "What the contract expects",
      anEffect: "Effect", anBlocks: "The run is blocked: no control ran on this report.", anOpen: "Open the row", anWhole: "Whole file",
      metaT: "Declared in the file", metaS: "A declaration by the report, not a certificate.",
      metaSchema: "Report format", metaTool: "Tool", metaEngine: "Engine version", metaAsOf: "As-of date", metaStatus: "Status", metaCcy: "Reporting currency",
      metaFxDate: "Closing-rate date", metaPii: "Name pseudonymization", metaAlgo: "Fingerprint algorithm", metaRows: "Rows read", metaOn: "On", metaOff: "Off",
      limRun: "Listed by this report", limSpec: "In the control specification",
      ctlLimits: "Known limits", ctlLimitsS: "From contracts/README.md (Known limits) and the limits this report lists.",
      ctlNoLimit: "The specification names no limit specific to this control. The run's general limits still apply.",
      ctlMulti: "This control produces several exposures with different economic meanings, so its amounts are not combined. See each exposure.",
      ctlMultiS: "Several exposures", expShare: "Share of findings",
      rptLead: "A read-only summary of this report, ready to print.",
      rptPrint: "Print", rptHigh: "High severity", rptChecks: "Data checks", rptByRule: "Findings by control", rptAsOf: "As of",
      rptScope: "Amounts are unverified exposures for human review, consolidated in EUR at the closing rate. They are never added across exposures.",
      situations: { no_cash: "No cash received", partial: "Partial payment", pending_only: "Covered by pending cash",
        overpaid: "Overpaid", paid_in_other_currency: "Paid in another currency" },
    },
    fr: {
      subtitle: "Contrôles contrat, facture et encaissement",
      demo: "Démo · Données fictives", local: "Fichier local · en mémoire uniquement",
      load: "Charger run.json", openDemo: "Ouvrir la démo", purge: "Effacer la session",
      views: { report: "Aperçu du rapport", source: "Enregistrement source", overview: "Vue d'ensemble", exposure: "Exposition", exceptions: "Registre des exceptions", queue: "File support facturation",
        controls: "Bibliothèque de contrôles", data: "Sources et qualité des données", integrity: "Identification et intégrité",
        benchmark: "Benchmark", audit: "Audit et gouvernance" },
      asOf: "Au", findings: "constats", blocked: "Bloqué : aucune règle exécutée", consolidated: "Consolidé en EUR",
      closing: "au taux de clôture du", signedBilled: "Signé → facturé (ARR)", billedCollected: "Facturé → encaissé (échu à date)",
      contracted: "ARR contracté", billed: "ARR facturé", billedDue: "Facturé, échu", collected: "Encaissé",
      notBilled: "non facturé", notCollected: "non encaissé", nothingDue: "Rien d'échu pour l'instant", rate: "taux d'encaissement",
      kpis: "Chiffres clés par devise", kpi: "Indicateur", byRule: "Constats par règle", rule: "Règle", count: "Constats",
      atRiskEur: "À risque (EUR)", anomalies: "Anomalies de validation", file: "Fichier", row: "Ligne", column: "Colonne",
      value: "Valeur", expected: "Attendu",
      overviewLead: "Ce qui a été signé, facturé et encaissé, et ce que chaque contrôle a relevé. Chaque montant à risque reste à vérifier par une personne.",
      exLead: "Tous les constats, classés par sévérité puis par montant en EUR. Sélectionnez une ligne pour voir la preuve.",
      severity: "Sévérité", currency: "Devise", owner: "Responsable", all: "Tous", entity: "Entité", account: "Compte",
      amount: "Montant à risque", action: "Action recommandée", shown: (n, t) => `${n} sur ${t} affichés`,
      noMatch: "Aucun constat ne correspond à ces filtres. Retirez un filtre pour élargir la liste.",
      evidence: "Valeurs comparées", sources: "Lignes sources", key: "Clé", line: "Ligne CSV",
      accountExec: "Commercial", deal: "Deal",
      queueLead: "Paiements en échec et encaissements manquants à traiter, les plus urgents en tête.",
      queueEmpty: "Aucun incident de paiement ouvert dans ce rapport.",
      failure: "Motif d'échec", daysPastDue: "Jours de retard", attempts: "Tentatives", mrr: "Impact MRR", situation: "Situation",
      invoiceTotal: "Total facture", settled: "Encaissé", pending: "En attente", converted: "Encaissé dans une autre devise (converti)",
      outstanding: "Reste dû", copy: "Copier le ticket", copied: "Copié", close: "Fermer",
      banner: "Moteur de règles déterministe · Montant à risque = exposition non vérifiée, à revoir par une personne.",
      identity: { demo: "Données de démonstration fictives", local: "Rapport local — authenticité de la source non vérifiée indépendamment" },
      benchLead: "Le moteur s'exécute sans les réponses ; le benchmark compare ensuite ses constats aux cas plantés. Le jeu en aveugle vient d'un générateur séparé, avec d'autres seuils et une autre date de référence, et a été noté une seule fois sans modifier aucune règle.",
      blind: "Jeu de validation en aveugle", sample: "Jeu de démo", recall: "Rappel", precision: "Précision", severityAgree: "Sévérités concordantes",
      amountsExact: "Montants exacts au centime", eurGap: "Écart sur l'exposition totale en EUR", decoys: "Leurres déclenchés", passed: "Réussi", failed: "Échec",
      perRule: "Par règle", found: "Trouvés", falsePos: "Faux positifs",
      benchMissing: "Les résultats du benchmark ne sont publiés qu'avec la démo. Lancez python -m engine.benchmark sur vos propres données annotées.",
      auditLead: "Les seuils appliqués par ce rapport, les empreintes qui le lient à ses entrées exactes, et les limites de la méthode.",
      thresholds: "Seuils actifs", key2: "Seuil", fingerprints: "Empreintes SHA-256", inputs: "Fichiers d'entrée", contracts: "Contrats",
      engineSrc: "Code du moteur", reportBody: "Corps du rapport", limits: "Limites connues", limitId: "Identifiant", limitDescription: "Description", privacy: "Confidentialité", fpGroup: "Groupe d'empreintes",
      redacted: "Les noms sont pseudonymisés avec un sel secret (empreinte", notRedacted: "Les noms apparaissent en clair. Utilisez --redact-pii avant de partager un rapport construit sur des données réelles.",
      emptyTitle: "Aucun rapport chargé", emptyBody: "Ouvrez la démo pour explorer les données fictives, ou chargez un run.json produit par le moteur. Un fichier chargé reste dans la mémoire de cet onglet et disparaît quand vous effacez la session ou fermez l'onglet.",
      badFile: "Ce rapport n'a pas été ouvert ; le rapport affiché est inchangé : ",
      tooLarge: (mib) => `le fichier dépasse la limite de ${mib} Mio`, renderFail: "il n'a pas pu être affiché",
      kind: { structure: "structure", consistency: "cohérence financière", read: "fichier" }, shareFindings: "Part des constats", fetchFail: "La démo n'a pas pu être lue. Servez le dossier ui en HTTP, par exemple : python -m http.server 8000 --directory ui",
      sev: { High: "Élevée", Medium: "Moyenne", Low: "Faible" },
      colon: " : ", checks: (p, n) => `Contrôles des données : ${p} sur ${n} réussis`,
      exposureTotal: "d'exposition à vérifier, en EUR", findingsN: (n) => `${nf(n)} constat${n > 1 ? "s" : ""}`,
      shareOf: (p) => `${p} % du total`, exposure: "Exposition",
      flowTitle: "Où l'argent s'arrête", flowNote: "Consolidé en EUR au taux de clôture. Les deux étapes n'ont pas la même base : elles sont montrées côte à côte, pas enchaînées.",
      stageSigned: "Signé → facturé", stageSignedBase: "Revenu récurrent annualisé (ARR)",
      stageBilled: "Facturé → encaissé", stageBilledBase: "Factures échues à la date de référence",
      checksTitle: "Contrôles des données", filesValid: "Fichiers valides", anomaliesN: "Anomalies de validation",
      pitInvoices: "Factures émises après la date de référence", pitCash: "Encaissements reçus après la date de référence",
      pitWins: "Deals gagnés après la date de référence", ccyExcluded: "Factures dans une autre devise que le contrat",
      excludedNote: "Les lignes datées après l'arrêté sont mises de côté, pas perdues : elles relèvent du contrôle suivant.",
      byCurrency: "Tous les chiffres par devise", chain: "Chaîne de preuves",
      heroTitle: "Exposition à vérifier", heroBars: "Chaque barre est un constat, groupé par règle, hauteur selon le montant en EUR",
      rulesN: (n) => `${n} règles déclenchées`, openRegister: "Ouvrir le registre",
      ringTitle: "Encaissement", ringSub: "Cash reçu sur les factures échues à la date de référence", ringLabel: "encaissé",
      flowSub: "En EUR, au taux de clôture.",
      workTitle: "À traiter aujourd'hui", workSub: "Paiements en échec et écarts d'encaissement, les plus gros d'abord", seeAll: "Voir la file",
      ofSource: "du départ", source: { crm: "CRM", billing: "Facturation", bank: "Banque", fx: "Taux de change" },
      navMonitor: "Suivi", navProof: "Preuves", attn: "Revue humaine requise",
      decideHead: (leak, n, high) => `${leak} EUR de fuite de revenus à vérifier. ${nf(n)} constats à revoir, dont ${nf(high)} de gravité élevée.`,
      largest: "Plus gros montants, en EUR", openFinding: "Ouvrir le constat", statExposure: "Fuite de revenus à vérifier", statFindings: "Constats",
      statRate: "Taux d'encaissement", todo: "À faire", todoLargest: "Revoir les plus gros", todoRegister: "Ouvrir le registre", todoQueue: "Traiter la file",
      exposureT: "Exposition par type", exposureS: "Chaque exposition est totalisée séparément. Un trait = 5 % des constats.",
      toReview: "À vérifier", toReviewS: "Les plus gros constats, par montant en EUR", viewAll: "Tout voir",
      done: "Fait", checksPassed: (p, n) => `${p} contrôles des données sur ${n} réussis`, readLimits: "Lire les limites connues", techT: "Détails techniques", sevBy: "Par gravité", amountTerm: "Le montant à risque", sevNote: "La gravité est fixée par les critères de chaque contrôle ; une gravité élevée se traite en premier.",
      searchPh: "Chercher un constat, un compte ou un responsable", filter: "Filtrer", nOfM: (n, m) => `${nf(n)} constats sur ${nf(m)}`, pageShown: (n, m) => `${nf(n)} affichés sur ${nf(m)}`, pageMore: (n) => `Afficher ${nf(n)} de plus`,
      selectOne: "Choisissez un constat à gauche.", nextStep: "Prochaine étape", inEur: "En EUR, au taux de clôture", entityT: "Entité",
      details: "Détails", runTitle: (d) => `Contrôle au ${d}`, keys: "Utilisez ↑ ↓ pour parcourir la liste, Début et Fin pour aller à ses extrémités.",
      navControls: "Contrôles",
      expLead: "Six expositions, totalisées séparément : les sommes dues à l'entreprise et celles qu'elle doit ne sont jamais additionnées. Chaque montant reste à vérifier.",
      expNoTotal: "Non additionnables", expOpen: "Ouvrir l'exposition", expMeaning: "Ce que cela signifie", expDefinition: "Comment le moteur la totalise",
      expByCcy: "Par devise, dans la devise de chaque constat", expByCcyS: "Non converti : les devises ne sont pas additionnées entre elles. Le chiffre consolidé ci-dessus utilise le taux de clôture.",
      expByRule: "Règles à l'origine", expLargest: "Plus gros constats de cette exposition", expNone: "Aucun constat dans cette exposition pour ce contrôle.",
      openN: (n) => `Ouvrir ${n === 1 ? "le constat" : `les ${nf(n)} constats`}`, backTo: (x) => `Retour à ${x}`,
      ctlLead: "Les neuf contrôles appliqués à ce rapport, et ce que chacun a relevé.",
      ctlOwner: "Fonction responsable", ctlDefinition: "Définition", ctlTrigger: "Se déclenche quand", ctlAmount: "Montant à risque", ctlSeverity: "Sévérité",
      ctlThresholds: "Seuils appliqués dans ce contrôle", ctlNoThreshold: "Ce contrôle n'utilise aucun seuil paramétrable.",
      ctlExposures: "Expositions qu'il peut produire", ctlResult: "Résultat de ce contrôle", ctlSpec: "Source : contracts/README.md, section Rules. Les seuils sont lus dans le rapport ; ils se modifient dans revops_policy.csv, pas ici.",
      ctlFired: "Constats", ctlClear: "Aucun constat", ctlNotRun: "Non exécuté", ctlNotRunS: "Les contrôles des données ont bloqué ce rapport : aucun contrôle n'a été exécuté.",
      ctlClearS: "Ce contrôle n'a rien trouvé ici. Cela ne couvre que ce que la règle vérifie (voir sa définition et les limites connues).",
      ctlFiles: "Fichiers d'entrée cités en preuve", sevSplit: "Par sévérité",
      dataLead: "Les fichiers utilisés pour ce contrôle, leur validité, et les lignes écartées par la date d'arrêté. Si un fichier n'est pas valide, aucun contrôle n'est exécuté.",
      dataSources: "Fichiers sources", dataSourcesS: "Chaque fichier est vérifié contre son contrat dans contracts/ avant toute règle.",
      rows: "Lignes", contract: "Contrat", status: "Statut", fingerprint: "SHA-256",
      dataPassed: "Conforme à son contrat", dataFailed: (n) => `${nf(n)} anomalie${n > 1 ? "s" : ""}`,
      dataErrors: "Erreurs de validation", dataErrorsS: "Lignes non conformes au format attendu.",
      dataNoErrors: "Aucune erreur de validation : chaque fichier est conforme à son contrat.", pitTitle: "Écarté par la date d'arrêté", allFiles: "Tous les fichiers",
      dataBlocked: (n) => `Bloqué : ${n} erreur${n > 1 ? "s" : ""} de validation. Corrigez les fichiers sources et relancez le moteur ; rien au-delà des contrôles des données n'a été calculé.`,
      intLead: "Vérifie que le rapport affiché est exactement celui produit par le moteur.",
      intFile: "Empreinte du fichier", intFileS: "Le fichier chargé est-il celui écrit par le moteur ?",
      intBody: "Sceau du rapport", intBodyS: "Le contenu a-t-il été modifié depuis sa production ?",
      intPublished: "Empreinte publiée", intSidecar: "Comparer avec un fichier run.json.sha256", intFileTech: "SHA-256 des octets exacts chargés ; le moteur écrit la même empreinte dans run.json.sha256.", intBodyTech: "SHA-256 du rapport avec report_body_sha256 laissé vide, recalculé ici à partir du rapport lu.", intSidecarBtn: "Charger run.json.sha256",
      intComputed: "Calculée ici", intExpected: "Attendue", intMatch: "Concorde", intMismatch: "Ne concorde pas", intNotComputed: "Non calculée",
      intNoCrypto: "Ce navigateur n'a pas calculé l'empreinte : il faut une page sécurisée (HTTPS ou localhost).",
      evidenceReading: "Vérification du fichier…", evidenceReadError: "Échec de la lecture. Sélectionnez à nouveau le fichier.",
      intBadSidecar: "Ce fichier n'est pas une somme sha256 : 64 caractères hexadécimaux attendus.",
      intMismatchBody: "Le sceau recalculé ici diffère de celui du rapport : le corps a été modifié après le scellement, ou il a été écrit par un autre sérialiseur. Vérifiez-le avec le moteur avant de vous y fier.",
      intScope: "La concordance indique que les octets correspondent à la référence fournie. Une même personne peut produire les deux. L’origine et l’exhaustivité des données restent à vérifier.",
      intInputs: "Empreintes des entrées et des contrats, telles qu'enregistrées par le moteur",
      intIdentT: "Identification", intIdent: "Identifié comme", intVersion: "Format du rapport et moteur", intAuth: "Vérification indépendante",
      intAuthDemo: "Sans objet : données fictives publiées avec ce viewer", intAuthLocal: "Non effectuée : le viewer ne peut pas établir l'origine d'un rapport local",
      intSig: "Signature de source", intSigNone: "Non disponible : le moteur ne signe pas ses rapports", intAuthTag: "Authenticité de la source non vérifiée",
      pos: (i, n) => `Constat ${nf(i)} sur ${nf(n)}`, fxRate: (c, r, d) => `1 EUR = ${r} ${c}, taux de clôture du ${d}`, fxSource: "Taux lu dans le rapport (kpis.fx_closing_rates), pris par le moteur dans fx_rates.csv",
      fxMissing: (c) => `Converti depuis ${c} par le moteur ; le rapport n'indique pas de taux de clôture pour ${c}`, fxRateCol: "Taux de clôture (1 EUR =)",
      fxLimit: "Un seul taux de clôture pour toutes les dates, pas celui de la date de transaction (limite connue fx_closing_rate).",
      qByExp: "Tickets par exposition", qExpTotal: "Totaux EUR par exposition, tels que le moteur les a calculés sur toutes les règles",
      sameCcy: "Déjà en EUR", inputFp: "SHA-256 de l'entrée", openAudit: "Voir toutes les empreintes dans Audit",
      qAll: "Tous", qSearch: "Chercher un compte ou une entité", qCount: (n) => `${nf(n)} tickets`, qNone: "Aucun ticket ne correspond.", readMore: "Lire plus", readLess: "Réduire",
      sessionT: "Cette session", sessionS: "Ce que la visionneuse a fait depuis l'ouverture de cette page. Rien n'est conservé à sa fermeture.",
      evSearch: "Chercher un événement", evNone: "Aucun événement ne correspond.", actor: "Visionneuse",
      ev: { demo: "Rapport de démo ouvert", local: "Rapport local ouvert", refused: "Rapport refusé", purge: "Session effacée" },
      loading: "Vérification du rapport… Le rapport affiché reste en place tant que le nouveau n'est pas validé.", loadingFirst: "Ouverture du rapport…",
      noFindings: "Ce rapport est valide et ne contient aucun constat : les neuf contrôles ont tourné sans se déclencher. Cela ne couvre que ce que chaque règle vérifie (voir les limites connues).",
      srcLead: "La ligne citée par un constat, telle que le rapport l'enregistre. Le rapport contient la citation, pas la ligne : son contenu n'est affiché qu'à partir d'une copie que vous chargez et dont l'empreinte concorde avec celle du moteur.",
      srcCite: "Citation", srcLine: "Ligne dans le fichier", srcKey: "Clé", srcRecorded: "SHA-256 enregistré par le moteur", srcUnknown: "Ce rapport ne cite aucun fichier de ce nom.",
      srcCitedBy: "Constats citant cette ligne", srcAnoms: "Anomalies de validation sur cette ligne", srcNone: "Aucun constat ne cite cette ligne.",
      srcRowT: "Contenu de la ligne", srcRowS: "Chargez le même fichier depuis votre copie des entrées. Il est lu dans cet onglet seulement, vérifié contre le SHA-256 enregistré par le moteur, et n'est envoyé nulle part.",
      srcLoad: (f) => `Charger ${f}`, srcMatch: "Le SHA-256 concorde avec l’empreinte indiquée dans ce rapport.", srcNotLoaded: "Non chargé. Le fichier d'origine ne fait pas partie du rapport.",
      srcMismatch: "Le SHA-256 diffère de celui du rapport. La ligne reste masquée.",
      srcNoCrypto: "Ce navigateur ne peut pas calculer le SHA-256 ici (il faut HTTPS ou localhost) : la ligne n'est pas affichée.",
      srcNoHash: "Le rapport n'enregistre aucun SHA-256 pour ce fichier : une copie chargée ne peut pas être vérifiée et la ligne n'est pas affichée.",
      srcNoLine: (n) => `Le fichier n'a pas d'enregistrement à la ligne ${n}.`, srcKeyMissing: (k) => `L'enregistrement de cette ligne ne contient pas ${k} : la citation et le fichier divergent, la ligne n'est donc pas affichée.`,
      srcTooLarge: "Ce fichier dépasse les 50 Mo admis par les contrats.", srcNotText: "Ce fichier n'est pas du texte UTF-8.", openRecord: "Ouvrir l'enregistrement",
      anT: "Anomalie de validation", anOf: (i, n) => `Anomalie ${i} sur ${n}`, anValue: "Valeur telle qu'écrite", anExpected: "Ce que le contrat attend",
      anEffect: "Effet", anBlocks: "Le contrôle est bloqué : aucune règle n'a tourné sur ce rapport.", anOpen: "Ouvrir la ligne", anWhole: "Fichier entier",
      metaT: "Déclaré dans le fichier", metaS: "Une déclaration du rapport, pas un certificat.",
      metaSchema: "Format du rapport", metaTool: "Outil", metaEngine: "Version du moteur", metaAsOf: "Date de référence", metaStatus: "Statut", metaCcy: "Devise de reporting",
      metaFxDate: "Date du taux de clôture", metaPii: "Pseudonymisation des noms", metaAlgo: "Algorithme d'empreinte", metaRows: "Lignes lues", metaOn: "Activée", metaOff: "Désactivée",
      limRun: "Listées par ce rapport", limSpec: "Dans la spécification des contrôles",
      ctlLimits: "Limites connues", ctlLimitsS: "D'après contracts/README.md (Known limits) et les limites listées par ce rapport.",
      ctlNoLimit: "La spécification ne nomme aucune limite propre à ce contrôle. Les limites générales du rapport s'appliquent.",
      ctlMulti: "Ce contrôle produit plusieurs expositions de sens économique différent : ses montants ne sont pas additionnés. Voir chaque exposition.",
      ctlMultiS: "Plusieurs expositions", expShare: "Part des constats",
      rptLead: "Une synthèse en lecture seule de ce rapport, prête à imprimer.",
      rptPrint: "Imprimer", rptHigh: "Gravité élevée", rptChecks: "Contrôles des données", rptByRule: "Constats par contrôle", rptAsOf: "Au",
      rptScope: "Les montants sont des expositions non vérifiées, à revoir par une personne, consolidées en EUR au taux de clôture. Ils ne sont jamais additionnés entre expositions.",
      situations: { no_cash: "Aucun encaissement", partial: "Paiement partiel", pending_only: "Couvert par un encaissement en attente",
        overpaid: "Trop-perçu", paid_in_other_currency: "Payé dans une autre devise" },
      limitText: { fx_closing_rate: "La consolidation en EUR utilise le seul taux de clôture de la date de référence, pas les taux des dates de transaction.",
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
  const SOURCE_KIND = { "crm_deals.csv": "crm", "billing_invoices.csv": "billing", "bank_settlements.csv": "bank", "fx_rates.csv": "fx" };

  // The nine controls as contracts/README.md (section Rules, Exposure and Thresholds) defines them. The viewer shows
  // this text; it never applies it. tests/test_ui.py keeps owners, exposures and thresholds equal to the engine's.
  const BANDS = { en: "By EUR amount: High ≥ 1,000; Medium ≥ 100; Low otherwise.", fr: "Selon le montant en EUR : élevée ≥ 1 000 ; moyenne ≥ 100 ; faible sinon." };
  // Rule-specific limits, quoted from contracts/README.md, section "Known limits" (the heading of each is the key the
  // test checks against the README). A report limit whose text names the rule code is shown with them.
  const RULE_LIMITS = {
    statuses: { heading: "Statuses are read as exported.", rules: ["R5_INVOICE_CASH_GAP"], en: "Statuses are read as exported: an invoice paid after the as-of date shows as paid with no cash, and R5 reports no_cash.",
      fr: "Les statuts sont lus tels qu'exportés : une facture payée après la date de référence apparaît payée sans encaissement, et R5 signale no_cash." },
    periods: { heading: "Periods are matched by calendar month.", rules: ["R9_BILLING_GAP"], en: "Periods are matched by calendar month: a contract closed on the 31st and billed on the 1st is one period out of step.",
      fr: "Les périodes sont rapprochées par mois civil : un contrat signé le 31 et facturé le 1er est décalé d'une période." },
    one_invoice: { heading: "One invoice bills one period.", rules: ["R2_CONTRACT_INVOICE_MISMATCH", "R9_BILLING_GAP"], en: "One invoice bills one period: a prepaid multi-period invoice shows as overbilled (R2) and leaves later periods unbilled (R9).",
      fr: "Une facture couvre une période : une facture prépayée sur plusieurs périodes apparaît surfacturée (R2) et laisse les suivantes non facturées (R9)." },
    r4_currency: { heading: "R4 counts cash in the invoice currency only.", rules: ["R4_FAILED_PAYMENT_DUNNING"], en: "R4 counts cash in the invoice currency only: part of an unpaid invoice paid in another currency is still chased.",
      fr: "R4 ne compte que l'encaissement dans la devise de la facture : une partie payée dans une autre devise est encore relancée." },
    end_date: { heading: "No contract end date.", rules: ["R9_BILLING_GAP"], en: "No contract end date: a churned contract still closed_won keeps generating R9 findings until the CRM is updated.",
      fr: "Pas de date de fin de contrat : un contrat résilié encore closed_won continue de produire des constats R9 tant que le CRM n'est pas mis à jour." },
  };
  const RULE_SPEC = {
    R1_UNBILLED_WON: { owner: "Billing Lead", exposures: ["revenue_leakage"], thresholds: ["max_days_close_to_invoice"],
      en: ["Won deal with no non-void invoice at all, and at least one due period.", "Due periods × expected amount.", "High."],
      fr: ["Deal gagné sans aucune facture non annulée, avec au moins une période échue.", "Périodes échues × montant attendu.", "Élevée."] },
    R2_CONTRACT_INVOICE_MISMATCH: { owner: "Billing Lead", exposures: ["revenue_leakage", "customer_liability", "to_verify"], thresholds: ["amount_tolerance"],
      en: ["Non-void invoice that is not an R8 copy, and either (a) its deal is not won, (b) its currency differs from the deal, or (c) its billed amount differs from the expected amount by more than the tolerance.",
        "(a) Billed + tax, in the invoice currency; (b) the full expected amount; (c) |billed − expected|.",
        "(a) By EUR amount (High ≥ 1,000; Medium ≥ 100; Low otherwise); (b) High; (c) High if ≥ 1,000, Medium if ≥ 100, Low otherwise, in the contract currency."],
      fr: ["Facture non annulée qui n'est pas une copie R8, et (a) dont le deal n'est pas gagné, ou (b) dont la devise diffère de celle du deal, ou (c) dont le montant facturé s'écarte du montant attendu de plus que la tolérance.",
        "(a) Facturé + taxes, dans la devise de la facture ; (b) le montant attendu complet ; (c) |facturé − attendu|.",
        "(a) Selon le montant en EUR (élevée ≥ 1 000 ; moyenne ≥ 100 ; faible sinon) ; (b) élevée ; (c) élevée si ≥ 1 000, moyenne si ≥ 100, faible sinon, dans la devise du contrat."] },
    R3_UNAUTHORIZED_DISCOUNT: { owner: "VP Sales", exposures: ["revenue_leakage"], thresholds: ["max_discount_pct_without_approval"],
      en: ["Won deal whose discount is above max_discount_pct_without_approval, and whose approval status is not approved.", "12 × list MRR × (discount − cap) / 100.", "High if the discount was rejected; Medium otherwise."],
      fr: ["Deal gagné dont la remise dépasse max_discount_pct_without_approval, sans statut d'approbation approuvé.", "12 × MRR catalogue × (remise − plafond) / 100.", "Élevée si la remise a été refusée ; moyenne sinon."] },
    R4_FAILED_PAYMENT_DUNNING: { owner: "Billing Support", exposures: ["collections"], thresholds: ["dunning_critical_attempts", "dunning_critical_days_past_due"],
      en: ["Invoice of a won deal, not an R8 copy, with an outstanding amount above the tolerance, and either failed or past due, or open after its due date.", "The outstanding amount.",
        "High if attempts ≥ dunning_critical_attempts or days past due ≥ dunning_critical_days_past_due; Medium otherwise."],
      fr: ["Facture d'un deal gagné, hors copie R8, avec un reste dû au-dessus de la tolérance, en échec ou en retard, ou ouverte après son échéance.", "Le montant restant dû.",
        "Élevée si tentatives ≥ dunning_critical_attempts ou jours de retard ≥ dunning_critical_days_past_due ; moyenne sinon."] },
    R5_INVOICE_CASH_GAP: { owner: "AR / Billing Ops", exposures: ["revenue_leakage", "customer_liability", "to_verify"], thresholds: ["amount_tolerance"],
      en: ["Paid invoice of a won deal, not an R8 copy, whose cash received differs from billed + tax by more than the tolerance.",
        "Depends on the situation: no cash, partial payment, pending cash only, overpaid, or paid in another currency (contracts/README.md, R5 in detail).",
        "High for no cash; Medium for a partial payment or an overpayment; Low for pending cash only or payment in another currency."],
      fr: ["Facture payée d'un deal gagné, hors copie R8, dont le cash reçu s'écarte du facturé + taxes de plus que la tolérance.",
        "Selon la situation : aucun encaissement, paiement partiel, encaissement en attente seulement, trop-perçu, ou paiement dans une autre devise (contracts/README.md, R5 in detail).",
        "Élevée sans encaissement ; moyenne pour un paiement partiel ou un trop-perçu ; faible pour un encaissement en attente ou un paiement dans une autre devise."] },
    R6_FX_RATE_DISCREPANCY: { owner: "Treasury", exposures: ["revenue_leakage", "customer_liability"], thresholds: ["fx_tolerance_pct"],
      en: ["Settled movement paid in another currency than instructed, whose implicit rate deviates from the reference cross rate on the settlement date by more than fx_tolerance_pct, in either direction.",
        "|instructed amount − settled amount / reference rate|, in the instructed currency.", BANDS.en],
      fr: ["Mouvement encaissé dans une autre devise que celle demandée, dont le taux implicite s'écarte du taux croisé de référence à la date d'encaissement de plus que fx_tolerance_pct, dans un sens ou dans l'autre.",
        "|montant demandé − montant encaissé / taux de référence|, dans la devise demandée.", BANDS.fr] },
    R7_UNAPPLIED_CASH: { owner: "AR / Billing Ops", exposures: ["unapplied_cash"], thresholds: [],
      en: ["Settled movement with no invoice, tied to a void invoice, or tied to an invoice not yet issued on the as-of date.", "The settled amount.", BANDS.en],
      fr: ["Mouvement encaissé sans facture, rattaché à une facture annulée, ou à une facture pas encore émise à la date de référence.", "Le montant encaissé.", BANDS.fr] },
    R8_DUPLICATE_INVOICE: { owner: "Billing Lead", exposures: ["duplicate_billing"], thresholds: [],
      en: ["Another non-void invoice exists with the same deal, billing period start and billed amount; every copy after the first issued is flagged.", "Total including tax of the copy.", BANDS.en],
      fr: ["Une autre facture non annulée existe avec le même deal, le même début de période et le même montant ; chaque copie après la première émise est signalée.", "Total TTC de la copie.", BANDS.fr] },
    R9_BILLING_GAP: { owner: "Billing Lead", exposures: ["revenue_leakage"], thresholds: ["max_days_close_to_invoice"],
      en: ["Won deal with at least one non-void invoice, and at least one due period that is not billed.", "Unbilled due periods × expected amount.", "High."],
      fr: ["Deal gagné avec au moins une facture non annulée, et au moins une période échue non facturée.", "Périodes échues non facturées × montant attendu.", "Élevée."] },
  };
  const EXPOSURE_MEANING = {
    en: { revenue_leakage: "Money the company should have billed or collected and has not.",
      customer_liability: "Money the company may owe back: billed too much, received too much, or received without an obligation.",
      to_verify: "A reconciliation is incomplete, but its direction is not known yet.", collections: "Billed, due and not paid.",
      unapplied_cash: "Cash received that is not applied to a valid invoice.", duplicate_billing: "The same period billed twice." },
    fr: { revenue_leakage: "Ce que l'entreprise aurait dû facturer ou encaisser et ne l'a pas fait.",
      customer_liability: "Ce que l'entreprise doit peut-être rendre : trop facturé, trop reçu, ou reçu sans obligation.",
      to_verify: "Un rapprochement est incomplet, mais son sens n'est pas encore connu.", collections: "Facturé, échu et non payé.",
      unapplied_cash: "Cash reçu non affecté à une facture valide.", duplicate_billing: "La même période facturée deux fois." },
  };

  const state = { arrival: "first", q: "", sel: null, showFilters: false, lang: "en", view: "overview", run: null, source: null, benchmarks: null,
    filters: { severity: "", rule: "", currency: "", owner: "", exposure: "" }, demoError: null, fileError: null,
    detail: "", from: "", dataFile: "", proof: null,
    events: [], qSeg: "", qq: "", evq: "", loading: false, srcLine: "", srcKey: "", srcFile: null };
  // The session log (Audit): what the viewer did since the page opened, kept in memory only and capped.
  function logEvent(kind, detail) {
    state.events.unshift({ kind, detail: detail || "", at: new Date() });
    state.events.length = Math.min(state.events.length, 200);
  }
  const logged = (kind, detail) => { logEvent(kind, detail); if (state.view === "audit") render(); };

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
  // A summary aggregate as shown: the engine's legacy "0" (or an absent key), accepted only for an empty
  // category (docs/viewer-acceptance.md §5), is displayed as 0.00. The report itself is not changed.
  const aggregateText = (v) => (v === undefined || v === "0" ? "0.00" : v);
  // ISO date as the reader writes it: 30/11/2026 in French, 2026-11-30 (unambiguous) in English.
  const date = (iso) => (state.lang === "fr" && /^\d{4}-\d{2}-\d{2}$/.test(iso || "") ? iso.split("-").reverse().join("/") : iso);
  // The engine's closing rate for a currency (units for 1 EUR on fx_closing_date), as the report writes it.
  // Shown only when it is well formed and dated at the as-of date the findings were converted at; never derived here.
  function closingRate(run, ccy) {
    const k = run.kpis || {}, r = (k.fx_closing_rates || {})[ccy];
    return typeof r === "string" && /^\d+(\.\d+)?$/.test(r) && k.fx_closing_date === run.as_of_date ? r : null;
  }
  const rateText = (r) => (state.lang === "fr" ? r.replace(".", ",") : r);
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
  const table = (...parts) => el("div", { class: "wrap" }, el("table", { class: "tbl" }, ...parts));
  // Money as exact integer cents. Throws on anything that is not "123.45" (or "-123.45" when signed):
  // a malformed value is refused, never read as zero (docs/viewer-acceptance.md §5).
  function cents(v, signed) {
    const m = (signed ? /^(-?)(\d+)\.(\d{2})$/ : /^()(\d+)\.(\d{2})$/).exec(typeof v === "string" ? v : "");
    if (!m) throw new Error(`not a money value: ${clip(v)}`);
    const c = BigInt(m[2]) * 100n + BigInt(m[3]);
    return m[1] ? -c : c;
  }
  // An imported value quoted in a message: at most 40 characters, control characters removed.
  function clip(v) {
    let text;
    try { text = typeof v === "string" ? JSON.stringify(v) : String(JSON.stringify(v)); } catch (e) { text = typeof v; }
    return bounded(text);
  }
  // Any text put in a refusal, imported or computed from imported amounts: at most 40 characters.
  function bounded(text) {
    text = String(text).replace(/[\u0000-\u001f\u007f-\u009f\u2028\u2029]/g, "");
    return text.length > 40 ? text.slice(0, 39) + "…" : text;
  }
  const centsText = (c) => { const neg = c < 0n, a = neg ? -c : c; return `${neg ? "-" : ""}${a / 100n}.${String(a % 100n).padStart(2, "0")}`; };
  // Share of a whole in percent, one decimal, half up, from exact integers (cents or counts).
  function shareOf(part, whole) {
    const a = typeof part === "bigint" ? part : cents(part), b = typeof whole === "bigint" ? whole : cents(whole);
    if (b <= 0n) return "0.0";
    const tenths = (a * 2000n + b) / (2n * b);
    return `${tenths / 10n}.${tenths % 10n}`;
  }
  const ruleLabel = (r) => [el("span", { class: "mono" }, ruleCode(r)), " ", ruleName(r)];
  const sevTag = (s0) => el("span", { class: "tag fill " + ({ High: "crit", Medium: "warn", Low: "" }[s0] || "") }, sevLabel(s0));
  const exposureName = (e) => KPI_NAMES[state.lang][(EXPOSURES.find(([x]) => x === e) || [e, e])[1]] || e;
  const ico = (d) => { const s0 = svg("svg", { class: "ico", viewBox: "0 0 16 16", "aria-hidden": "true" }); s0.append(svg("path", { d })); return s0; };

  // ------------------------------------------------------------------ loading (docs/viewer-acceptance.md)
  const SUPPORTED_SCHEMAS = ["2.0"];
  // Counts read as figures: grouped by thousands in the reader's language (3 500, 3,500). Never used for money.
  function nf(n) { return new Intl.NumberFormat(state.lang === "fr" ? "fr-FR" : "en-GB").format(n); }
  // Long lists are drawn a page at a time: the whole list stays filtered, counted and reachable by keyboard,
  // only the drawing is cut. A page grows on request and never hides the selected item.
  const PAGE = { register: 100, queue: 36 };
  function pageFor(kind, key, need) {
    const k = kind + "Key", n = kind + "Shown";
    if (state[k] !== key) { state[k] = key; state[n] = PAGE[kind]; }
    if (need > state[n]) state[n] = Math.ceil(need / PAGE[kind]) * PAGE[kind];
    return state[n];
  }
  function moreRow(kind, shown, total) {
    if (shown >= total) return null;
    return el("div", { class: "more" }, el("span", null, t().pageShown(shown, total)),
      button(t().pageMore(Math.min(PAGE[kind], total - shown)), "sm", () => { state[kind + "Shown"] = shown + PAGE[kind]; render(); }));
  }
  // Technical detail (fingerprints, file and contract names, specification references) stays one click away
  // for administrators, folded by default so the screens read plainly.
  function tech(...children) {
    return el("details", { class: "tech" }, el("summary", null, t().techT), el("div", { class: "tech-b" }, ...children));
  }
  // The report's disclaimer, as written; only its field name is said in words.
  function disclaimerText(run) {
    const text = run.disclaimer?.[state.lang] ?? "";
    return text.replace(/^amount_at_risk\b/, t().amountTerm);
  }
  // Policy keys named in the rule texts, said in words; the key itself stays in the technical details.
  const POLICY_WORDS = {
    en: { max_discount_pct_without_approval: "the discount cap without approval", max_days_close_to_invoice: "the invoicing delay allowed",
      dunning_critical_attempts: "the critical number of payment attempts", dunning_critical_days_past_due: "the critical number of days past due",
      amount_tolerance: "the amount tolerance", fx_tolerance_pct: "the exchange-rate tolerance" },
    fr: { max_discount_pct_without_approval: "le plafond de remise sans approbation", max_days_close_to_invoice: "le délai de facturation autorisé",
      dunning_critical_attempts: "le nombre critique de tentatives de paiement", dunning_critical_days_past_due: "le nombre critique de jours de retard",
      amount_tolerance: "la tolérance de montant", fx_tolerance_pct: "la tolérance de change" },
  };
  function words(text) {
    return String(text).replace(/\b(max_discount_pct_without_approval|max_days_close_to_invoice|dunning_critical_attempts|dunning_critical_days_past_due|amount_tolerance|fx_tolerance_pct)\b/g,
      (k) => POLICY_WORDS[state.lang][k]);
  }
  const LIMITS = { bytes: 16 * 1024 * 1024, findings: 10000, anomalies: 10000, sources: 100 };
  const EXPOSURE_KEYS = ["revenue_leakage", "customer_liability", "to_verify", "collections", "unapplied_cash", "duplicate_billing"];
  const KPI_FIELDS = ["contracted_arr", "billed_arr", "arr_gap", "collected_cash", "billed_due_to_date", "collected_on_due_to_date",
    "collection_gap_to_date", "revenue_leakage_at_risk", "customer_liability_at_risk", "to_verify_amount", "collections_at_risk",
    "unapplied_cash_amount", "billing_integrity_at_risk"];
  const isObj = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
  const isText = (v) => typeof v === "string" && v.length > 0;
  const isTextOrNull = (v) => v === null || typeof v === "string";
  const isCount = (v) => Number.isInteger(v) && v >= 0;
  // Refusals name their category (docs/viewer-acceptance.md §2): the report's structure, or its financial
  // consistency. Neither kind of acceptance says anything about where the data came from (§8).
  class Refusal extends Error { constructor(kind, msg) { super(msg); this.kind = kind; } }
  function check(ok, msg) { if (!ok) throw new Refusal("structure", msg); }
  function agree(ok, msg) { if (!ok) throw new Refusal("consistency", msg); }
  const SOURCE_FILES = ["crm_deals.csv", "billing_invoices.csv", "bank_settlements.csv", "fx_rates.csv"];
  // A summary aggregate: canonical "123.45", or the engine's historical "0" for an empty population (§5).
  function aggregate(v, empty, where) {
    if (v === "0") { agree(empty, `${where} is "0" but findings exist`); return 0n; }
    try { return cents(v); } catch (e) { throw new Refusal("structure", `${where}: ${e.message}`); }
  }

  // Throws with the first reason a candidate cannot become the active report; returns nothing if it can.
  function validateRun(doc) {
    check(isObj(doc), "not a JSON object");
    check(SUPPORTED_SCHEMAS.includes(doc.schema_version), `unsupported schema_version ${clip(doc.schema_version)}`);
    check(doc.status === "ok" || doc.status === "blocked", "status must be ok or blocked");
    check(typeof doc.as_of_date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(doc.as_of_date), "as_of_date must be YYYY-MM-DD");
    check(doc.disclaimer === undefined || (isObj(doc.disclaimer) && Object.values(doc.disclaimer).every((v) => typeof v === "string")), "disclaimer");
    const dc = doc.data_checks;
    check(isObj(dc) && isCount(dc.files_checked) && isCount(dc.files_passed) && dc.files_passed <= dc.files_checked, "data_checks counts");
    check(Array.isArray(dc.anomalies) && dc.anomalies.length <= LIMITS.anomalies, `data_checks.anomalies (at most ${LIMITS.anomalies})`);
    for (const an of dc.anomalies) check(isObj(an) && isText(an.file) && typeof an.expected === "string", "data_checks.anomalies entry");
    check(dc.point_in_time === undefined || (isObj(dc.point_in_time) && Object.values(dc.point_in_time).every(isCount)), "data_checks.point_in_time");
    // The engine's rule: a dataset with no anomaly runs (ok); any anomaly blocks it; a file passes when it has none.
    const failedFiles = new Set(dc.anomalies.map((an) => an.file)).size;
    check(dc.files_passed === dc.files_checked - failedFiles, "data_checks.files_passed contradicts the anomalies");
    check(doc.status === "ok" ? dc.anomalies.length === 0 : dc.anomalies.length > 0, `status ${doc.status} contradicts the data checks`);
    check(Array.isArray(doc.findings), "findings must be a list");
    check(doc.findings.length <= LIMITS.findings, `more than ${LIMITS.findings} findings`);
    if (doc.status === "blocked") { check(doc.findings.length === 0, "a blocked report has no findings"); return; }

    const byExp = Object.fromEntries(EXPOSURE_KEYS.map((e) => [e, 0n]));
    const byRule = {}, rulesN = {}, sevN = {};
    doc.findings.forEach((f, i) => {
      const at = `findings[${i}]`;
      check(isObj(f), `${at} is not an object`);
      check(RULES.includes(f.rule_id), `${at}.rule_id`);
      check(SEVERITIES.includes(f.severity), `${at}.severity`);
      check(EXPOSURE_KEYS.includes(f.exposure), `${at}.exposure`);
      check(CURRENCIES.includes(f.currency), `${at}.currency`);
      check(isText(f.entity_id) && isText(f.owner) && typeof f.recommended_action === "string", `${at} identifiers`);
      check(isTextOrNull(f.deal_id ?? null) && isTextOrNull(f.account_name ?? null) && isTextOrNull(f.account_executive ?? null), `${at} names`);
      let eur;
      try { cents(f.amount_at_risk); eur = cents(f.amount_at_risk_reporting_eur); } catch (e) { throw new Refusal("structure", `${at}: ${e.message}`); }
      const ev = f.evidence;
      check(isObj(ev) && Array.isArray(ev.sources) && ev.sources.length <= LIMITS.sources && isObj(ev.compared), `${at}.evidence`);
      check(ev.sources.length >= 1 && Object.keys(ev.compared).length >= 1, `${at}.evidence: no source row or no compared value`);
      for (const src of ev.sources) check(isObj(src) && SOURCE_FILES.includes(src.file) && isText(src.key) && Number.isInteger(src.line) && src.line >= 1, `${at}.evidence.sources`);
      byExp[f.exposure] += eur;
      byRule[f.rule_id] = (byRule[f.rule_id] || 0n) + eur;
      rulesN[f.rule_id] = (rulesN[f.rule_id] || 0) + 1;
      sevN[f.severity] = (sevN[f.severity] || 0) + 1;
    });

    const s = doc.summary;
    check(isObj(s) && isCount(s.findings), "summary");
    agree(s.findings === doc.findings.length, "summary.findings does not match the findings");
    for (const [name, counts, keys] of [["by_rule", rulesN, RULES], ["by_severity", sevN, SEVERITIES]]) {
      check(isObj(s[name]) && Object.keys(s[name]).every((k) => keys.includes(k)) && Object.values(s[name]).every(isCount), `summary.${name}`);
      for (const k of keys) agree((s[name][k] ?? 0) === (counts[k] || 0), `summary.${name}.${k} does not match the findings`);
    }
    const money = (v, where, signed) => { try { return cents(v, signed); } catch (e) { throw new Refusal("structure", `${where}: ${e.message}`); } };
    check(isObj(s.at_risk_eur_by_exposure) && Object.keys(s.at_risk_eur_by_exposure).every((k) => EXPOSURE_KEYS.includes(k)), "summary.at_risk_eur_by_exposure");
    for (const e of EXPOSURE_KEYS) {
      const v = s.at_risk_eur_by_exposure[e];
      const empty = !doc.findings.some((f) => f.exposure === e);
      agree(v !== undefined || empty, `summary.at_risk_eur_by_exposure.${e} is missing but findings exist`);
      const got = v === undefined ? 0n : aggregate(v, empty, `summary.at_risk_eur_by_exposure.${e}`);
      agree(got === byExp[e], `summary.at_risk_eur_by_exposure.${e} is ${clip(v)}, the findings add up to ${bounded(centsText(byExp[e]))}`);
    }
    check(isObj(s.at_risk_eur_by_rule) && Object.keys(s.at_risk_eur_by_rule).every((k) => RULES.includes(k)), "summary.at_risk_eur_by_rule");
    for (const r of RULES) {
      const v = s.at_risk_eur_by_rule[r];
      agree(v !== undefined || !rulesN[r], `summary.at_risk_eur_by_rule.${r} is missing but findings exist`);
      const got = v === undefined ? 0n : aggregate(v, !rulesN[r], `summary.at_risk_eur_by_rule.${r}`);
      agree(got === (byRule[r] || 0n), `summary.at_risk_eur_by_rule.${r} is ${clip(v)}, the findings add up to ${bounded(centsText(byRule[r] || 0n))}`);
    }

    const k = doc.kpis;
    check(isObj(k) && isObj(k.consolidated_eur) && isObj(k.by_currency), "kpis");
    for (const [where, block] of [["consolidated_eur", k.consolidated_eur], ...CURRENCIES.map((c) => [`by_currency.${c}`, k.by_currency[c]])]) {
      check(isObj(block), `kpis.${where}`);
      for (const field of KPI_FIELDS) money(block[field], `kpis.${where}.${field}`, true);
      const rate = block.net_collection_rate_pct;
      check(rate === null || (typeof rate === "string" && /^-?\d+\.\d{2}$/.test(rate)), `kpis.${where}.net_collection_rate_pct`);
    }
    for (const [e, kpi] of EXPOSURES) {
      agree(money(k.consolidated_eur[kpi], `kpis.consolidated_eur.${kpi}`, true) === byExp[e], `kpis.consolidated_eur.${kpi} does not match the ${e} findings`);
    }
    check(doc.known_limits === undefined || (Array.isArray(doc.known_limits) && doc.known_limits.every((l) => isObj(l) && typeof l.id === "string")), "known_limits");
    check(doc.policy === undefined || isObj(doc.policy), "policy");
  }
  function validateBenchmark(b) {
    check(isObj(b) && (b.status !== "ok" || (isObj(b.recall) && isObj(b.precision) && isObj(b.per_rule))), "benchmark");
  }

  // Every intent (demo, import, clear) takes a new number; a result for an older number is discarded.
  let intent = 0, reader = null;
  const newIntent = () => { intent += 1; if (reader) { reader.onload = null; reader.onerror = null; try { reader.abort(); } catch (e) { /* already done */ } reader = null; } return intent; };
  const reason = (e) => {
    const kind = e instanceof Refusal ? e.kind : "structure";
    return `${t().kind[kind]}${t().colon}${e && e.message ? e.message : clip(e)}`;
  };
  // The candidate becomes the active report only after it validated and drew; otherwise the last valid state stays.
  function commit(patch) {
    if ("run" in patch) Object.assign(patch, { loading: false, srcFile: null, registerKey: null, queueKey: null });
    const keys = Object.keys(patch);
    const before = Object.fromEntries(keys.map((k) => [k, state[k]]));
    Object.assign(state, patch);
    try { render(); }
    catch (e) { Object.assign(state, before, { fileError: t().badFile + t().renderFail, arrival: null, loading: false }); render(); }
  }
  function refuse(message) {
    logEvent("refused", message);
    Object.assign(state, { fileError: message, arrival: null, loading: false });
    render();
  }
  async function getBytes(path) {
    const res = await fetch(path, { credentials: "omit", cache: "no-store" });
    if (!res.ok) throw new Error(String(res.status));
    return res.arrayBuffer();
  }
  const getJSON = async (path) => JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(await getBytes(path)));
  // SHA-256 as lowercase hex, or null where the browser offers no Web Crypto (an insecure page).
  async function sha256(bytes) {
    if (!(window.crypto && window.crypto.subtle)) return null;
    const d = new Uint8Array(await window.crypto.subtle.digest("SHA-256", bytes));
    return Array.from(d, (b) => b.toString(16).padStart(2, "0")).join("");
  }
  // The fingerprints of a candidate (UI-31): the file as read, and the body seal recomputed the way engine/audit.py
  // writes it (json.dumps indent 2, ensure_ascii False, plus a final newline, with report_body_sha256 empty).
  async function fingerprints(bytes, doc) {
    const body = JSON.parse(JSON.stringify(doc));
    let bodySha = null;
    if (isObj(body.audit_trail) && typeof body.audit_trail.report_body_sha256 === "string") {
      body.audit_trail.report_body_sha256 = "";
      bodySha = await sha256(new TextEncoder().encode(JSON.stringify(body, null, 2) + "\n"));
    }
    return { file: await sha256(bytes), body: bodySha, sealed: (doc.audit_trail || {}).report_body_sha256 || null, published: null, sidecar: null };
  }
  const HEX64 = /^([0-9a-f]{64})(?:[ \t]+\*?\S.*)?\s*$/i;
  // ETAT-02: the loading state is announced; the report on screen stays until the candidate validated (commit).
  // It is its own live region outside #main, so announcing it never redraws (or risks) the report on screen.
  function showLoading() {
    const n = document.getElementById("loading");
    if (!n) return;
    n.hidden = !state.loading;
    n.textContent = state.loading ? (state.run ? t().loading : t().loadingFirst) : "";
  }
  function startLoading() { state.loading = true; showLoading(); }
  async function openDemo() {
    const mine = newIntent();
    startLoading();
    let run, blind, sample, proof;
    try {
      const bytes = await getBytes("sample_run.json");
      run = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
      [blind, sample] = await Promise.all([getJSON("benchmark_blind.json"), getJSON("benchmark_sample.json")]);
      validateRun(run); validateBenchmark(blind); validateBenchmark(sample);
      proof = await fingerprints(bytes, run);
      try {
        const m = HEX64.exec(new TextDecoder().decode(await getBytes("sample_run.json.sha256")));
        proof.published = m ? m[1].toLowerCase() : null;
      } catch (e) { proof.published = null; /* the sidecar is optional: the check then says it is not available */ }
    } catch (e) {
      if (mine !== intent) return;
      if (state.run) refuse(t().badFile + t().fetchFail); else commit({ demoError: t().fetchFail, loading: false });
      return;
    }
    if (mine !== intent) return;
    commit({ run, source: "demo", benchmarks: { blind, sample }, demoError: null, fileError: null, arrival: "first", sel: null, q: "", proof,
      filters: { severity: "", rule: "", currency: "", owner: "", exposure: "" }, ...routeFromHash() });
    if (state.run === run) logged("demo", `run.json · ${run.as_of_date}`);
  }
  function loadFile(file) {
    if (!file) return; // the picker was closed without a file: not an intent
    const mine = newIntent();
    if (file.size > LIMITS.bytes) { refuse(t().badFile + t().tooLarge(LIMITS.bytes / 1024 / 1024)); return; }
    const r = new FileReader();
    reader = r;
    startLoading();
    r.onerror = () => { if (mine === intent) { reader = null; refuse(t().badFile + `${t().kind.read}${t().colon}the file could not be read`); } };
    r.onload = async () => {
      if (mine !== intent) return;
      reader = null;
      const bytes = r.result;
      let doc, text;
      try { text = new TextDecoder("utf-8", { fatal: true }).decode(bytes); } catch (e) { refuse(t().badFile + `${t().kind.read}${t().colon}not UTF-8 text`); return; }
      try { doc = JSON.parse(text); } catch (e) { refuse(t().badFile + `${t().kind.read}${t().colon}invalid JSON`); return; }
      try { validateRun(doc); } catch (e) { refuse(t().badFile + reason(e)); return; }
      const proof = await fingerprints(bytes, doc);
      if (mine !== intent) return; // a newer intent arrived while the fingerprints were computed
      commit({ run: doc, source: "local", benchmarks: null, fileError: null, demoError: null, arrival: "first", sel: null, q: "", proof,
        filters: { severity: "", rule: "", currency: "", owner: "", exposure: "" } });
      if (state.run === doc) logged("local", `${clip(file.name)} · ${doc.as_of_date}`);
    };
    r.readAsArrayBuffer(file);
  }
  // A run.json.sha256 the reader supplies to compare with the loaded report (UI-31). It never changes the report.
  function loadSidecar(file) {
    if (!file || !state.proof) return;
    const proof = state.proof, pending = { reading: true };
    proof.sidecar = pending;
    render();
    const finish = (result) => {
      if (state.proof !== proof || proof.sidecar !== pending) return;
      proof.sidecar = result;
      render();
    };
    const r = new FileReader();
    r.onerror = () => finish({ error: "evidenceReadError" });
    r.onload = () => {
      const m = HEX64.exec(typeof r.result === "string" && r.result.length <= 4096 ? r.result.split(/\r?\n/)[0] : "");
      finish(m ? { expected: m[1].toLowerCase() } : { error: "intBadSidecar" });
    };
    r.readAsText(file.size > 4096 ? file.slice(0, 4096) : file);
  }
  function purge() {
    newIntent();
    logEvent("purge");
    Object.assign(state, { run: null, source: null, benchmarks: null, demoError: null, fileError: null, proof: null, loading: false, srcFile: null,
      filters: { severity: "", rule: "", currency: "", owner: "", exposure: "" } });
    document.getElementById("file-input").value = "";
    state.sel = null; state.q = "";
    render();
  }

  // ------------------------------------------------------------------ chrome
  const VIEW_ORDER = ["overview", "exposure", "exceptions", "queue", "controls", "data", "integrity", "report", "audit", "benchmark"];
  // Largest first, compared as exact cents (validated at load), never as binary floats.
  const byEur = (a, b) => { const x = cents(a.amount_at_risk_reporting_eur), y = cents(b.amount_at_risk_reporting_eur); return x === y ? 0 : x > y ? -1 : 1; };
  function renderChrome() {
    showLoading();
    document.documentElement.lang = state.lang;
    document.getElementById("subtitle").textContent = t().subtitle;
    const run = state.run;
    const card = document.getElementById("run-card");
    card.hidden = !run;
    if (run) {
      document.getElementById("run-title").textContent = t().runTitle(date(run.as_of_date));
      const badge = document.getElementById("source-badge");
      badge.textContent = state.source === "demo" ? t().demo : t().local;
      badge.className = "run-s" + (state.source === "local" ? " local" : "");
    }
    document.getElementById("nav-monitor").textContent = t().navMonitor;
    document.getElementById("nav-proof").textContent = t().navProof;
    document.getElementById("nav-controls").textContent = t().navControls;
    document.getElementById("load-label").textContent = t().load;
    document.getElementById("demo-btn").textContent = t().openDemo;
    document.getElementById("purge-btn").textContent = t().purge;
    // Identification comes from the loading path held in state.source ("demo" or "local"), set only by
    // openDemo() and loadFile(); no field of the report, its own banner included, can change it
    // (docs/viewer-acceptance.md §8).
    const identity = run && (state.source === "demo" || state.source === "local") ? t().identity[state.source] : null;
    document.getElementById("banner").textContent = identity ? `${identity} · ${t().banner}` : t().banner;
    const attn = document.getElementById("attn");
    attn.hidden = !(run && run.status === "ok" && run.findings.length);
    document.getElementById("attn-label").textContent = t().attn;
    for (const b of document.querySelectorAll("[data-lang]")) b.setAttribute("aria-pressed", String(b.dataset.lang === state.lang));
    for (const b of document.querySelectorAll("[data-view]")) {
      b.replaceChildren(t().views[b.dataset.view]);
      if (b.dataset.view === "exceptions" && run) b.append(el("span", { class: "count" }, nf(run.findings.length)));
      if (b.dataset.view === state.view) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
    }
    const crumbs = [el("span", { class: "crumb-group" }, t()[GROUP[state.view]]), el("span", { class: "crumb-group", "aria-hidden": "true" }, "/")];
    const sub = run && state.view === "controls" && RULES.includes(state.detail) ? `${ruleCode(state.detail)} · ${ruleName(state.detail)}`
      : run && state.view === "exposure" && EXPOSURE_KEYS.includes(state.detail) ? exposureName(state.detail) : "";
    if (sub) crumbs.push(el("button", { type: "button", class: "crumb", on: { click: () => setView(state.view, { detail: "" }) } }, t().views[state.view]),
      el("span", { "aria-hidden": "true" }, "/"), el("b", null, sub));
    else crumbs.push(el("b", null, t().views[state.view]));
    document.getElementById("crumbs").replaceChildren(...crumbs);
  }

  // The stable key of the focused control (data-fk), so a redraw can give focus back (G-07).
  const focusKey = () => (document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.fk || null : null);
  function restoreFocus(key) {
    if (!key) return;
    const target = [...document.querySelectorAll("[data-fk]")].find((n) => n.dataset.fk === key);
    if (target && document.activeElement !== target) target.focus({ preventScroll: true });
  }
  function render() {
    const fk = focusKey();
    renderChrome();
    const main = document.getElementById("main");
    const page = el("div", { class: "page" });
    if (!state.run) page.append(emptyState());
    else {
      page.append(...[].concat(VIEWS[state.view]()).filter((n) => n !== null && n !== undefined));
      syncHash(false);
    }
    main.replaceChildren(page);
    hideTip();
    arrive(page);
    restoreFocus(fk);
    markScrollRegions();
  }
  // A table wrapper that scrolls sideways at the current width becomes a named keyboard region; one that
  // does not scroll has no tab stop (G-11, axe scrollable-region-focusable). Re-checked on resize.
  function markScrollRegions() {
    for (const w of document.querySelectorAll("#main .wrap")) {
      if (w.scrollWidth > w.clientWidth) {
        const title = w.closest(".card") && w.closest(".card").querySelector(".card-t");
        w.setAttribute("role", "region"); w.setAttribute("tabindex", "0");
        w.setAttribute("aria-label", (title && title.textContent) || t().views[state.view]);
      } else for (const a of ["role", "tabindex", "aria-label"]) w.removeAttribute(a);
    }
  }
  // One sequence on arrival; a page change slides the way the menu is laid out; a refresh moves nothing.
  function arrive(page) {
    const kind = state.arrival;
    state.arrival = null;
    if (!kind || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    if (kind === "first") {
      page.classList.add("first");
      page.querySelectorAll(".rv").forEach((n, i) => n.style.setProperty("--rv", `${i * 80}ms`));
      page.querySelectorAll(".ticks").forEach((tk) => tk.querySelectorAll("i.on").forEach((n, i) => n.style.setProperty("--tk", `${350 + i * 22}ms`)));
    } else page.classList.add("enter", ...(kind === "up" ? ["up"] : []));
  }

  function emptyState() {
    const box = el("section", { class: "empty" }, el("h2", null, t().emptyTitle), el("p", null, t().emptyBody));
    for (const msg of [state.demoError, state.fileError]) if (msg) box.append(el("p", { class: "alert", role: "alert" }, msg));
    return box;
  }

  function head(title, lead, ...actions) {
    const run = state.run;
    const checks = run.data_checks || {};
    return [
      el("div", { class: "meta" },
        el("span", { class: "tag fill " + (state.source === "demo" ? "warn" : "info") }, state.source === "demo" ? t().demo : t().local),
        `${t().asOf} ${date(run.as_of_date)}`,
        el("span", { class: "tag " + (checks.files_passed === checks.files_checked ? "ok" : "crit") }, t().checks(checks.files_passed, checks.files_checked))),
      el("div", { class: "head" }, el("div", null, el("h2", null, title), el("p", { class: "lead" }, lead)),
        actions.length ? el("div", { class: "head-a" }, ...actions) : null),
      run.status !== "ok" ? el("p", { class: "alert", role: "alert" }, t().blocked) : null,
      state.fileError ? el("p", { class: "alert", role: "alert" }, state.fileError) : null,
    ];
  }
  // A row that opens something is operated through a real button in its first cell (Enter and Space, one
  // tab stop); its click bubbles to the row's own handler, so the whole row stays clickable (G-10).
  const rowButton = (content) => el("button", { type: "button", class: "row-btn" }, content);
  const button = (label, cls, fn) => el("button", { type: "button", class: "btn " + cls, on: { click: fn } }, label);
  function openFinding(f) {
    state.sel = f ? f.id || f.entity_id + f.rule_id : null;
    state.q = "";
    state.filters = { severity: "", rule: "", currency: "", owner: "", exposure: "" };
    setView("exceptions", { from: "" });
  }
  const fid = (f) => f.id || f.entity_id + f.rule_id;

  // ------------------------------------------------------------------ overview
  function decidePanel(run) {
    const leak = aggregateText((run.summary.at_risk_eur_by_exposure || {}).revenue_leakage);
    const high = run.findings.filter((f) => f.severity === "High").length;
    const top = [...run.findings].sort(byEur).slice(0, 4);
    if (!top.length) return el("section", { class: "decide clear rv" },
      el("div", null, el("p", { class: "lbl" }, t().statExposure), el("h3", null, `${money(leak)} EUR`)),
      el("p", null, t().noFindings));
    return el("section", { class: "decide rv" },
      el("div", null, el("p", { class: "lbl" }, el("span", { class: "sig" }), t().attn),
        el("h3", null, t().decideHead(money(leak), run.findings.length, high))),
      el("div", null, el("p", { class: "when" }, `${t().largest} · ${t().asOf} ${date(run.as_of_date)}`),
        el("div", { class: "items" }, ...top.map((f) => el("button", { type: "button", class: "item", on: { click: () => openFinding(f) } },
          el("span", null, el("b", null, `${ruleName(f.rule_id)}${t().colon}${f.account_name || f.entity_id}`),
            el("small", null, `${ownerLabel(f.owner)} · ${money(f.amount_at_risk_reporting_eur, "EUR")}`)),
          el("span", { class: "go" }, t().openFinding))))));
  }
  function statsRow(run) {
    const k = run.kpis.consolidated_eur;
    const stat = (dot, label, value, todo, fn) => el("div", { class: "stat rv" },
      el("span", { class: "l" }, el("i", { class: "dot-" + dot }), label), value,
      todo ? el("span", { class: "x" }, el("b", null, t().todo), " · ", el("button", { type: "button", on: { click: fn } }, todo)) : null);
    const [i, d] = money(aggregateText((run.summary.at_risk_eur_by_exposure || {}).revenue_leakage)).split(state.lang === "fr" ? "," : ".");
    return el("div", { class: "stats" },
      stat("warn", t().statExposure, el("span", { class: "v" }, i, el("small", { class: "dec" }, `${state.lang === "fr" ? "," : "."}${d} EUR`)), run.findings.length ? t().todoLargest : null, () => openFinding([...run.findings].sort(byEur)[0])),
      stat("crit", t().statFindings, el("span", { class: "v" }, nf(run.findings.length)), t().todoRegister, () => openFinding(null)),
      stat("info", t().statRate, el("span", { class: "v" }, k.net_collection_rate_pct === null ? "—" : money(k.net_collection_rate_pct), el("small", null, "%")), t().todoQueue, () => setView("queue")));
  }
  function ticks(share) {
    const on = Math.round(num(share) / 5);
    const wrap = el("span", { class: "ticks", "aria-hidden": "true" });
    for (let i = 0; i < 20; i++) wrap.append(el("i", { class: i < on || (i === 0 && num(share) > 0) ? "on" : null }));
    return wrap;
  }
  function exposureCard(run) {
    const by = run.summary.at_risk_eur_by_exposure || {}, all = BigInt(run.findings.length);
    const tb = el("tbody");
    for (const [e] of EXPOSURES) {
      const v = aggregateText(by[e]), n = run.findings.filter((f) => f.exposure === e).length, share = shareOf(BigInt(n), all);
      const go = () => { state.filters = { severity: "", rule: "", currency: "", owner: "", exposure: e }; state.sel = null; setView("exceptions"); };
      const label = [el("span", { class: "t" }, exposureName(e)), el("span", { class: "sm" }, t().findingsN(n))];
      tb.append(el("tr", { class: n ? "go" : null, on: n ? { click: go } : null },
        el("td", null, n ? rowButton(label) : label),
        el("td", null, ticks(share)),
        el("td", { class: "num" }, `${money(share)} %`),
        el("td", { class: "num" }, amount(v, "EUR"))));
    }
    return el("section", { class: "card c-7 rv" },
      el("div", { class: "card-h" }, el("div", null, el("div", { class: "card-t" }, t().exposureT), el("div", { class: "card-s" }, t().exposureS)),
        button(t().viewAll, "sm light", () => setView("exposure", { detail: "" }))),
      table(el("thead", null, el("tr", null, el("th", null, t().exposure), el("th", { class: "num", colspan: "2" }, t().shareFindings), el("th", { class: "num" }, t().atRiskEur))), tb));
  }
  function stage(title, base, fromLabel, from, toLabel, to, gapLabel, gap) {
    const share = num(shareOf(to, from));
    const pass = el("span", { class: "pass" }); pass.style.width = `${share}%`;
    const stop = el("span", { class: "stop" }); stop.style.width = `${Math.max(0, 100 - share)}%`;
    return el("div", { class: "stage" }, el("p", { class: "stage-t" }, title), el("p", { class: "stage-s" }, base),
      el("div", { class: "flowbar", role: "img", "aria-label": `${toLabel} ${money(shareOf(to, from))} %` }, pass, stop),
      el("dl", { class: "legend" },
        el("dt", null, el("span", { class: "sw base" }), fromLabel), el("dd", null, amount(from, "EUR")),
        el("dt", null, el("span", { class: "sw" }), `${toLabel} · ${money(shareOf(to, from))} %`), el("dd", null, amount(to, "EUR")),
        el("dt", null, el("span", { class: "sw stop" }), gapLabel), el("dd", null, amount(gap, "EUR"))));
  }
  function flowCard(k) {
    const body = el("div", { class: "card-b" },
      stage(t().stageSigned, t().stageSignedBase, t().contracted, k.contracted_arr, t().billed, k.billed_arr, t().notBilled, k.arr_gap));
    body.append(k.net_collection_rate_pct === null ? el("div", { class: "stage" }, el("p", { class: "stage-t" }, t().stageBilled), el("p", { class: "stage-s" }, t().nothingDue))
      : stage(t().stageBilled, t().stageBilledBase, t().billedDue, k.billed_due_to_date, t().collected, k.collected_on_due_to_date, t().notCollected, k.collection_gap_to_date));
    return el("section", { class: "card c-5 rv" },
      el("div", { class: "card-h" }, el("div", null, el("div", { class: "card-t" }, t().flowTitle), el("div", { class: "card-s" }, t().flowSub))), body);
  }
  function reviewCard(run) {
    const tb = el("tbody");
    for (const f of [...run.findings].sort(byEur).slice(0, 8)) {
      const go = () => openFinding(f);
      tb.append(el("tr", { class: "go", on: { click: go } },
        el("td", null, rowButton([el("span", { class: "t" }, `${ruleName(f.rule_id)}${t().colon}${f.account_name || f.entity_id}`), el("span", { class: "cat" }, `${f.entity_id} · ${exposureName(f.exposure)}`)])),
        el("td", null, ownerLabel(f.owner)),
        el("td", null, sevTag(f.severity)),
        el("td", { class: "num" }, amount(f.amount_at_risk_reporting_eur, "EUR"))));
    }
    return el("section", { class: "card c-12 rv" },
      el("div", { class: "card-h" }, el("div", null, el("div", { class: "card-t" }, t().toReview), el("div", { class: "card-s" }, t().toReviewS)),
        button(t().viewAll, "sm light", () => openFinding(null))),
      table(el("thead", null, el("tr", null, el("th", null, t().rule), el("th", null, t().owner), el("th", null, t().severity), el("th", { class: "num" }, t().atRiskEur))), tb));
  }
  function closers(run) {
    const d = run.data_checks || {}, pit = d.point_in_time || {};
    const list = el("ul");
    const li = (a, b) => list.append(el("li", null, el("span", null, a), el("span", { class: "mono" }, b)));
    li(t().filesValid, `${d.files_passed} / ${d.files_checked}`);
    li(t().anomaliesN, String((d.anomalies || []).length));
    li(t().pitInvoices, String(pit.invoices_issued_after_as_of ?? 0));
    li(t().pitCash, String(pit.settlements_after_as_of ?? 0));
    li(t().pitWins, String(pit.deals_won_after_as_of ?? 0));
    const ok = d.files_passed === d.files_checked;
    const limits = el("details", { class: "closer" }, el("summary", null, el("span", { class: "k todo" }, `${t().todo} ·`), t().readLimits),
      el("ul", null, el("li", null, el("button", { type: "button", class: "btn sm", on: { click: () => setView("audit") } }, t().views.audit))));
    return el("div", { class: "closers" },
      el("details", { class: "closer" }, el("summary", null, el("span", { class: "k" + (ok ? "" : " todo") }, `${ok ? t().done : t().todo} ·`), t().checksPassed(d.files_passed, d.files_checked)), list),
      limits);
  }
  function viewOverview() {
    const run = state.run;
    const out = head(t().views.overview, t().overviewLead, button(t().todoQueue, "ghost", () => setView("queue")), button(t().openRegister, "primary", () => openFinding(null)));
    if (run.status !== "ok") return out.concat(anomalyTable(run.data_checks.anomalies));
    const k = run.kpis.consolidated_eur;
    out.push(decidePanel(run), statsRow(run), el("div", { class: "grid" }, exposureCard(run), flowCard(k), run.findings.length ? reviewCard(run) : null), closers(run));
    const tb = el("tbody");
    const defs = run.kpi_definitions || {};
    for (const key of KPI_ORDER) {
      const fmt = (block, ccy) => key === "net_collection_rate_pct" ? pct(block[key]) : amount(block[key], ccy);
      tb.append(el("tr", null,
        el("td", null, KPI_NAMES[state.lang][key], el("span", { class: "sm" }, state.lang === "fr" ? KPI_DEFS_FR[key] : (defs[key] || ""))),
        ...CURRENCIES.map((c) => el("td", { class: "num" }, fmt(run.kpis.by_currency[c], c))),
        el("td", { class: "num" }, fmt(k, "EUR"))));
    }
    out.push(el("details", { class: "card closer-card rv" }, el("summary", { class: "card-h" }, el("div", { class: "card-t" }, t().byCurrency)),
      table(el("thead", null, el("tr", null, el("th", null, t().kpi), ...CURRENCIES.map((c) => el("th", { class: "num" }, c)), el("th", { class: "num" }, t().consolidated))), tb)));
    out.push(el("p", { class: "note" }, disclaimerText(run)));
    return out;
  }
  function anomalyTable(list) {
    const tb = el("tbody");
    for (const a of list || []) tb.append(el("tr", null, el("td", null, a.file), el("td", { class: "num" }, a.row ?? "—"),
      el("td", null, a.column ?? "—"), el("td", null, a.value ?? "—"), el("td", null, a.expected)));
    return [el("section", { class: "card" }, el("div", { class: "card-h" }, el("div", { class: "card-t" }, t().anomalies)),
      table(el("thead", null, el("tr", null, ...[t().file, t().row, t().column, t().value, t().expected].map((h) => el("th", null, h)))), tb))];
  }

  // ------------------------------------------------------------------ register: list and detail (CIO's findings register)
  function visible(run) {
    const f = state.filters, q = state.q.trim().toLowerCase();
    return run.findings.filter((x) => (!f.severity || x.severity === f.severity) && (!f.rule || x.rule_id === f.rule)
      && (!f.currency || x.currency === f.currency) && (!f.owner || x.owner === f.owner) && (!f.exposure || x.exposure === f.exposure)
      && (!q || [x.entity_id, x.deal_id, x.account_name, ownerLabel(x.owner), ruleName(x.rule_id)].join(" ").toLowerCase().includes(q)));
  }
  function viewExceptions() {
    const run = state.run;
    const out = head(t().views.exceptions, `${t().exLead} ${t().keys}`, backFrom(), button(t().views.queue, "", () => setView("queue")), button(t().views.audit, "", () => setView("audit")));
    if (run.status !== "ok") return out;
    // A filter that came from an address is kept only if it names something this report can hold.
    const allowed = { severity: SEVERITIES, rule: RULES, currency: CURRENCIES, exposure: EXPOSURE_KEYS, owner: run.findings.map((x) => x.owner) };
    for (const [k, v] of Object.entries(state.filters)) if (v && !allowed[k].includes(v)) state.filters[k] = "";
    const rows = visible(run);
    if (!rows.some((x) => fid(x) === state.sel)) state.sel = rows.length ? fid(rows[0]) : null;
    const owners = [...new Set(run.findings.map((x) => x.owner))].sort();
    const select = (name, label, values, fmt) => {
      const sel = el("select", { "aria-label": label, "data-fk": `filter:${name}`, on: { change: (e) => { state.filters[name] = e.target.value; state.sel = null; render(); } } },
        el("option", { value: "" }, `${label} · ${t().all}`), ...values.map((v) => { const o = el("option", { value: v }, fmt(v)); if (state.filters[name] === v) o.selected = true; return o; }));
      return sel;
    };
    const input = el("input", { type: "search", placeholder: t().searchPh, "aria-label": t().searchPh, value: state.q, "data-fk": "search" });
    input.addEventListener("input", () => { state.q = input.value; state.sel = null; render(); const n = document.querySelector(".search input"); if (n) n.setSelectionRange(n.value.length, n.value.length); });
    const active = Object.values(state.filters).some(Boolean);
    // ↑ ↓ act on the list only while focus is in it; elsewhere they keep scrolling the page (G-08).
    const list = el("div", { class: "reg-list", role: "listbox", "aria-label": t().views.exceptions, on: { keydown: (e) => moveSel(e, rows) } });
    const shown = pageFor("register", JSON.stringify([state.filters, state.q]), rows.findIndex((r) => fid(r) === state.sel) + 1);
    for (const x of rows.slice(0, shown)) {
      const cur = fid(x) === state.sel;
      // ARIA listbox: one tab stop (the selected option), aria-selected on every option (G-09).
      list.append(el("button", { type: "button", class: "ri " + x.severity, role: "option", "aria-selected": String(cur), tabindex: cur ? 0 : -1,
        "data-fk": `opt:${fid(x)}`,
        on: { click: () => { state.sel = fid(x); render(); } } },
        el("span", { class: "ri-h" }, el("b", null, `${ruleName(x.rule_id)}${t().colon}${x.account_name || x.entity_id}`),
          el("span", { class: "amt" }, money(x.amount_at_risk_reporting_eur, "EUR"))),
        el("span", { class: "s" }, el("span", { class: "mono" }, x.entity_id), ` · ${ownerLabel(x.owner)}`),
        el("span", { class: "tags" }, sevTag(x.severity), el("span", { class: "tag" }, exposureName(x.exposure)))));
    }
    const left = el("section", { class: "card reg-l" },
      el("label", { class: "search" }, ico("M7 12.5a5.5 5.5 0 1 1 0-11 5.5 5.5 0 0 1 0 11Zm4-1.5 3.5 3.5"), input),
      el("div", { class: "filters" }, el("button", { type: "button", class: "btn sm" + (active ? " primary" : ""), "aria-expanded": String(state.showFilters || active), "data-fk": "filters",
        on: { click: () => { state.showFilters = !state.showFilters; render(); } } }, t().filter)),
      state.showFilters || active ? el("div", { class: "filters" },
        select("exposure", t().exposure, EXPOSURES.map(([e]) => e), exposureName), select("severity", t().severity, SEVERITIES, sevLabel),
        select("rule", t().rule, RULES, (r) => `${ruleCode(r)} · ${ruleName(r)}`), select("currency", t().currency, CURRENCIES, (c) => c),
        select("owner", t().owner, owners, ownerLabel)) : null,
      el("div", { class: "reg-c", "aria-live": "polite" }, el("span", null, t().nOfM(rows.length, run.findings.length))),
      rows.length ? list : el("p", { class: "note" }, run.findings.length ? t().noMatch : t().noFindings), moreRow("register", shown, rows.length));
    const x = rows.find((r) => fid(r) === state.sel);
    const at = x ? rows.indexOf(x) + 1 : 0;
    out.push(el("div", { class: "reg" }, left, el("section", { class: "card reg-d", "aria-label": x ? t().pos(at, rows.length) : null },
      ...(x ? detail(x, at, rows.length) : [el("div", { class: "det-h" }, el("p", null, t().selectOne))]))));
    return out;
  }
  // Selection follows focus: ↑ ↓ to the previous or next option, Home and End to the ends; never wraps.
  function moveSel(e, rows) {
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key) || !rows.length) return;
    e.preventDefault();
    const i = rows.findIndex((r) => fid(r) === state.sel);
    const to = e.key === "Home" ? 0 : e.key === "End" ? rows.length - 1 : Math.max(0, Math.min(rows.length - 1, i + (e.key === "ArrowDown" ? 1 : -1)));
    state.sel = fid(rows[to]); render();
    const cur = document.querySelector('.ri[aria-selected="true"]'); if (cur) cur.focus();
  }
  // A compared value is shown as the engine wrote it; only its notation follows the language (decimal comma, day first).
  function comparedText(v) {
    if (v === null || v === undefined) return "—";
    if (typeof v === "string" && /^-?\d+\.\d{2}$/.test(v)) return money(v);
    if (typeof v === "string" && /^\d{4}-\d{2}-\d{2}$/.test(v)) return date(v);
    return typeof v === "object" ? JSON.stringify(v) : String(v);
  }
  // How the EUR figure was obtained: the engine's closing rate, or a plain statement that the report gives none.
  // The viewer never converts, so the EUR figure stays the engine's own text.
  function fxNote(x) {
    if (x.currency === "EUR") return [el("p", { class: "x" }, t().sameCcy)];
    const r = closingRate(state.run, x.currency);
    return [el("p", { class: "x fx" }, r ? t().fxRate(x.currency, rateText(r), date(state.run.kpis.fx_closing_date)) : t().fxMissing(x.currency))];
  }
  // The rate's own line in the evidence chain: fx_rates.csv and its fingerprint, then the method's limit.
  function fxLink(x) {
    const run = state.run, r = x.currency === "EUR" ? null : closingRate(run, x.currency);
    if (!r) return [];
    const h = ((run.audit_trail || {}).inputs || {})["fx_rates.csv"];
    return [el("div", { class: "link" }, el("span", { class: "k" }, t().source.fx), el("b", null, `EUR/${x.currency} · ${date(run.kpis.fx_closing_date)}`),
      el("span", { class: "w" }, "fx_rates.csv"), h ? el("span", { class: "fp", title: h }, `${t().inputFp} ${h.slice(0, 12)}…`) : null),
      el("p", { class: "note" }, `${t().fxSource}. ${t().fxLimit}`)];
  }
  function detail(x, at, of) {
    const c = (x.evidence || {}).compared || {};
    const inputs = (state.run.audit_trail || {}).inputs || {};
    // Lineage: finding -> source row (file:line) -> the input file's fingerprint, the same one Audit lists.
    const sourceRows = el("div", { class: "chain" });
    for (const src of (x.evidence || {}).sources || []) {
      const kind = SOURCE_KIND[src.file] || "";
      const h = inputs[src.file];
      sourceRows.append(el("div", { class: "link" }, el("span", { class: "k" }, (t().source || {})[kind] || src.file), el("b", null, src.key),
        el("span", { class: "w" }, `${src.file}:${src.line}`),
        h ? el("span", { class: "fp", title: h }, `${t().inputFp} ${h.slice(0, 12)}…`) : null,
        button(t().openRecord, "sm ghost", () => openSource(src.file, src.line, src.key, "exceptions"))));
    }
    sourceRows.append(...fxLink(x));
    if (Object.keys(inputs).length) sourceRows.append(el("div", null, button(t().openAudit, "sm ghost", () => setView("audit"))));
    const cmp = el("dl", { class: "cmp" });
    for (const [k, v] of Object.entries(c)) cmp.append(el("dt", null, k), el("dd", null, comparedText(v)));
    return [
      el("div", { class: "det-h" },
        el("p", { class: "meta" }, el("span", { class: "pos", "aria-live": "polite" }, t().pos(at, of)), el("span", { "aria-hidden": "true" }, "·"),
          `${ruleCode(x.rule_id)} · ${exposureName(x.exposure)}`, el("span", { "aria-hidden": "true" }, "·"), `${t().owner} ${ownerLabel(x.owner)}`),
        el("h3", null, ruleName(x.rule_id)),
        el("p", { class: "lead" }, `${x.account_name || "—"} · ${x.entity_id}${x.deal_id && x.deal_id !== x.entity_id ? " · " + x.deal_id : ""}`),
        el("div", { class: "tags" }, sevTag(x.severity), el("span", { class: "tag" }, x.currency), x.account_executive ? el("span", { class: "tag" }, x.account_executive) : null)),
      el("div", { class: "tiles" },
        el("div", { class: "tile" }, el("p", { class: "l" }, t().amount), el("p", { class: "v crit" }, money(x.amount_at_risk, x.currency))),
        el("div", { class: "tile" }, el("p", { class: "l" }, t().inEur), el("p", { class: "v" }, money(x.amount_at_risk_reporting_eur, "EUR")),
          ...fxNote(x)),
        el("div", { class: "tile" }, el("p", { class: "l" }, t().entityT), el("p", { class: "v" }, x.entity_id), el("p", { class: "x" }, x.deal_id || ""))),
      el("div", { class: "sec" }, el("h4", null, t().nextStep), el("p", { class: "action" }, action(x.recommended_action)),
        el("div", { class: "pills" }, button(`${ruleCode(x.rule_id)} · ${t().views.controls}`, "sm", () => setView("controls", { detail: x.rule_id })),
          button(`${exposureName(x.exposure)} · ${t().views.exposure}`, "sm", () => setView("exposure", { detail: x.exposure })),
          button(t().views.integrity, "sm", () => setView("integrity")))),
      el("div", { class: "sec" }, el("h4", null, t().chain), sourceRows),
      el("div", { class: "sec" }, el("h4", null, t().evidence), cmp, el("p", { class: "note" }, disclaimerText(state.run))),
    ];
  }

  // ------------------------------------------------------------------ billing support queue
  // A long text kept to three lines; "Read more" shows the rest, so tickets keep the same proportions.
  function foldable(text) {
    const p = el("p", { class: "action fold" }, text);
    if (String(text).length < 150) { p.classList.remove("fold"); return p; }
    const more = el("button", { type: "button", class: "link-btn", "aria-expanded": "false" }, t().readMore);
    more.addEventListener("click", () => { const open = p.classList.toggle("open"); more.textContent = open ? t().readLess : t().readMore; more.setAttribute("aria-expanded", String(open)); });
    return el("div", { class: "fold-w" }, p, more);
  }
  function viewQueue() {
    const out = head(t().views.queue, t().queueLead, button(t().openRegister, "primary", () => openFinding(null)));
    const QUEUE_RULES = ["R4_FAILED_PAYMENT_DUNNING", "R5_INVOICE_CASH_GAP"];
    const all = state.run.findings.filter((f) => QUEUE_RULES.includes(f.rule_id)).sort(byEur);
    if (!all.length) { out.push(el("p", { class: "empty" }, t().queueEmpty)); return out; }
    // Segments with their counts, a search, and the total of what is shown (ref. review queue): read-only, no status to set.
    if (!QUEUE_RULES.includes(state.qSeg)) state.qSeg = "";
    const q = state.qq.trim().toLowerCase();
    const items = all.filter((x) => (!state.qSeg || x.rule_id === state.qSeg)
      && (!q || [x.account_name, x.entity_id, x.deal_id, ownerLabel(x.owner)].join(" ").toLowerCase().includes(q)));
    const seg = el("div", { class: "seg qseg", role: "group", "aria-label": t().views.queue },
      ...[["", t().qAll, all.length], ...QUEUE_RULES.map((r) => [r, ruleName(r), all.filter((x) => x.rule_id === r).length])].map(([r, label, n]) =>
        el("button", { type: "button", "aria-pressed": String(state.qSeg === r), "data-fk": `qseg:${r}`, on: { click: () => { state.qSeg = r; render(); } } },
          label, el("span", { class: "count" }, n))));
    const input = el("input", { type: "search", placeholder: t().qSearch, "aria-label": t().qSearch, value: state.qq, "data-fk": "qsearch" });
    input.addEventListener("input", () => { state.qq = input.value; render(); const n = document.querySelector(".qbar .search input"); if (n) n.setSelectionRange(n.value.length, n.value.length); });
    // The queue mixes collections (R4) with R5's exposures, so it shows no amount total of its own: a count per
    // exposure, and a link to that exposure, where the total is the engine's (summary.at_risk_eur_by_exposure).
    const byExp = countsBy(items, "exposure");
    const totals = EXPOSURE_KEYS.filter((e) => byExp[e]).map((e) => button(`${exposureName(e)} · ${byExp[e]}`, "sm",
      () => setView("exposure", { detail: e, from: "" })));
    out.push(el("div", { class: "qbar" }, seg, el("label", { class: "search" }, ico("M7 12.5a5.5 5.5 0 1 1 0-11 5.5 5.5 0 0 1 0 11Zm4-1.5 3.5 3.5"), input),
      el("p", { class: "qtotal", "aria-live": "polite" }, el("b", null, t().qCount(items.length))),
      totals.length ? el("div", { class: "pills qexp", role: "group", "aria-label": t().qExpTotal }, ...totals) : null));
    if (!items.length) { out.push(el("p", { class: "note" }, t().qNone)); return out; }
    const list = el("div", { class: "tickets" });
    const shown = pageFor("queue", JSON.stringify([state.qSeg, state.qq]), 0);
    for (const x of items.slice(0, shown)) {
      const c = (x.evidence || {}).compared || {};
      const facts = el("dl", { class: "facts" });
      const fact = (k, v) => facts.append(el("div", null, el("dt", null, k), el("dd", null, v ?? "—")));
      fact(t().amount, amount(x.amount_at_risk, x.currency));
      if (x.rule_id === "R4_FAILED_PAYMENT_DUNNING") {
        fact(t().failure, c.last_failure_reason || "—"); fact(t().daysPastDue, c.days_past_due); fact(t().outstanding, amount(c.outstanding, x.currency));
        fact(t().attempts, c.attempt_count); fact(t().mrr, amount(c.contracted_mrr, x.currency));
      } else {
        fact(t().situation, t().situations[c.situation] || c.situation); fact(t().invoiceTotal, amount(c.invoice_total, x.currency));
        fact(t().settled, amount(c.settled_cash, x.currency)); fact(t().pending, amount(c.pending_cash, x.currency));
        if (c.other_currency_movements) fact(t().converted, amount(c.other_currency_cash_converted, x.currency));
      }
      const copyBtn = button(t().copy, "sm", async () => {
        const text = [`${ruleCode(x.rule_id)} ${x.entity_id} (${x.deal_id || "—"}) ${x.account_name || ""}`,
          `${sevLabel(x.severity)} · ${money(x.amount_at_risk, x.currency)}`, action(x.recommended_action)].join("\n");
        try { await navigator.clipboard.writeText(text); copyBtn.textContent = t().copied; } catch (e) { /* clipboard refused: no-op */ }
      });
      list.append(el("article", { class: "card ticket rv" },
        el("div", { class: "card-h" }, el("div", null, el("div", { class: "card-t" }, `${x.account_name || "—"}`),
          el("div", { class: "card-s" }, `${x.entity_id} · ${ruleName(x.rule_id)} · ${ownerLabel(x.owner)}`)), sevTag(x.severity)),
        el("div", { class: "card-b" }, facts, foldable(action(x.recommended_action)),
          el("div", { class: "head-a" }, copyBtn, button(t().openFinding, "sm light", () => openFinding(x))))));
    }
    out.push(list, moreRow("queue", shown, items.length));
    return out;
  }

  // ------------------------------------------------------------------ benchmark
  function scoreCard(title, s) {
    if (!s || s.status !== "ok") return el("section", { class: "card c-6" }, el("div", { class: "card-h" }, el("div", { class: "card-t" }, title)), el("div", { class: "card-b" }, "—"));
    const tb = el("tbody");
    for (const [r, v] of Object.entries(s.per_rule)) tb.append(el("tr", null, el("td", null, ...ruleLabel(r)),
      el("td", { class: "num" }, `${v.found} / ${v.expected}`), el("td", { class: "num" }, v.false_positives)));
    return el("section", { class: "card c-6 rv" },
      el("div", { class: "card-h" }, el("div", null, el("div", { class: "card-t" }, title), el("div", { class: "card-s" }, `${t().asOf} ${date(s.as_of_date)}`)),
        el("span", { class: "tag fill " + (s.passed ? "ok" : "crit") }, s.passed ? t().passed : t().failed)),
      el("div", { class: "card-b" },
        el("p", { class: "ratio" }, `${s.recall.found} / ${s.recall.expected}`, el("small", null, `${t().recall} ${money(s.recall.pct)} %`)),
        el("div", { class: "kv" },
          el("div", null, `${t().precision}${t().colon}${s.precision.true_positives} / ${s.precision.true_positives + s.precision.false_positives} (${money(s.precision.pct)} %)`),
          el("div", null, `${t().severityAgree}${t().colon}${s.severity_agreement.matching} / ${s.severity_agreement.of}`),
          el("div", null, `${t().amountsExact}${t().colon}${s.amount_exact.matching} / ${s.amount_exact.of}`),
          el("div", null, `${t().eurGap}${t().colon}${money(s.financial.abs_gap_eur, "EUR")}`),
          el("div", null, `${t().decoys}${t().colon}${s.decoys.fired.length} / ${s.decoys.count}`))),
      table(el("thead", null, el("tr", null, el("th", null, t().perRule), el("th", { class: "num" }, t().found), el("th", { class: "num" }, t().falsePos))), tb));
  }
  // UI-82: how the benchmark is measured, stated from engine/benchmark.py, tools/generate_blind_test.py and the
  // README's Benchmark section. The pass criteria are the engine's constants (MIN_RECALL, MIN_PRECISION; a unit
  // test compares them); dates and counts are read from the published benchmark files, never written here.
  const BENCH_CRITERIA = { minRecall: "95", minPrecision: "100" };
  const BENCH_METHOD = {
    en: {
      title: "How the benchmark is measured", open: "How it is measured",
      lead: "What each score measures, how engine/benchmark.py computes it, and what the result does not establish.",
      procT: "Procedure",
      proc: [
        "The engine runs on the dataset exactly as on real exports (report.build). It never reads expected_findings.csv; only the scorer does, after the run.",
        "The as-of date is the one manifest.json declares. A dataset blocked by the data checks scores as a failure.",
        "A finding matches an expected one when both its rule and its entity are the same (rule_id, entity_id).",
        "The published figures in this viewer are the scorer's own output (make ui-sync writes ui/benchmark_*.json).",
      ],
      measT: "What each score measures", colScore: "Score", colHow: "How it is computed", colGate: "Pass criterion",
      meas: [
        ["Recall", "Matched findings ÷ expected findings.", (c) => `At least ${c.minRecall} %`],
        ["Precision", "Matched findings ÷ every finding the engine produced.", (c) => `Exactly ${c.minPrecision} %`],
        ["Severity agreement", "Matched findings whose severity equals the expected severity.", () => "Reported, not a criterion"],
        ["Amounts exact to the cent", "Matched findings whose amount at risk and currency equal the expected ones, as text.", () => "Reported, not a criterion"],
        ["Gap on total EUR exposure", "The absolute difference between the sum of expected and detected EUR amounts over the whole set. It adds every exposure together, so it is a scoring check, not an exposure figure.", () => "Reported, not a criterion"],
        ["Decoys fired", "Planted cases that must not fire (manifest.json, decoys), matched on entity or deal.", () => "None may fire"],
      ],
      setsT: "The two datasets", setDev: "Development set", setBlind: "Blind validation set",
      setDevS: "sample_data, built by tools/generate_sample_data.py alongside the engine.",
      setBlindS: "blind_test_data, built by tools/generate_blind_test.py: an independent author who received the specification and the contract files only, never the engine, its tests or the development set, and computed every expected finding itself. Different as-of date and different thresholds.",
      asOf: "As of", decoys: "Decoys", expected: "Expected findings",
      notT: "What the result does not establish",
      not: [
        "The rules and the blind set come from the same written specification, and the blind author is the same model family as the engine's author. A perfect score shows the engine implements that specification; it does not show coverage of real-world leakage patterns the specification does not describe. Only a pilot on real exports can.",
        "The Git history shows the blind data existed before the engine commit that was scored. It does not show that the engine was not edited between the scored run and that commit. Anyone can rerun the score on any later commit.",
        "Fixes made after the score (double counting between rules on one invoice) are not covered by the blind set: no invoice in it appears in two findings.",
        "An earlier version of the rules scored 29 of 29 on an earlier blind set. The rules changed since, so that score no longer applies.",
      ],
      src: "Sources: engine/benchmark.py, tools/generate_blind_test.py, blind_test_data/manifest.json, README.md (Benchmark).",
    },
    fr: {
      title: "Comment le benchmark est mesuré", open: "Comment il est mesuré",
      lead: "Ce que mesure chaque score, comment engine/benchmark.py le calcule, et ce que le résultat n'établit pas.",
      procT: "Procédure",
      proc: [
        "Le moteur tourne sur le jeu de données exactement comme sur des exports réels (report.build). Il ne lit jamais expected_findings.csv ; seul l'outil de notation le lit, après l'exécution.",
        "La date de référence est celle déclarée par manifest.json. Un jeu bloqué par les contrôles des données est noté en échec.",
        "Un constat correspond à un constat attendu quand sa règle et son entité sont les mêmes (rule_id, entity_id).",
        "Les chiffres publiés dans cette visionneuse sont la sortie même de l'outil de notation (make ui-sync écrit ui/benchmark_*.json).",
      ],
      measT: "Ce que mesure chaque score", colScore: "Score", colHow: "Comment il est calculé", colGate: "Critère de réussite",
      meas: [
        ["Rappel", "Constats correspondants ÷ constats attendus.", (c) => `Au moins ${c.minRecall} %`],
        ["Précision", "Constats correspondants ÷ tous les constats produits par le moteur.", (c) => `Exactement ${c.minPrecision} %`],
        ["Sévérités concordantes", "Constats correspondants dont la sévérité est celle attendue.", () => "Indiqué, pas un critère"],
        ["Montants exacts au centime", "Constats correspondants dont le montant à risque et la devise sont ceux attendus, au caractère près.", () => "Indiqué, pas un critère"],
        ["Écart sur l'exposition totale en EUR", "La différence absolue entre la somme des montants EUR attendus et détectés sur tout le jeu. Elle additionne toutes les expositions : c'est un contrôle de notation, pas un chiffre d'exposition.", () => "Indiqué, pas un critère"],
        ["Leurres déclenchés", "Cas plantés qui ne doivent pas se déclencher (manifest.json, decoys), reconnus par entité ou par deal.", () => "Aucun ne doit se déclencher"],
      ],
      setsT: "Les deux jeux de données", setDev: "Jeu de développement", setBlind: "Jeu de validation en aveugle",
      setDevS: "sample_data, construit par tools/generate_sample_data.py avec le moteur.",
      setBlindS: "blind_test_data, construit par tools/generate_blind_test.py : un auteur indépendant qui n'a reçu que la spécification et les fichiers de contrat, jamais le moteur, ses tests ni le jeu de développement, et qui a calculé lui-même chaque constat attendu. Autre date de référence et autres seuils.",
      asOf: "Au", decoys: "Leurres", expected: "Constats attendus",
      notT: "Ce que le résultat n'établit pas",
      not: [
        "Les règles et le jeu en aveugle viennent de la même spécification écrite, et l'auteur du jeu est de la même famille de modèles que l'auteur du moteur. Un score parfait montre que le moteur applique cette spécification ; il ne montre pas qu'il couvre les fuites réelles que la spécification ne décrit pas. Seul un pilote sur des exports réels le peut.",
        "L'historique Git montre que les données en aveugle existaient avant le commit du moteur noté. Il ne montre pas que le moteur n'a pas été modifié entre l'exécution notée et ce commit. Chacun peut relancer la notation sur tout commit ultérieur.",
        "Les corrections faites après la notation (double comptage entre règles sur une même facture) ne sont pas couvertes par le jeu en aveugle : aucune facture n'y figure dans deux constats.",
        "Une version antérieure des règles avait obtenu 29 sur 29 sur un jeu en aveugle antérieur. Les règles ont changé depuis : ce score ne s'applique plus.",
      ],
      src: "Sources : engine/benchmark.py, tools/generate_blind_test.py, blind_test_data/manifest.json, README.md (Benchmark).",
    },
  };
  function viewBenchmarkMethod() {
    const m = BENCH_METHOD[state.lang], b = state.benchmarks || {};
    const out = head(m.title, m.lead, button(t().backTo(t().views.benchmark), "ghost", () => setView("benchmark", { detail: "" })));
    const proc = el("ol", { class: "card-b plain limits steps" }, ...m.proc.map((x) => el("li", null, x)));
    const mt = el("tbody");
    for (const [name, how, gate] of m.meas) mt.append(el("tr", null, el("td", null, el("span", { class: "t" }, name)), el("td", null, how), el("td", null, gate(BENCH_CRITERIA))));
    const set = (label, text, r) => el("div", { class: "tile" }, el("p", { class: "l" }, label), el("p", { class: "x" }, text),
      r && r.status === "ok" ? el("p", { class: "x mono" }, `${m.asOf} ${date(r.as_of_date)} · ${m.expected} ${r.recall.expected} · ${m.decoys} ${r.decoys.count}`) : null);
    out.push(el("div", { class: "grid" },
      card(m.procT, null, proc, "c-12"),
      card(m.measT, null, table(el("thead", null, el("tr", null, el("th", null, m.colScore), el("th", null, m.colHow), el("th", null, m.colGate))), mt), "c-12"),
      card(m.setsT, null, el("div", { class: "card-b tiles wide" }, set(m.setDev, m.setDevS, b.sample), set(m.setBlind, m.setBlindS, b.blind)), "c-12"),
      card(m.notT, null, el("ul", { class: "card-b plain limits" }, ...m.not.map((x) => el("li", null, x))), "c-12")));
    out.push(el("p", { class: "note" }, m.src));
    return out;
  }
  function viewBenchmark() {
    if (state.detail === "method") return viewBenchmarkMethod();
    const out = head(t().views.benchmark, t().benchLead, button(BENCH_METHOD[state.lang].open, "", () => setView("benchmark", { detail: "method" })));
    if (!state.benchmarks) { out.push(el("p", { class: "empty" }, t().benchMissing)); return out; }
    out.push(el("div", { class: "grid" }, scoreCard(t().blind, state.benchmarks.blind), scoreCard(t().sample, state.benchmarks.sample)));
    return out;
  }

  // ------------------------------------------------------------------ audit
  function viewAudit() {
    const run = state.run;
    const out = head(t().views.audit, t().auditLead);
    const card = (title, body, sub) => el("section", { class: "card c-12 rv" }, el("div", { class: "card-h" }, el("div", null, el("div", { class: "card-t" }, title),
      sub ? el("div", { class: "card-s" }, sub) : null)), body);
    const grid = el("div", { class: "grid" });
    // The session log (ref. audit log): search, actor, event, one line of detail, time. In memory only.
    const evq = state.evq.trim().toLowerCase();
    const evs = state.events.filter((e) => !evq || `${t().ev[e.kind]} ${e.detail}`.toLowerCase().includes(evq));
    const evInput = el("input", { type: "search", placeholder: t().evSearch, "aria-label": t().evSearch, value: state.evq, "data-fk": "evsearch" });
    evInput.addEventListener("input", () => { state.evq = evInput.value; render(); const n = document.querySelector(".events-c .search input"); if (n) n.setSelectionRange(n.value.length, n.value.length); });
    const fmtTime = (d) => d.toLocaleTimeString(state.lang === "fr" ? "fr-FR" : "en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
    const evList = el("ol", { class: "events" }, ...evs.map((e) => el("li", { class: "ev " + e.kind },
      el("p", null, el("b", null, t().actor), " – ", el("span", { class: "evk" }, t().ev[e.kind])),
      e.detail ? el("p", { class: "evd" }, e.detail) : null,
      el("p", { class: "evt mono" }, fmtTime(e.at)))));
    grid.append(el("section", { class: "card c-12 rv events-c" },
      el("div", { class: "card-h" }, el("div", null, el("div", { class: "card-t" }, t().sessionT), el("div", { class: "card-s" }, t().sessionS))),
      el("div", { class: "card-b" }, el("label", { class: "search" }, ico("M7 12.5a5.5 5.5 0 1 1 0-11 5.5 5.5 0 0 1 0 11Zm4-1.5 3.5 3.5"), evInput),
        evs.length ? evList : el("p", { class: "note" }, t().evNone))));
    if (run.policy) {
      const tb = el("tbody");
      for (const [k, v] of Object.entries(run.policy)) tb.append(el("tr", null, el("td", { class: "mono" }, k), el("td", { class: "num" }, v)));
      grid.append(card(t().thresholds, table(el("thead", null, el("tr", null, el("th", null, t().key2), el("th", { class: "num" }, t().value))), tb)));
    }
    const trail = run.audit_trail || {};
    const tb = el("tbody");
    const row = (g, name, h) => tb.append(el("tr", null, el("td", null, g), el("td", { class: "mono" }, name), el("td", { class: "hash" }, h || "—")));
    for (const [n, h] of Object.entries(trail.inputs || {})) row(t().inputs, n, h);
    for (const [n, h] of Object.entries(trail.contracts || {})) row(t().contracts, n, h);
    row(t().engineSrc, "engine/**/*.py", trail.engine_source);
    row(t().reportBody, "run.json", trail.report_body_sha256);
    grid.append(card(t().fingerprints, table(el("thead", null, el("tr", null, el("th", null, el("span", { class: "sr-only" }, t().fpGroup)), el("th", null, t().file), el("th", null, "SHA-256"))), tb),
      trail.note ? (state.lang === "fr" ? t().trailNote : trail.note) : null));
    grid.append(card(t().privacy, el("div", { class: "card-b" }, el("p", null, run.privacy && run.privacy.pii_redaction ? `${t().redacted} ${run.privacy.salt_fingerprint}).` : t().notRedacted))));
    const lim = el("tbody");
    for (const l of run.known_limits || []) lim.append(el("tr", null, el("td", { class: "mono" }, l.id), el("td", null, state.lang === "fr" && t().limitText[l.id] ? t().limitText[l.id] : l.description)));
    grid.append(card(t().limits, table(el("thead", null, el("tr", null,
      el("th", { scope: "col" }, t().limitId), el("th", { scope: "col" }, t().limitDescription))), lim)));
    out.push(grid, el("p", { class: "note" }, disclaimerText(run)));
    return out;
  }

  // ------------------------------------------------------------------ shared pieces of the new screens
  const card = (title, sub, body, cls, ...actions) => el("section", { class: "card " + (cls || "c-12") + " rv" },
    el("div", { class: "card-h" }, el("div", null, el("h3", { class: "card-t" }, title), sub ? el("div", { class: "card-s" }, sub) : null),
      actions.length ? el("div", { class: "head-a" }, ...actions) : null), body);
  // Rows follow F3 (G-10): the first cell's content moves into a real button; its click bubbles to the row.
  const goRow = (fn, first, ...cells) => { first.replaceChildren(rowButton([...first.childNodes])); return el("tr", { class: "go", on: { click: fn } }, first, ...cells); };
  const countsBy = (list, key) => list.reduce((m, f) => { m[f[key]] = (m[f[key]] || 0) + 1; return m; }, {});
  const blank = () => ({ severity: "", rule: "", currency: "", owner: "", exposure: "" });
  // The population behind a headline, in the register, remembering where it was opened from (USER_JOURNEY.md §6).
  function openPopulation(filters, from) {
    setView("exceptions", { filters: Object.assign(blank(), filters), sel: null, q: "", from: from || "" });
  }
  function openFindingFrom(f, from) {
    setView("exceptions", { filters: blank(), sel: fid(f), q: "", from: from || "" });
  }
  const fromLabel = (from) => {
    const [v, d] = String(from || "").split("/");
    if (v === "controls" && RULES.includes(d)) return `${ruleCode(d)} · ${ruleName(d)}`;
    if (v === "exposure" && EXPOSURE_KEYS.includes(d)) return exposureName(d);
    if (v === "data" && /^a\d+$/.test(d || "")) return t().anT;
    if (v === "source") return t().views.source;
    return t().views[v] || "";
  };
  function backFrom() {
    const [v, d] = String(state.from || "").split("/");
    return Object.hasOwn(VIEWS, v) ? button(t().backTo(fromLabel(state.from)), "ghost", () => setView(v, { detail: d || "", from: "" })) : null;
  }
  // A rule's limits, each list labelled with its source: the report's own known_limits that name the rule code,
  // then the specification's (contracts/README.md, Known limits). Nothing is merged or reworded.
  function ruleLimits(run, r) {
    const code = ruleCode(r), re = new RegExp(`\\b${code}\\b`);
    const fromRun = (run.known_limits || []).filter((l) => typeof l.description === "string" && re.test(l.description))
      .map((l) => (state.lang === "fr" && t().limitText[l.id] ? t().limitText[l.id] : l.description));
    const fromSpec = Object.values(RULE_LIMITS).filter((l) => l.rules.includes(r)).map((l) => l[state.lang]);
    if (!fromRun.length && !fromSpec.length) return el("p", { class: "card-b note" }, t().ctlNoLimit);
    const group = (label, list) => (list.length ? [el("h4", { class: "lim-h" }, label), el("ul", { class: "plain limits" }, ...list.map((x) => el("li", null, x)))] : []);
    return el("div", { class: "card-b stack" }, ...group(t().limRun, fromRun), ...group(t().limSpec, fromSpec));
  }
  const notRun = () => el("p", { class: "alert", role: "status" }, t().ctlNotRunS);
  const sevSplit = (list, label) => { const n = countsBy(list, "severity"); return el("span", { class: "tags", title: t().sevNote }, label ? el("span", { class: "sm" }, t().sevBy) : null, ...SEVERITIES.filter((s0) => n[s0]).map((s0) => el("span", { class: "tag fill " + ({ High: "crit", Medium: "warn", Low: "" }[s0]) }, `${sevLabel(s0)} ${nf(n[s0])}`))); };
  function findingsTable(list, from) {
    const tb = el("tbody"), owners = new Set(list.map((f) => f.owner)).size > 1;
    for (const f of [...list].sort(byEur).slice(0, 8)) tb.append(goRow(() => openFindingFrom(f, from),
      el("td", null, el("span", { class: "t" }, f.account_name || f.entity_id), el("span", { class: "cat" }, f.entity_id)),
      owners ? el("td", null, ownerLabel(f.owner)) : null, el("td", null, sevTag(f.severity)), el("td", { class: "num" }, amount(f.amount_at_risk_reporting_eur, "EUR"))));
    return table(el("thead", null, el("tr", null, el("th", null, t().account), owners ? el("th", null, t().owner) : null, el("th", null, t().severity), el("th", { class: "num" }, t().atRiskEur))), tb);
  }

  // ------------------------------------------------------------------ UI-22 exposure overview, UI-23 exposure breakdown
  function viewExposure() {
    const run = state.run, e = EXPOSURE_KEYS.includes(state.detail) ? state.detail : "";
    if (!e) {
      const out = head(t().views.exposure, t().expLead);
      if (run.status !== "ok") return out.concat(notRun());
      const tb = el("tbody");
      for (const [x] of EXPOSURES) {
        const list = run.findings.filter((f) => f.exposure === x);
        tb.append(goRow(() => setView("exposure", { detail: x }),
          el("td", null, el("span", { class: "t" }, exposureName(x)), el("span", { class: "sm" }, EXPOSURE_MEANING[state.lang][x])),
          el("td", null, list.length ? sevSplit(list) : el("span", { class: "sm" }, t().ctlClear)),
          el("td", null, ticks(shareOf(BigInt(list.length), BigInt(run.findings.length)))),
          el("td", { class: "num" }, nf(list.length)),
          el("td", { class: "num" }, amount(aggregateText(run.summary.at_risk_eur_by_exposure[x]), "EUR"))));
      }
      out.push(card(t().exposureT, t().sevNote,
        table(el("thead", null, el("tr", null, el("th", null, t().exposure), el("th", null, t().sevSplit), el("th", null, t().expShare), el("th", { class: "num" }, t().count), el("th", { class: "num" }, t().atRiskEur))), tb),
        null, el("span", { class: "tag warn" }, t().expNoTotal)));
      out.push(el("p", { class: "note" }, disclaimerText(run)));
      return out;
    }
    const list = run.status === "ok" ? run.findings.filter((f) => f.exposure === e) : [];
    const kpi = EXPOSURES.find(([x]) => x === e)[1];
    const from = `exposure/${e}`;
    const out = head(exposureName(e), EXPOSURE_MEANING[state.lang][e],
      button(t().views.exposure, "ghost", () => setView("exposure", { detail: "" })),
      list.length ? button(t().openN(list.length), "primary", () => openPopulation({ exposure: e }, from)) : null);
    if (run.status !== "ok") return out.concat(notRun());
    const ccy = el("tbody");
    for (const c of CURRENCIES) {
      const r = c === "EUR" ? null : closingRate(run, c);
      ccy.append(el("tr", null, el("td", null, c), el("td", { class: "num" }, String(list.filter((f) => f.currency === c).length)),
        el("td", { class: "num mono" }, c === "EUR" ? "—" : r ? rateText(r) : "—"),
        el("td", { class: "num" }, amount(run.kpis.by_currency[c][kpi], c))));
    }
    const rules = el("tbody"), n = countsBy(list, "rule_id");
    for (const r of RULES.filter((x) => n[x])) rules.append(goRow(() => openPopulation({ exposure: e, rule: r }, from),
      el("td", null, ...ruleLabel(r)), el("td", null, ownerLabel(RULE_SPEC[r].owner)), el("td", { class: "num" }, String(n[r]))));
    out.push(el("div", { class: "tiles wide rv" },
      el("div", { class: "tile" }, el("p", { class: "l" }, t().inEur), el("p", { class: "v" + (list.length ? " crit" : "") }, money(aggregateText(run.summary.at_risk_eur_by_exposure[e]), "EUR"))),
      el("div", { class: "tile" }, el("p", { class: "l" }, t().statFindings), el("p", { class: "v" }, String(list.length)), el("div", { class: "x" }, sevSplit(list))),
      el("div", { class: "tile" }, el("p", { class: "l" }, t().expDefinition), el("p", { class: "x" }, state.lang === "fr" ? KPI_DEFS_FR[kpi] : ((run.kpi_definitions || {})[kpi] || "")))));
    out.push(el("div", { class: "grid" },
      card(t().expByCcy, t().expByCcyS, table(el("thead", null, el("tr", null, el("th", null, t().currency), el("th", { class: "num" }, t().count), el("th", { class: "num" }, t().fxRateCol), el("th", { class: "num" }, t().amount))), ccy), "c-6"),
      card(t().expByRule, null, list.length ? table(el("thead", null, el("tr", null, el("th", null, t().rule), el("th", null, t().ctlOwner), el("th", { class: "num" }, t().count))), rules)
        : el("p", { class: "card-b note" }, t().expNone), "c-6"),
      list.length ? card(t().expLargest, null, findingsTable(list, from), "c-12") : null));
    return out;
  }

  // ------------------------------------------------------------------ UI-19 control library, UI-20 control detail
  function controlStatus(run, r) {
    if (run.status !== "ok") return el("span", { class: "tag warn" }, t().ctlNotRun);
    const n = (run.summary.by_rule || {})[r] || 0;
    return n ? el("span", { class: "tag fill crit" }, `${t().ctlFired} ${n}`) : el("span", { class: "tag ok" }, t().ctlClear);
  }
  function viewControls() {
    const run = state.run, r = RULES.includes(state.detail) ? state.detail : "";
    if (!r) {
      const out = head(t().views.controls, t().ctlLead);
      if (run.status !== "ok") out.push(notRun());
      const tb = el("tbody");
      for (const x of RULES) tb.append(goRow(() => setView("controls", { detail: x }),
        el("td", null, el("span", { class: "t" }, ...ruleLabel(x)), el("span", { class: "sm clamp" }, words(RULE_SPEC[x][state.lang][0]))),
        el("td", null, ownerLabel(RULE_SPEC[x].owner)),
        el("td", null, controlStatus(run, x)),
        el("td", { class: "num" }, run.status !== "ok" ? "—" : RULE_SPEC[x].exposures.length > 1 ? el("span", { class: "sm" }, t().ctlMultiS)
          : amount(aggregateText(run.summary.at_risk_eur_by_rule[x]), "EUR"))));
      out.push(card(t().views.controls, null,
        table(el("thead", null, el("tr", null, el("th", null, t().rule), el("th", null, t().ctlOwner), el("th", null, t().ctlResult), el("th", { class: "num" }, t().atRiskEur))), tb)));
      return out;
    }
    const spec = RULE_SPEC[r], [trigger, basis, sev] = spec[state.lang];
    const list = run.status === "ok" ? run.findings.filter((f) => f.rule_id === r) : [];
    const from = `controls/${r}`;
    const out = head(ruleName(r), `${ruleCode(r)} · ${t().ctlOwner} ${ownerLabel(spec.owner)}`,
      button(t().views.controls, "ghost", () => setView("controls", { detail: "" })),
      list.length ? button(t().openN(list.length), "primary", () => openPopulation({ rule: r }, from)) : null);
    if (run.status !== "ok") out.push(notRun());
    const def = el("dl", { class: "spec" }, el("dt", null, t().ctlTrigger), el("dd", null, words(trigger)), el("dt", null, t().ctlAmount), el("dd", null, words(basis)),
      el("dt", null, t().ctlSeverity), el("dd", null, words(sev)));
    const th = el("tbody");
    for (const k of spec.thresholds) th.append(el("tr", null, el("td", { title: k }, words(k).replace(/^./, (c) => c.toUpperCase())), el("td", { class: "num" }, (run.policy || {})[k] ?? "—")));
    const files = [...new Set(list.flatMap((f) => f.evidence.sources.map((s0) => s0.file)))].sort();
    out.push(el("div", { class: "grid" },
      card(t().ctlResult, run.status === "ok" && !list.length ? t().ctlClearS : null, el("div", { class: "card-b stack" },
        controlStatus(run, r),
        run.status !== "ok" ? null : spec.exposures.length > 1 ? el("p", { class: "note" }, t().ctlMulti)
          : el("p", { class: "big" }, money(aggregateText(run.summary.at_risk_eur_by_rule[r]), "EUR")),
        list.length ? sevSplit(list, true) : null, list.length ? el("p", { class: "note" }, t().sevNote) : null), "c-5"),
      card(t().ctlDefinition, null, el("div", { class: "card-b" }, def), "c-7"),
      card(t().ctlThresholds, null, spec.thresholds.length ? table(el("thead", null, el("tr", null, el("th", null, t().key2), el("th", { class: "num" }, t().value))), th)
        : el("p", { class: "card-b note" }, t().ctlNoThreshold), "c-6"),
      card(t().ctlExposures, null, el("div", { class: "card-b pills" }, ...spec.exposures.map((e) =>
        button(`${exposureName(e)} · ${list.filter((f) => f.exposure === e).length}`, "sm", () => setView("exposure", { detail: e })))), "c-6"),
      card(t().ctlLimits, null, ruleLimits(run, r), "c-12"),
      list.length ? card(t().toReview, null, findingsTable(list, from), "c-12") : null,
      files.length ? card(t().ctlFiles, null, el("div", { class: "card-b pills" }, ...files.map((f) =>
        button(t().source[SOURCE_KIND[f]] || f, "sm", () => setView("data", { dataFile: f })))), "c-12") : null));
    out.push(tech(el("p", null, t().ctlSpec), el("p", { class: "mono" }, [...spec.thresholds, ...files].join(" · ") || "—")));
    return out;
  }

  // ------------------------------------------------------------------ UI-08 data sources, UI-13 data quality, UI-14 validation errors
  function viewData() {
    const run = state.run, d = run.data_checks, trail = run.audit_trail || {}, rc = run.row_counts || {};
    const am = /^a(\d{1,5})$/.exec(state.detail || "");
    if (am && d.anomalies[Number(am[1])]) return viewAnomaly(Number(am[1]));
    const out = head(t().views.data, t().dataLead);
    const perFile = countsBy(d.anomalies, "file");
    const names = [...new Set([...Object.keys(trail.inputs || {}), ...Object.keys(rc).map((k) => `${k}.csv`), ...Object.keys(perFile)])].sort();
    if (d.anomalies.length) out.push(el("p", { class: "alert", role: "status" }, t().dataBlocked(d.anomalies.length)));
    const tb = el("tbody"), techRows = el("tbody");
    for (const name of names) {
      const stem = name.replace(/\.csv$/, ""), bad = perFile[name] || 0, contractName = `${stem}.contract.json`;
      const cells = [el("td", null, el("span", { class: "t" }, t().source[SOURCE_KIND[name]] || name), el("span", { class: "sm mono" }, name)),
        el("td", { class: "num" }, typeof rc[stem] === "number" ? nf(rc[stem]) : "—"),
        el("td", null, bad ? el("span", { class: "tag fill crit" }, t().dataFailed(bad)) : el("span", { class: "tag ok" }, t().dataPassed))];
      techRows.append(el("tr", null, el("td", { class: "mono" }, name), el("td", { class: "mono" }, (trail.contracts || {})[contractName] ? contractName : "—"),
        el("td", { class: "hash" }, (trail.inputs || {})[name] || "—")));
      tb.append(bad ? goRow(() => setView("data", { dataFile: name }), ...cells) : el("tr", null, ...cells));
    }
    out.push(card(t().dataSources, null, el("div", null, table(el("thead", null, el("tr", null, el("th", null, t().file), el("th", { class: "num" }, t().rows),
      el("th", null, t().status))), tb), tech(el("p", null, t().dataSourcesS), table(el("thead", null, el("tr", null, el("th", null, t().file),
      el("th", null, t().contract), el("th", null, t().fingerprint))), techRows)))));
    const pit = d.point_in_time || {}, list = el("ul", { class: "card-b plain" });
    const li = (a, b) => list.append(el("li", null, el("span", null, a), el("span", { class: "mono" }, nf(b ?? 0))));
    li(t().pitInvoices, pit.invoices_issued_after_as_of); li(t().pitCash, pit.settlements_after_as_of); li(t().pitWins, pit.deals_won_after_as_of);
    const file = d.anomalies.some((a) => a.file === state.dataFile) ? state.dataFile : "";
    const shown = d.anomalies.filter((a) => !file || a.file === file);
    const pick = el("select", { "aria-label": t().file, "data-fk": "data-file", on: { change: (e) => { state.dataFile = e.target.value; render(); } } },
      el("option", { value: "" }, t().allFiles), ...Object.keys(perFile).sort().map((f) => { const o = el("option", { value: f }, `${f} · ${perFile[f]}`); if (f === file) o.selected = true; return o; }));
    const errs = el("tbody");
    for (const a of shown.slice(0, 500)) {
      const i = d.anomalies.indexOf(a);
      errs.append(goRow(() => setView("data", { detail: `a${i}` }), el("td", { class: "mono" }, a.file), el("td", { class: "num" }, a.row ?? "—"),
        el("td", { class: "mono" }, a.column ?? "—"), el("td", { class: "mono wrapv" }, a.value ?? "—"), el("td", null, a.expected)));
    }
    out.push(el("div", { class: "grid" },
      card(t().dataErrors, t().dataErrorsS, d.anomalies.length
        ? el("div", null, el("div", { class: "filters row" }, pick, el("span", { class: "sm", "aria-live": "polite" }, t().shown(shown.length, d.anomalies.length))),
          table(el("thead", null, el("tr", null, ...[t().file, t().row, t().column, t().value, t().expected].map((h) => el("th", null, h)))), errs))
        : el("p", { class: "card-b" }, el("span", { class: "tag ok" }, t().dataNoErrors)), "c-7"),
      card(t().pitTitle, t().excludedNote, list, "c-5")));
    return out;
  }

  // ------------------------------------------------------------------ UI-31 integrity verification
  function viewIntegrity() {
    const run = state.run, p = state.proof || {};
    const out = head(t().views.integrity, t().intLead);
    const ident = el("dl", { class: "spec" },
      el("dt", null, t().intIdent), el("dd", null, t().identity[state.source] || "—"),
      el("dt", null, t().intAuth), el("dd", null, state.source === "demo" ? t().intAuthDemo : t().intAuthLocal),
      el("dt", null, t().intSig), el("dd", null, t().intSigNone));
    out.push(card(t().intIdentT, null, el("div", { class: "card-b stack" }, el("span", { class: "tag warn" }, t().intAuthTag), ident)));
    const verdict = (a, b) => (!a || !b ? el("span", { class: "tag warn" }, t().intNotComputed)
      : a === b ? el("span", { class: "tag fill ok" }, t().intMatch) : el("span", { class: "tag fill crit" }, t().intMismatch));
    const pair = (label, v) => [el("dt", null, label), el("dd", { class: "hash" }, v || "—")];
    const fileBody = el("div", { class: "card-b stack" });
    if (!p.file) fileBody.append(el("p", { class: "note" }, t().intNoCrypto));
    if (state.source === "demo") {
      fileBody.append(verdict(p.file, p.published), tech(el("p", null, t().intFileTech), el("dl", { class: "cmp hashes" }, ...pair(t().intComputed, p.file), ...pair(`${t().intPublished} · sample_run.json.sha256`, p.published))));
    } else {
      const input = el("input", { type: "file", accept: ".sha256,text/plain", "aria-label": t().intSidecarBtn, "data-fk": "sidecar" });
      input.addEventListener("change", (e) => { const f = e.target.files[0]; e.target.value = ""; loadSidecar(f); });
      const sc = p.sidecar || {};
      fileBody.append(el("div", { class: "head-a" }, el("label", { class: "btn sm file" }, el("span", null, t().intSidecarBtn), input), sc.expected ? verdict(p.file, sc.expected) : null),
        sc.reading ? el("p", { role: "status" }, t().evidenceReading) : null,
        sc.error ? el("p", { class: "alert", role: "alert" }, t()[sc.error]) : null,
        tech(el("p", null, t().intFileTech), el("dl", { class: "cmp hashes" }, ...pair(t().intComputed, p.file), ...(sc.expected ? pair(t().intExpected, sc.expected) : []))));
    }
    const sealBody = el("div", { class: "card-b stack" }, verdict(p.body, p.sealed), p.body && p.sealed && p.body !== p.sealed ? el("p", { class: "note" }, t().intMismatchBody) : null,
      tech(el("p", null, t().intBodyTech), el("dl", { class: "cmp hashes" }, ...pair(t().intComputed, p.body), ...pair(`${t().intExpected} · report_body_sha256`, p.sealed))));
    out.push(el("div", { class: "grid" },
      card(t().intFile, state.source === "demo" ? t().intFileS : `${t().intFileS} ${t().intSidecar}.`, fileBody, "c-6"),
      card(t().intBody, t().intBodyS, sealBody, "c-6"),
      card(t().intInputs, null, el("div", { class: "card-b" }, button(t().views.audit, "sm", () => setView("audit")), " ",
        button(t().views.data, "sm", () => setView("data"))), "c-12")));
    out.push(card(t().metaT, t().metaS, tech(declared(run)), "c-12"));
    out.push(el("p", { class: "note" }, t().intScope));
    return out;
  }
  function declared(run) {
    const k = run.kpis || {}, trail = run.audit_trail || {}, rc = run.row_counts || {}, dl = el("dl", { class: "card-b spec" });
    const row = (label, v, mono) => { if (v !== undefined && v !== null && v !== "") dl.append(el("dt", null, label), el("dd", mono ? { class: "mono" } : null, String(v))); };
    row(t().metaSchema, run.schema_version, true); row(t().metaTool, run.tool, true); row(t().metaEngine, run.engine_version, true);
    row(t().metaAsOf, date(run.as_of_date)); row(t().metaStatus, run.status, true); row(t().metaCcy, k.reporting_currency, true);
    row(t().metaFxDate, k.fx_closing_date ? date(k.fx_closing_date) : null); row(t().metaAlgo, trail.algorithm, true);
    row(t().metaPii, run.privacy ? (run.privacy.pii_redaction ? t().metaOn : t().metaOff) : null);
    const counts = Object.entries(rc).filter(([, v]) => typeof v === "number").map(([f, v]) => `${f} ${v}`).join(" · ");
    row(t().metaRows, counts, true);
    return dl;
  }

  // ------------------------------------------------------------------ UI-50 one validation anomaly
  function viewAnomaly(i) {
    const run = state.run, d = run.data_checks, a = d.anomalies[i], trail = run.audit_trail || {};
    const contractName = `${String(a.file).replace(/\.csv$/, "")}.contract.json`;
    const out = head(t().anT, t().anOf(i + 1, d.anomalies.length), button(t().backTo(t().views.data), "ghost", () => setView("data", { detail: "" })),
      Number.isInteger(a.row) ? button(t().anOpen, "", () => openSource(a.file, a.row, "", `data/a${i}`)) : null);
    const dl = el("dl", { class: "card-b spec" },
      el("dt", null, t().file), el("dd", { class: "mono" }, a.file),
      el("dt", null, t().srcLine), el("dd", { class: "mono" }, a.row ?? t().anWhole),
      el("dt", null, t().column), el("dd", { class: "mono" }, a.column ?? "—"),
      el("dt", null, t().anValue), el("dd", { class: "mono wrapv" }, a.value ?? "—"),
      el("dt", null, t().anExpected), el("dd", null, a.expected),
      el("dt", null, t().contract), el("dd", { class: "mono" }, (trail.contracts || {})[contractName] ? contractName : "—"),
      el("dt", null, t().srcRecorded), el("dd", { class: "hash" }, (trail.inputs || {})[a.file] || "—"),
      el("dt", null, t().anEffect), el("dd", null, t().anBlocks));
    out.push(card(t().anT, null, dl, "c-12"));
    return out;
  }

  // ------------------------------------------------------------------ UI-30 source record: the citation, and the row only from a verified copy
  function openSource(file, line, key, from) {
    setView("source", { detail: String(file), srcLine: String(line), srcKey: key ? String(key) : "", from: from || "" });
  }
  function citedFiles(run) {
    const names = new Set(Object.keys((run.audit_trail || {}).inputs || {}));
    for (const f of run.findings) for (const s0 of (f.evidence || {}).sources || []) names.add(s0.file);
    for (const a of run.data_checks.anomalies) names.add(a.file);
    return names;
  }
  // CSV records with the physical line each one ends on, the way Python's csv.reader counts line_num (engine/schema.py).
  function csvRecords(text) {
    const out = [];
    let field = "", rec = [], quoted = false, line = 1, i = text.charCodeAt(0) === 0xfeff ? 1 : 0, open = false;
    const end = () => { rec.push(field); out.push({ line, cells: rec }); rec = []; field = ""; open = false; };
    for (; i < text.length; i++) {
      const c = text[i];
      if (quoted) {
        if (c === '"') { if (text[i + 1] === '"') { field += '"'; i++; } else quoted = false; }
        else { if (c === "\n" || (c === "\r" && text[i + 1] !== "\n")) line++; field += c; }
      } else if (c === '"') { quoted = true; open = true; }
      else if (c === ",") { rec.push(field); field = ""; open = true; }
      else if (c === "\r" || c === "\n") { if (c === "\r" && text[i + 1] === "\n") i++; end(); line++; }
      else { field += c; open = true; }
    }
    if (open || field || rec.length) end();
    return out;
  }
  function loadSourceFile(file, name) {
    if (!file) return;
    const run = state.run, expected = ((run.audit_trail || {}).inputs || {})[name];
    const pending = { name, status: "reading" };
    state.srcFile = pending;
    const current = () => state.run === run && state.srcFile === pending;
    const done = (patch) => {
      if (!current()) return;
      state.srcFile = Object.assign({ name }, patch);
      render();
    };
    if (file.size > 50 * 1024 * 1024) { done({ status: "large" }); return; }
    render();
    const r = new FileReader();
    r.onerror = () => done({ status: "read" });
    r.onload = async () => {
      if (!expected) { done({ status: "nohash" }); return; }
      const got = await sha256(r.result).catch(() => null);
      if (!current()) return;
      if (!got) { done({ status: "nocrypto" }); return; }
      if (got !== expected) { done({ status: "mismatch", got }); return; }
      let text;
      try { text = new TextDecoder("utf-8", { fatal: true }).decode(r.result); } catch (e) { done({ status: "text", got }); return; }
      done({ status: "match", got, records: csvRecords(text) });
    };
    r.readAsArrayBuffer(file);
  }
  function viewSource() {
    const run = state.run, file = state.detail, trail = run.audit_trail || {};
    const line = /^\d{1,7}$/.test(state.srcLine) ? Number(state.srcLine) : null, key = state.srcKey;
    const out = head(t().views.source, t().srcLead, backFrom());
    if (!citedFiles(run).has(file) || !line) { out.push(el("p", { class: "alert", role: "status" }, t().srcUnknown)); return out; }
    const contractName = `${file.replace(/\.csv$/, "")}.contract.json`, recorded = (trail.inputs || {})[file];
    const cite = el("dl", { class: "card-b spec" },
      el("dt", null, t().file), el("dd", { class: "mono" }, file), el("dt", null, t().srcLine), el("dd", { class: "mono" }, String(line)),
      ...(key ? [el("dt", null, t().srcKey), el("dd", { class: "mono" }, key)] : []),
      el("dt", null, t().contract), el("dd", { class: "mono" }, (trail.contracts || {})[contractName] ? contractName : "—"),
      el("dt", null, t().srcRecorded), el("dd", { class: "hash" }, recorded || "—"));
    const citing = run.findings.filter((f) => ((f.evidence || {}).sources || []).some((s0) => s0.file === file && s0.line === line));
    const anoms = run.data_checks.anomalies.map((a, i) => [a, i]).filter(([a]) => a.file === file && a.row === line);
    const here = `source/${file}`;
    // The row: only from a copy whose SHA-256 is the engine's, and only if the cited key is on that line.
    const input = el("input", { type: "file", accept: ".csv,text/csv,text/plain", "aria-label": t().srcLoad(file), "data-fk": "srcfile" });
    input.addEventListener("change", (e) => { const f = e.target.files[0]; e.target.value = ""; loadSourceFile(f, file); });
    const body = el("div", { class: "card-b stack" }, el("div", { class: "head-a" }, el("label", { class: "btn sm file" }, el("span", null, t().srcLoad(file)), input)));
    const sf = state.srcFile && state.srcFile.name === file ? state.srcFile : null;
    const msg = { read: t().evidenceReadError, large: t().srcTooLarge, nohash: t().srcNoHash, nocrypto: t().srcNoCrypto, mismatch: t().srcMismatch, text: t().srcNotText };
    if (!sf) body.append(el("p", { class: "note" }, t().srcNotLoaded));
    else if (sf.status === "reading") body.append(el("p", { role: "status" }, t().evidenceReading));
    else if (sf.status !== "match") body.append(el("p", { class: "alert", role: "alert" }, msg[sf.status]));
    else {
      const header = sf.records[0] ? sf.records[0].cells : [], rec = sf.records.find((x) => x.line === line);
      body.append(el("span", { class: "tag fill ok" }, t().srcMatch));
      if (!rec) body.append(el("p", { class: "alert", role: "alert" }, t().srcNoLine(line)));
      else if (key && !rec.cells.includes(key)) body.append(el("p", { class: "alert", role: "alert" }, t().srcKeyMissing(key)));
      else body.append(el("dl", { class: "spec row-content" }, ...rec.cells.flatMap((v, i) => [el("dt", { class: "mono" }, header[i] ?? `#${i + 1}`), el("dd", { class: "mono wrapv" }, v)])));
    }
    const anomTb = el("tbody");
    for (const [a, i] of anoms) anomTb.append(goRow(() => setView("data", { detail: `a${i}` }), el("td", { class: "mono" }, a.column ?? "—"), el("td", null, a.expected)));
    out.push(el("div", { class: "grid" },
      card(t().srcCite, null, cite, "c-6"),
      card(t().srcRowT, t().srcRowS, body, "c-6"),
      citing.length ? card(t().srcCitedBy, null, findingsTable(citing, here), "c-12") : null,
      anoms.length ? card(t().srcAnoms, null, table(el("thead", null, el("tr", null, el("th", null, t().column), el("th", null, t().expected))), anomTb), "c-12") : null,
      !citing.length && !anoms.length ? card(t().srcCitedBy, null, el("p", { class: "card-b note" }, t().srcNone), "c-12") : null));
    return out;
  }

  // ------------------------------------------------------------------ UI-37 report preview: read-only, printable, never a combined total
  function viewReport() {
    const run = state.run, s = run.summary, d = run.data_checks;
    const out = head(t().views.report, t().rptLead, button(t().rptPrint, "primary", () => window.print()));
    const tile = (l, v, x) => el("div", { class: "tile" }, el("p", { class: "l" }, l), el("p", { class: "v" }, v), x ? el("p", { class: "x" }, x) : null);
    out.push(el("div", { class: "tiles wide rv" },
      tile(t().rptAsOf, date(run.as_of_date), t().identity[state.source] || ""),
      tile(t().statFindings, nf(run.findings.length), run.findings.length ? sevSplit(run.findings, true) : null),
      tile(t().rptChecks, `${d.files_passed} / ${d.files_checked}`, run.status === "ok" ? null : t().dataBlocked(d.anomalies.length))));
    if (run.status !== "ok") { out.push(notRun()); return out; }
    const all = BigInt(run.findings.length), ex = el("tbody");
    for (const [e] of EXPOSURES) {
      const n = run.findings.filter((f) => f.exposure === e).length, share = shareOf(BigInt(n), all);
      ex.append(el("tr", null, el("td", null, el("span", { class: "t" }, exposureName(e)), el("span", { class: "sm" }, t().findingsN(n))),
        el("td", null, ticks(share)), el("td", { class: "num" }, `${money(share)} %`),
        el("td", { class: "num" }, amount(aggregateText(s.at_risk_eur_by_exposure[e]), "EUR"))));
    }
    const rb = el("tbody");
    for (const r of RULES) {
      const n = (s.by_rule || {})[r] || 0, multi = RULE_SPEC[r].exposures.length > 1;
      rb.append(el("tr", null, el("td", null, el("span", { class: "t" }, `${ruleCode(r)} · ${ruleName(r)}`), el("span", { class: "sm" }, ownerLabel(RULE_SPEC[r].owner))),
        el("td", { class: "num" }, String(n)),
        el("td", { class: "num" }, !n ? "—" : multi ? el("span", { class: "sm" }, t().ctlMultiS) : amount(aggregateText(s.at_risk_eur_by_rule[r]), "EUR"))));
    }
    out.push(el("div", { class: "grid" },
      card(t().exposureT, t().expByCcyS ? null : null, table(el("thead", null, el("tr", null, el("th", null, t().exposure), el("th", null, t().expShare),
        el("th", { class: "num" }, "%"), el("th", { class: "num" }, t().atRiskEur))), ex), "c-12", el("span", { class: "tag warn" }, t().expNoTotal)),
      card(t().rptByRule, null, table(el("thead", null, el("tr", null, el("th", null, t().rule), el("th", { class: "num" }, t().count), el("th", { class: "num" }, t().atRiskEur))), rb), "c-12"),
      card(t().limits, null, el("ul", { class: "card-b plain limits" }, ...(run.known_limits || []).map((l) =>
        el("li", null, el("span", null, state.lang === "fr" && t().limitText[l.id] ? t().limitText[l.id] : l.description || l.id)))), "c-12")));
    out.push(el("p", { class: "note" }, t().rptScope), el("p", { class: "note" }, disclaimerText(run)));
    return out;
  }

  // ------------------------------------------------------------------ routing: every screen has an address, back returns
  const VIEWS = { overview: viewOverview, exposure: viewExposure, exceptions: viewExceptions, queue: viewQueue, controls: viewControls,
    data: viewData, integrity: viewIntegrity, report: viewReport, source: viewSource, audit: viewAudit, benchmark: viewBenchmark };
  const GROUP = { overview: "navMonitor", exposure: "navMonitor", exceptions: "navMonitor", queue: "navMonitor", controls: "navControls",
    data: "navControls", integrity: "navProof", report: "navProof", source: "navProof", audit: "navProof", benchmark: "navProof" };
  // Only demo citations may be linked. Browser history must never store an imported record key.
  const initialLang = () => new URLSearchParams(location.search).get("lang") === "fr" ? "fr" : "en";
  function routeFromHash() {
    const m = /^#\/(\w+)(?:\/([\w.-]+))?(?:\?(.*))?$/.exec(location.hash || "");
    if (!m || !Object.hasOwn(VIEWS, m[1])) return { view: "overview", detail: "" };
    const q = new URLSearchParams(m[3] || ""), f = blank();
    for (const k of Object.keys(f)) f[k] = q.get(k) || "";
    const lang = q.get("lang");
    return { ...(lang === "fr" || lang === "en" ? { lang } : {}), view: m[1], detail: m[2] || "", filters: f, sel: q.get("sel") || null, from: q.get("from") || "", dataFile: q.get("file") || "", q: "", srcLine: q.get("line") || "", srcKey: q.get("key") || "" };
  }
  function hashOf() {
    if (state.source === "local") return "#/overview?lang=" + state.lang;
    const q = new URLSearchParams();
    if (state.lang !== initialLang()) q.set("lang", state.lang);
    if (state.view === "exceptions") {
      for (const [k, v] of Object.entries(state.filters)) if (v) q.set(k, v);
      if (state.sel) q.set("sel", state.sel);
      if (state.from) q.set("from", state.from);
    }
    if (state.view === "data" && state.dataFile) q.set("file", state.dataFile);
    if (state.view === "source") { if (state.srcLine) q.set("line", state.srcLine); if (state.srcKey) q.set("key", state.srcKey); if (state.from) q.set("from", state.from); }
    const detail = ["controls", "exposure", "data", "source", "benchmark"].includes(state.view) && state.detail ? `/${state.detail}` : "";
    return `#/${state.view}${detail}${q.toString() ? "?" + q : ""}`;
  }
  function syncHash(push) {
    const h = hashOf();
    if (h === location.hash) return;
    if (push) history.pushState(null, "", h); else history.replaceState(null, "", h);
  }

  // ------------------------------------------------------------------ wiring
  const hideTip = () => { const tip = document.getElementById("tip"); if (tip) tip.hidden = true; };
  function setView(v, extra) {
    const from = VIEW_ORDER.indexOf(state.view), to = VIEW_ORDER.indexOf(v);
    state.arrival = to === from ? null : to > from ? "down" : "up";
    if (v !== state.view) Object.assign(state, { detail: "", dataFile: "", from: v === "exceptions" ? state.from : "", srcLine: "", srcKey: "" });
    Object.assign(state, extra || {});
    state.view = v;
    if (state.run) syncHash(true);
    render();
    window.scrollTo({ top: 0 });
    document.getElementById("main").focus({ preventScroll: true });
  }
  window.addEventListener("popstate", () => { Object.assign(state, routeFromHash(), { arrival: null }); render(); });
  document.addEventListener("DOMContentLoaded", () => {
    Object.assign(state, { lang: initialLang() }, routeFromHash());
    for (const b of document.querySelectorAll("[data-view]")) b.addEventListener("click", () => setView(b.dataset.view, { detail: "", from: "", dataFile: "" }));
    for (const b of document.querySelectorAll("[data-lang]")) b.addEventListener("click", () => { state.lang = b.dataset.lang; render(); });
    let resizeTimer = 0;
    window.addEventListener("resize", () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(markScrollRegions, 150); });
    document.getElementById("file-input").addEventListener("change", (e) => { const f = e.target.files[0]; e.target.value = ""; if (f) loadFile(f); });
    document.getElementById("demo-btn").addEventListener("click", () => { state.arrival = "first"; openDemo(); });
    document.getElementById("purge-btn").addEventListener("click", purge);
    document.getElementById("attn").addEventListener("click", () => { state.view = "exceptions"; state.arrival = "down"; openFinding([...state.run.findings].sort(byEur)[0]); });
    render();
    openDemo(); // demo by default, and for ?sample
  });
})();
