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

  const state = { lang: "en", view: "overview", run: null, source: null, benchmarks: null,
    filters: { severity: "", rule: "", currency: "", owner: "" }, demoError: null, fileError: null };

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
    for (const [k, v] of Object.entries(attrs || {})) node.setAttribute(k, String(v));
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
  const pct = (v) => (v === null || v === undefined ? "—" : money(v) + " %");
  const num = (v) => Number(v); // bar geometry only: every displayed amount comes from run.json as text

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
      Object.assign(state, { run, source: "demo", benchmarks: { blind, sample }, demoError: null, fileError: null });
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
        filters: { severity: "", rule: "", currency: "", owner: "" } });
      render();
    };
    reader.readAsText(file);
  }
  function purge() {
    Object.assign(state, { run: null, source: null, benchmarks: null, demoError: null, fileError: null,
      filters: { severity: "", rule: "", currency: "", owner: "" } });
    document.getElementById("file-input").value = "";
    closeDrawer();
    render();
  }

  // ------------------------------------------------------------------ chrome
  function renderChrome() {
    document.documentElement.lang = state.lang;
    document.getElementById("subtitle").textContent = t().subtitle +
      (state.run ? ` · ${t().asOf} ${state.run.as_of_date}` : "");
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
  }

  function emptyState() {
    const box = el("section", { class: "empty" }, el("h2", null, t().emptyTitle), el("p", null, t().emptyBody));
    for (const msg of [state.demoError, state.fileError]) if (msg) box.append(el("p", { class: "status blocked", role: "alert" }, msg));
    return box;
  }

  function header(title, lead) {
    const run = state.run;
    const checks = run.data_checks || {};
    const ok = run.status === "ok";
    return [
      el("h2", null, title),
      el("p", { class: "lead" }, lead),
      el("p", { class: "status" + (ok ? "" : " blocked") },
        `${t().checks(checks.files_passed, checks.files_checked)} · ` +
        (ok ? `${run.summary ? run.summary.findings : 0} ${t().findings}` : t().blocked)),
      state.fileError ? el("p", { class: "status blocked", role: "alert" }, state.fileError) : null,
    ];
  }

  // ------------------------------------------------------------------ overview
  function pairRow(label, value, ccy, max, kind) {
    const w = max > 0 ? Math.max(0, Math.min(100, (num(value) / max) * 100)) : 0;
    const s = svg("svg", { viewBox: "0 0 100 10", preserveAspectRatio: "none", role: "img", "aria-label": `${label} ${money(value, ccy)}` });
    s.append(svg("rect", { x: 0, y: 0, width: w, height: 10, class: kind }));
    return el("div", { class: "row" }, el("span", { class: "label" }, label), s, el("span", { class: "val" }, money(value, ccy)));
  }
  function gapRow(gap, ccy, word) {
    return el("span", { class: "gapnote" }, `${money(gap, ccy)} ${word}`);
  }
  function bridge(title, k, ccy, main) {
    const max = Math.max(num(k.contracted_arr), num(k.billed_arr), 1);
    const maxDue = Math.max(num(k.billed_due_to_date), 1);
    const box = el("section", { class: "bridge" + (main ? " main" : "") },
      el("h3", null, title, el("span", null, ccy === "EUR" && main ? `${t().closing} ${state.run.as_of_date}` : "")));
    const p1 = el("div", { class: "pair", role: "group", "aria-label": t().signedBilled },
      pairRow(t().contracted, k.contracted_arr, ccy, max, "bar-a"), pairRow(t().billed, k.billed_arr, ccy, max, "bar-b"),
      gapRow(k.arr_gap, ccy, t().notBilled));
    box.append(el("p", { class: "muted" }, t().signedBilled), p1);
    if (k.net_collection_rate_pct === null) box.append(el("p", { class: "muted" }, t().nothingDue));
    else {
      box.append(el("p", { class: "muted" }, t().billedCollected), el("div", { class: "pair", role: "group", "aria-label": t().billedCollected },
        pairRow(t().billedDue, k.billed_due_to_date, ccy, maxDue, "bar-a"),
        pairRow(t().collected, k.collected_on_due_to_date, ccy, maxDue, "bar-b"),
        gapRow(k.collection_gap_to_date, ccy, `${t().notCollected} · ${t().rate} ${pct(k.net_collection_rate_pct)}`)));
    }
    return box;
  }
  function viewOverview() {
    const run = state.run;
    const out = header(t().views.overview, t().overviewLead);
    if (run.status !== "ok") return out.concat(anomalyTable(run.data_checks.anomalies));
    const k = run.kpis;
    out.push(el("div", { class: "bridges" }, bridge(t().consolidated, k.consolidated_eur, "EUR", true),
      ...CURRENCIES.map((c) => bridge(c, k.by_currency[c], c, false))));

    out.push(el("h3", null, t().kpis));
    const defs = run.kpi_definitions || {};
    const tbody = el("tbody");
    for (const key of KPI_ORDER) {
      const fmt = (block, ccy) => key === "net_collection_rate_pct" ? pct(block[key]) : money(block[key], ccy);
      tbody.append(el("tr", null,
        el("td", null, KPI_NAMES[state.lang][key], el("span", { class: "def" }, state.lang === "fr" ? KPI_DEFS_FR[key] : (defs[key] || ""))),
        ...CURRENCIES.map((c) => el("td", { class: "num" }, fmt(k.by_currency[c], c))),
        el("td", { class: "num" }, fmt(k.consolidated_eur, "EUR"))));
    }
    out.push(el("table", null, el("thead", null, el("tr", null, el("th", null, t().kpi), ...CURRENCIES.map((c) => el("th", { class: "num" }, c)),
      el("th", { class: "num" }, t().consolidated))), tbody));

    out.push(el("h3", null, t().byRule));
    const eurBy = {};  // bar geometry only; the amount shown is the engine's per-rule total
    for (const f of run.findings) eurBy[f.rule_id] = (eurBy[f.rule_id] || 0) + num(f.amount_at_risk_reporting_eur);
    const eurText = (run.summary && run.summary.at_risk_eur_by_rule) || {};
    const maxEur = Math.max(1, ...Object.values(eurBy));
    const rb = el("tbody");
    for (const r of RULES) {
      const n = (run.summary.by_rule || {})[r] || 0;
      const bar = svg("svg", { viewBox: "0 0 100 6", preserveAspectRatio: "none", "aria-hidden": "true" });
      bar.append(svg("rect", { x: 0, y: 0, width: ((eurBy[r] || 0) / maxEur) * 100, height: 6 }));
      rb.append(el("tr", { class: "clickable", tabindex: 0, on: { click: () => goFiltered(r), keydown: (e) => { if (e.key === "Enter") goFiltered(r); } } },
        el("td", null, `${ruleCode(r)} · ${ruleName(r)}`, el("div", { class: "rulebar" }, bar)),
        el("td", { class: "num" }, n),
        el("td", { class: "num" }, money(eurText[r] || "0.00", "EUR"))));
    }
    out.push(el("table", null, el("thead", null, el("tr", null, el("th", null, t().rule), el("th", { class: "num" }, t().count),
      el("th", { class: "num" }, t().atRiskEur))), rb));
    out.push(el("p", { class: "note" }, (run.disclaimer || {})[state.lang] || ""));
    return out;
  }
  function goFiltered(rule) {
    state.filters = { severity: "", rule, currency: "", owner: "" };
    setView("exceptions");
  }
  function anomalyTable(list) {
    const tb = el("tbody");
    for (const a of list || []) tb.append(el("tr", null, el("td", null, a.file), el("td", { class: "num" }, a.row ?? "—"),
      el("td", null, a.column ?? "—"), el("td", null, a.value ?? "—"), el("td", null, a.expected)));
    return [el("h3", null, t().anomalies), el("table", null, el("thead", null, el("tr", null, ...[t().file, t().row, t().column, t().value, t().expected].map((h) => el("th", null, h)))), tb)];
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
      && (!f.currency || x.currency === f.currency) && (!f.owner || x.owner === f.owner));
    out.push(el("div", { class: "filters" },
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
        el("td", null, `${ruleCode(x.rule_id)} · ${ruleName(x.rule_id)}`),
        el("td", null, x.entity_id, x.deal_id && x.deal_id !== x.entity_id ? el("span", { class: "def" }, x.deal_id) : null),
        el("td", null, x.account_name ?? "—"),
        el("td", null, ownerLabel(x.owner)),
        el("td", { class: "num" }, money(x.amount_at_risk, x.currency), el("span", { class: "def" }, money(x.amount_at_risk_reporting_eur, "EUR")))));
    }
    out.push(el("table", null, el("thead", null, el("tr", null, ...[t().severity, t().rule, t().entity, t().account, t().owner].map((h) => el("th", null, h)),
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
    const meta = el("dl", null);
    const add = (k, v) => meta.append(el("dt", null, k), el("dd", null, v ?? "—"));
    add(t().rule, ruleName(x.rule_id));
    add(t().severity, sevLabel(x.severity));
    add(t().owner, ownerLabel(x.owner));
    add(t().deal, x.deal_id);
    add(t().account, x.account_name);
    add(t().accountExec, x.account_executive);
    add(t().amount, x.currency === "EUR" ? money(x.amount_at_risk, "EUR")
      : `${money(x.amount_at_risk, x.currency)} (${money(x.amount_at_risk_reporting_eur, "EUR")})`);
    body.append(meta, el("h3", null, t().action), el("p", { class: "action" }, action(x.recommended_action)));
    const cmp = el("dl", null);
    for (const [k, v] of Object.entries((x.evidence || {}).compared || {})) cmp.append(el("dt", null, k), el("dd", null, v === null ? "—" : String(v)));
    body.append(el("h3", null, t().evidence), cmp, el("h3", null, t().sources));
    const tb = el("tbody");
    for (const s of (x.evidence || {}).sources || []) tb.append(el("tr", null, el("td", null, s.file), el("td", null, s.key), el("td", { class: "num" }, s.line)));
    body.append(el("table", null, el("thead", null, el("tr", null, el("th", null, t().file), el("th", null, t().key), el("th", { class: "num" }, t().line))), tb));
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
      fact(t().amount, money(x.amount_at_risk, x.currency));
      if (x.rule_id === "R4_FAILED_PAYMENT_DUNNING") {
        fact(t().failure, c.last_failure_reason || "—");
        fact(t().daysPastDue, c.days_past_due);
        fact(t().outstanding, money(c.outstanding, x.currency));
        fact(t().attempts, c.attempt_count);
        fact(t().mrr, money(c.contracted_mrr, x.currency));
      } else {
        fact(t().situation, t().situations[c.situation] || c.situation);
        fact(t().invoiceTotal, money(c.invoice_total, x.currency));
        fact(t().settled, money(c.settled_cash, x.currency));
        fact(t().pending, money(c.pending_cash, x.currency));
        if (c.other_currency_movements) fact(t().converted, money(c.other_currency_cash_converted, x.currency));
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
    for (const [r, v] of Object.entries(s.per_rule)) tb.append(el("tr", null, el("td", null, `${ruleCode(r)} · ${ruleName(r)}`),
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
      el("table", null, el("thead", null, el("tr", null, el("th", null, t().perRule), el("th", { class: "num" }, t().found), el("th", { class: "num" }, t().falsePos))), tb));
  }
  function viewBenchmark() {
    const out = [el("h2", null, t().views.benchmark), el("p", { class: "lead" }, t().benchLead)];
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
      out.push(el("h3", null, t().thresholds), el("table", null, el("thead", null, el("tr", null, el("th", null, t().key2), el("th", { class: "num" }, t().value))), tb));
    }
    const trail = run.audit_trail || {};
    const tb = el("tbody");
    const row = (group, name, h) => tb.append(el("tr", null, el("td", null, group), el("td", null, name), el("td", { class: "hash" }, h || "—")));
    for (const [n, h] of Object.entries(trail.inputs || {})) row(t().inputs, n, h);
    for (const [n, h] of Object.entries(trail.contracts || {})) row(t().contracts, n, h);
    row(t().engineSrc, "engine/**/*.py", trail.engine_source);
    row(t().reportBody, "run.json", trail.report_body_sha256);
    out.push(el("h3", null, t().fingerprints), el("table", null, el("thead", null, el("tr", null, el("th", null, ""), el("th", null, t().file), el("th", null, "SHA-256"))), tb));
    if (trail.note) out.push(el("p", { class: "note" }, state.lang === "fr" ? t().trailNote : trail.note));
    out.push(el("h3", null, t().privacy), el("p", null, run.privacy && run.privacy.pii_redaction
      ? `${t().redacted} ${run.privacy.salt_fingerprint}).` : t().notRedacted));
    const lim = el("tbody");
    for (const l of run.known_limits || []) {
      const text = state.lang === "fr" && t().limits[l.id] ? t().limits[l.id] : l.description;
      lim.append(el("tr", null, el("td", null, l.id), el("td", null, text)));
    }
    out.push(el("h3", null, t().limits), el("table", null, lim), el("p", { class: "note" }, (run.disclaimer || {})[state.lang] || ""));
    return out;
  }

  // ------------------------------------------------------------------ wiring
  function setView(v) {
    state.view = v;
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
