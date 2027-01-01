"use strict";
/* The page of the installed application (docs/local-app.md). Text from files is only ever written as text. */
(() => {
  const PAGE = 100;
  const $ = (id) => document.getElementById(id);
  const SCREENS = { "a-traiter": "À traiter", constats: "Constats", tableaux: "Vos tableaux", reglages: "Réglages" };
  let key = "", view = { etape: "vide", version: 0 }, timer = 0, stopped = false, dirty = false;
  let filter = { cause: "", text: "", shown: PAGE, at: 0 };

  function el(tag, props, ...children) {
    const node = document.createElement(tag);
    for (const [name, value] of Object.entries(props || {})) {
      if (value === undefined || value === null || value === false) continue;
      if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
      else if (name === "class") node.className = value;
      else node.setAttribute(name, value === true ? "" : value);
    }
    for (const child of children.flat(Infinity)) if (child !== null && child !== undefined && child !== false) node.append(child);
    return node;
  }
  const figure = (text) => String(text).replace(/ /g, "\u00a0");
  const n = (count) => figure(String(count).replace(/\B(?=(\d{3})+(?!\d))/g, " "));
  const many = (count, one, several) => `${n(count)} ${count > 1 ? several : one}`;
  const day = (iso) => iso.split("-").reverse().join("/");

  // ---- Talking to the program
  async function call(path, body) {
    const options = { headers: { "X-Gate-Cle": key }, cache: "no-store" };
    if (body) Object.assign(options, { method: "POST", body: JSON.stringify(body) });
    let answer;
    try { answer = await fetch(path, options); } catch { stop("Gate est arrêté. Ouvrez-le de nouveau avec son icône."); throw new Error("stopped"); }
    if (answer.status === 401) { stop("Cette page n'est plus reliée à Gate. Ouvrez-le avec son icône."); throw new Error("key"); }
    return answer;
  }
  async function ask(path, body = {}) {
    say("");
    const answer = await call(path, body);
    const found = await answer.json();
    if (!answer.ok) { say(found.erreur); return false; }
    await listen();
    return true;
  }
  const act = (path, body) => ask(path, body).catch(() => false);
  function say(text) {
    const first = text.charAt(0).toUpperCase() + text.slice(1);
    $("alert").textContent = text && !/[.!?]$/.test(text) ? first + "." : first;
    $("alert").hidden = !text;
  }
  function stop(text) {
    stopped = true;
    clearTimeout(timer);
    view = { etape: "arret", version: 0 };
    draw();
    $("main").replaceChildren(el("section", { class: "empty" }, el("h2", {}, "Gate est fermé"), el("p", {}, text)));
  }
  async function listen() {
    clearTimeout(timer);
    if (stopped) return;
    const found = await (await call(`/api/etat?vu=${view.version}`)).json();
    const changed = found.version !== view.version;
    const busy = found.occupe;
    if (changed) {
      const other = (found.dossier || {}).chemin !== (view.dossier || {}).chemin;
      const stage = found.etape !== view.etape;
      view = found;
      if (other) filter = { cause: "", text: "", shown: PAGE, at: 0 };
      if (stage || other) dirty = false;
      if (stage && !busy) say("");
      // A form being filled in is not taken from under the person's hands.
      if (!dirty && !busy) draw();
    }
    live(busy);
    timer = setTimeout(() => listen().catch(() => {}), busy ? 400 : 2500);
  }
  function live(busy) {
    const text = busy ? "Lecture en cours…" : ["resultat", "bloque"].includes(view.etape) ? "Gate suit ce dossier" : "";
    if ($("live").textContent !== text) $("live").textContent = text;
  }

  // ---- Moving around
  const route = () => {
    const [screen, item] = location.hash.slice(1).split("/");
    return { screen: screen in SCREENS ? screen : "a-traiter", item };
  };
  function go(screen) {
    dirty = false;
    if (location.hash === `#${screen}`) { draw(); focus(); } else location.hash = screen;
  }
  function focus() { $("main").focus({ preventScroll: true }); window.scrollTo(0, 0); }
  window.addEventListener("hashchange", () => { if (!stopped) { dirty = false; say(""); draw(); focus(); } });

  function button(text, onclick, kind = "") { return el("button", { type: "button", class: `btn ${kind}`.trim(), onclick }, text); }
  function head(title, lead, ...actions) {
    return el("div", { class: "head" }, el("div", {}, el("h2", {}, title), lead && el("p", { class: "lead" }, lead)),
      actions.length ? el("div", { class: "head-a" }, actions) : null);
  }
  function card(title, sub, ...body) {
    return el("section", { class: "card" }, el("div", { class: "card-h" }, el("div", {}, el("h3", { class: "card-t" }, title),
      sub && el("p", { class: "card-s" }, sub))), el("div", { class: "card-b" }, body));
  }
  function closer(title, state, todo, ...body) {
    return el("details", { class: "closer" }, el("summary", {}, el("span", { class: todo ? "k todo" : "k" }, state), title), body);
  }

  function draw() {
    const open = ["resultat", "bloque", "tableaux"].includes(view.etape);
    const { screen } = route();
    const now = view.etape === "tableaux" && screen !== "reglages" ? "tableaux" : screen;
    side(open, now);
    const pages = { "a-traiter": todo, constats: register, tableaux: columns, reglages: settings };
    const page = open ? pages[now]() : view.etape === "erreur" ? trouble() : view.etape === "arret" ? [] : welcome();
    $("main").replaceChildren(...[page].flat(Infinity).filter(Boolean));
    $("crumbs").replaceChildren(open ? el("b", {}, SCREENS[now]) : "");
    document.title = open ? `${SCREENS[now]} · Gate` : "Gate";
  }
  function side(open, now) {
    const place = view.dossier;
    $("run").hidden = !place;
    if (place) $("run").replaceChildren(el("span", { class: "run-t" }, place.exemple ? "Entreprise inventée" : place.nom),
      el("span", { class: place.exemple ? "run-s" : "run-s real" }, place.exemple ? "Exemple, données fictives" : `Contrôle au ${day(view.date)}`));
    $("nav").hidden = !open;
    const total = (view.causes || []).reduce((sum, c) => sum + c.au_dessus, 0);
    $("nav").replaceChildren(el("div", { class: "nav-group" }, Object.entries(SCREENS).filter(([name]) => view.etape !== "tableaux" || name === "tableaux" || name === "reglages").map(([name, text]) =>
      el("button", { type: "button", class: "nav-item", "aria-current": name === now ? "page" : null, onclick: () => go(name) }, text,
        name === "constats" && view.causes ? el("span", { class: "count" }, n(total)) : null))));
    $("foot").replaceChildren(...[
      open && button("Relire maintenant", () => act("/api/relire")),
      (open || view.etape === "erreur") && button("Changer de dossier", () => act("/api/fermer"), "ghost"),
      view.etape !== "arret" && button("Quitter Gate", quit, "ghost"),
    ].filter(Boolean));
  }
  async function quit() {
    try { await call("/api/quitter", {}); } catch { return; }
    stop("Vous pouvez fermer cet onglet. Vos fichiers n'ont pas été modifiés.");
  }

  // ---- Before a result
  function welcome() {
    const path = el("input", { class: "field", id: "chemin", type: "text", autocomplete: "off", spellcheck: "false" });
    const needs = [["Contrats", "numéro, client, quand facturer, date, montant hors taxes, devise"],
      ["Factures", "numéro, date, client, contrat, montant hors taxes, TVA, devise, échéance"],
      ["Paiements", "date, libellé, client, somme reçue, devise, mode"]];
    return el("div", { class: "welcome" },
      head("Choisissez votre dossier", "Mettez-y vos contrats, vos factures et vos paiements, en Excel ou en CSV. Gate les lit sur place. Rien n'est copié, modifié ou envoyé.",
        button("Choisir le dossier", choose, "primary"), button("Voir l'exemple inventé", () => act("/api/exemple"))),
      (view.recents || []).length ? card("Dossiers déjà ouverts", null, el("div", { class: "recent" }, view.recents.slice().reverse().map((folder) =>
        button(folder, () => act("/api/dossier", { chemin: folder }))))) : null,
      card("Ce que Gate cherche", "Le nom des fichiers et des colonnes est libre. Gate vous montre ce qu'il a compris avant de commencer.",
        el("dl", { class: "spec" }, needs.map(([name, text]) => [el("dt", {}, name), el("dd", {}, text)]))),
      el("details", { class: "closer" }, el("summary", {}, "La fenêtre de choix ne s'ouvre pas ?"), el("div", { class: "card-b" },
        el("label", { for: "chemin" }, "Collez le chemin du dossier"),
        el("div", { class: "paste" }, path, button("Ouvrir ce dossier", () => act("/api/dossier", { chemin: path.value }))))));
  }
  async function choose(event) {
    const pressed = event.currentTarget;
    pressed.disabled = true;
    await act("/api/choisir");
    pressed.disabled = false;
  }
  function trouble() {
    return [head("Gate ne peut pas lire ce dossier", view.message, button("Réessayer", () => act("/api/relire"), "primary"))];
  }
  function fixes(list, count) {
    return [el("ul", { class: "fix" }, list.map((p) => el("li", {}, p.texte.charAt(0).toUpperCase() + p.texte.slice(1),
      el("span", { class: "w" }, [" ", p.place, p.ligne ? `ligne ${n(p.ligne)}` : "", p.colonne ? `colonne « ${p.colonne} »` : ""].filter(Boolean).join(" · ").replace(/^ · /, " "))))),
      count > list.length ? el("p", { class: "note" }, `Et ${n(count - list.length)} autres.`) : null];
  }

  // ---- What to do, by cause
  function partial() {
    if (!view.partiel && view.etape !== "bloque") return null;
    if (view.etape === "bloque") return card("À corriger avant tout contrôle", view.pourquoi || "Rien n'a été contrôlé.", fixes(view.a_corriger, view.nombre_a_corriger));
    const p = view.partiel;
    return card(`Contrôle partiel : ${many(view.nombre_a_corriger, "point à corriger", "points à corriger")}`,
      "Ces lignes sont mises de côté. Gate ne dit rien de faux à cause d'elles, mais il en dit moins.",
      fixes(view.a_corriger, view.nombre_a_corriger),
      el("dl", { class: "spec" },
        p.out.length ? [el("dt", {}, "Clients sortis du contrôle"), el("dd", {}, p.out.map((name) => p.unknown.includes(name) ? `${name} (absent de vos contrats : vérifiez l'orthographe)` : name).join(", "))] : null,
        p.everyone ? [el("dt", {}, "Relances suspendues"), el("dd", {}, "Tous les clients : un paiement à corriger peut venir de n'importe lequel.")]
          : p.suspended.length ? [el("dt", {}, "Relances suspendues"), el("dd", {}, p.suspended.join(", "))] : null,
        [el("dt", {}, "Lignes utilisées"), el("dd", {}, p.used.map(([place, [used, all]]) => `${place} : ${n(used)} sur ${n(all)}`).join(" · "))]));
  }
  function sums(list) {
    if (!list.length) return el("span", { class: "sum none" }, "Rien");
    return list.map((text) => { const at = text.lastIndexOf(" "); return el("span", { class: "sum" }, figure(text.slice(0, at)), el("small", {}, text.slice(at + 1))); });
  }
  function todo() {
    if (view.etape === "bloque") return [head("Rien n'est contrôlé pour l'instant", "Corrigez vos fichiers et enregistrez-les : Gate recommence tout seul."), partial()];
    const kept = view.causes.filter((c) => c.au_dessus);
    const total = kept.reduce((sum, c) => sum + c.au_dessus, 0);
    const families = [...new Set(view.causes.map((c) => c.famille))];
    const news = [view.nouveaux ? many(view.nouveaux, "nouveau", "nouveaux") : "", view.partis ? many(view.partis, "disparu", "disparus") : ""].filter(Boolean).join(" et ");
    return [
      head(total ? many(total, "point à traiter", "points à traiter") : "Rien à signaler",
        `${n(view.verifies.facturation)} montants à facturer et ${n(view.verifies.paiements)} factures vérifiés au ${day(view.date)}.` + (news ? ` Depuis la lecture précédente : ${news}.` : ""),
        button("Enregistrer la liste", save)),
      partial(),
      kept.length ? el("section", { class: "decide" },
        el("div", {}, el("p", { class: "lbl" }, el("span", { class: "sig", "aria-hidden": "true" }), "À regarder d'abord"),
          el("h3", {}, lead(kept))),
        el("div", { class: "items" }, kept.slice(0, 4).map((c) => el("button", { type: "button", class: "item", onclick: () => openCause(c) },
          el("span", {}, el("b", {}, c.cause), el("small", {}, `${many(c.au_dessus, "point", "points")}${c.totaux.length ? " · " + c.totaux.map(figure).join(" · ") : ""}`)),
          el("span", { class: "go" }, "Ouvrir"))))) : null,
      el("div", { class: "stats" }, view.chiffres.map((f) => el("div", { class: "stat" }, el("span", { class: "l" }, f.titre),
        el("div", { class: "sums" }, sums(f.totaux)), el("span", { class: "x" }, f.cle === "underbilled" ? "Hors taxes" : "Taxes comprises", ` · ${many(f.nombre, "point", "points")}`)))),
      families.map((family) => el("section", { class: "card" }, el("div", { class: "card-h" }, el("h3", { class: "card-t" }, family)),
        el("ul", { class: "causes" }, view.causes.filter((c) => c.famille === family).map(cause)))),
      el("div", { class: "closers" },
        view.repartitions.length ? closer("Répartitions proposées", "À confirmer", true, el("ul", {}, view.repartitions.map((r) =>
          el("li", {}, `${r.client} : ${r.parts.map(([invoice, amount]) => `${figure(amount)} sur ${invoice}`).join(" + ")}. Reste ${figure(r.reste)}. ${r.place}.`)))) : null,
        closer("Ce que Gate a lu et supposé", "À vérifier", true, el("ul", {}, view.notes.map((note) => el("li", {}, note))))),
      el("p", { class: "note" }, "La facturation est hors taxes et les paiements sont taxes comprises. Ne les additionnez pas."),
    ];
  }
  function lead(kept) {
    const bill = view.chiffres[0], chase = view.chiffres[1];
    if (bill.nombre) return `${many(bill.nombre, "montant prévu au contrat n'est pas", "montants prévus aux contrats ne sont pas")} facturé${bill.nombre > 1 ? "s" : ""} en entier.`;
    if (chase.nombre) return `${many(chase.nombre, "facture en retard peut être relancée", "factures en retard peuvent être relancées")}.`;
    return `${kept[0].cause}.`;
  }
  function cause(c) {
    const small = c.sous_seuil;
    return el("li", {}, el("button", { type: "button", class: "cause", onclick: () => openCause(c), disabled: !c.au_dessus },
      el("span", {}, el("b", {}, `${c.cause} `), el("span", { class: "tag" }, n(c.nombre)), c.geste ? el("span", { class: "do" }, el("br"), c.geste) : null),
      el("span", { class: "amts" }, c.totaux.length ? c.totaux.map((t) => el("span", {}, figure(t))) : el("span", {}, "Sans montant")),
      small.nombre ? el("span", { class: "under" }, `Dont ${n(small.nombre)} sous votre seuil : ${small.totaux.map(figure).join(" · ")}`) : null));
  }
  function openCause(c) { filter = { cause: c.cle, text: "", shown: PAGE, at: 0 }; go("constats"); }
  async function save() {
    let answer;
    try { answer = await call("/api/liste.csv"); } catch { return; }
    if (!answer.ok) { say((await answer.json()).erreur); return; }
    const link = el("a", { href: URL.createObjectURL(await answer.blob()), download: `gate-${view.date}.csv` });
    link.click();
    URL.revokeObjectURL(link.href);
  }

  // ---- One finding at a time
  function register() {
    if (view.etape === "bloque") return todo();
    const needle = filter.text.trim().toLocaleLowerCase("fr");
    const rows = view.causes.filter((c) => !filter.cause || c.cle === filter.cause).flatMap((c) => c.lignes.map((line) => ({ c, line })))
      .filter(({ line }) => !needle || `${line.titre} ${line.client} ${line.montant || ""}`.toLocaleLowerCase("fr").includes(needle));
    const cut = view.causes.filter((c) => (!filter.cause || c.cle === filter.cause) && c.au_dessus > c.lignes.length);
    filter.at = Math.min(filter.at, Math.max(rows.length - 1, 0));
    const list = el("div", { class: "list" });
    const detail = el("section", { class: "card reg-d", "aria-label": "Constat", tabindex: "0" });
    const open = (at, focusIt) => {
      filter.at = at;
      list.querySelectorAll(".ri").forEach((node, i) => { node.setAttribute("aria-current", String(i === at)); });
      detail.replaceChildren(...(rows[at] ? one(rows[at]) : [el("div", { class: "det-h" }, el("p", { class: "lead" }, "Aucun constat avec ce filtre."))]));
      if (focusIt) list.querySelectorAll(".ri")[at]?.focus();
    };
    const fill = () => {
      list.replaceChildren(...rows.slice(0, filter.shown).map(({ c, line }, at) => el("button", { type: "button", class: `ri ${c.ton}`, onclick: () => open(at),
        onkeydown: (event) => {
          const next = { ArrowDown: at + 1, ArrowUp: at - 1 }[event.key];
          if (next !== undefined && next >= 0 && next < Math.min(rows.length, filter.shown)) { event.preventDefault(); open(next, true); }
        } },
        el("span", { class: "ri-h" }, el("b", {}, line.client), el("span", { class: "amt" }, line.montant ? figure(line.montant) : "Sans montant")),
        el("span", { class: "s" }, line.titre), el("span", { class: "s" }, c.cause), line.nouveau ? el("span", { class: "tags" }, el("span", { class: "tag fresh" }, "Nouveau")) : null)),
        rows.length > filter.shown ? el("div", { class: "more" }, `${n(filter.shown)} sur ${n(rows.length)}`, button("Voir la suite", () => { filter.shown += PAGE; fill(); open(filter.at); }, "sm")) : "");
    };
    fill();
    open(filter.at);
    const pick = el("select", { class: "field", id: "cause", onchange: (e) => { filter = { ...filter, cause: e.target.value, at: 0, shown: PAGE }; draw(); $("cause").focus(); } },
      el("option", { value: "" }, "Toutes les causes"), view.causes.filter((c) => c.au_dessus).map((c) => el("option", { value: c.cle, selected: c.cle === filter.cause }, `${c.cause} (${n(c.au_dessus)})`)));
    const search = el("input", { type: "search", id: "recherche", value: filter.text, placeholder: "FAC-028, nom…", oninput: (e) => {
      filter = { ...filter, text: e.target.value, at: 0, shown: PAGE };
      const at = e.target.selectionStart; draw(); $("recherche").focus(); $("recherche").setSelectionRange(at, at);
    } });
    return [head("Constats", "Le plus gros montant d'abord, dans chaque cause.", button("Enregistrer la liste", save)),
      el("div", { class: "reg" }, el("section", { class: "card reg-l", "aria-label": "Liste des constats" },
        el("label", { class: "sr-only", for: "recherche" }, "Chercher un client, une facture ou un montant"), el("div", { class: "search" }, search),
        el("div", { class: "filters" }, el("label", { class: "sr-only", for: "cause" }, "Cause"), pick),
        el("p", { class: "reg-c" }, many(rows.length, "constat", "constats")), list,
        cut.length ? el("p", { class: "note" }, "Liste longue : seuls les 2 000 plus gros montants de chaque cause sont affichés. « Enregistrer la liste » les contient tous.") : null), detail)];
  }
  function one({ c, line }) {
    return [el("div", { class: "det-h" }, el("p", { class: "meta" }, c.famille, line.nouveau ? el("span", { class: "tag fresh" }, "Nouveau") : null),
      el("h3", {}, line.client), el("p", { class: "lead" }, line.titre)),
      el("div", { class: "tiles two" }, el("div", { class: "tile" }, el("p", { class: "l" }, "Montant à vérifier"), el("p", { class: c.ton === "High" ? "v crit" : "v" }, line.montant ? figure(line.montant) : "Sans montant")),
        el("div", { class: "tile" }, el("p", { class: "l" }, "Cause"), el("p", { class: "v" }, c.cause))),
      el("div", { class: "sec" }, el("h4", {}, "Ce qu'il faut faire"), el("p", {}, line.remarque || c.geste || c.cause)),
      el("div", { class: "sec" }, el("h4", {}, "Ce qui a été comparé"), el("dl", { class: "facts-l" }, line.faits.map(([name, value]) => [el("dt", {}, name), el("dd", {}, /\d [A-Z]{3}$/.test(value) ? figure(value) : value)]))),
      el("div", { class: "sec" }, el("h4", {}, "Où le vérifier"), el("ul", { class: "src" }, line.sources.map(([what, where]) => el("li", {}, figureIn(what), el("span", { class: "w" }, where)))))];
  }
  const figureIn = (text) => text.replace(/\d[\d ,]* [A-Z]{3}$/, figure);

  // ---- The columns
  function columns() {
    const ready = view.etape !== "tableaux";
    const picks = {}, currencies = [];
    const blocks = view.tableaux.map((t) => {
      if (!t.place) return card(t.titre, null, el("p", {}, `Aucun tableau ne ressemble à vos ${t.titre.toLowerCase()}. Ajoutez le fichier dans le dossier : Gate le verra.`));
      picks[t.role] = {};
      const rows = t.besoins.map((need) => {
        const id = `c-${t.role}-${need.colonne}`.replace(/\W/g, "-");
        const example = el("span", { class: "ex" });
        const pick = el("select", { class: "field", id }, el("option", { value: "" }, need.obligatoire ? "À choisir" : "Aucune"),
          t.entetes.map((h) => el("option", { value: h.position, selected: t.choix[need.colonne] === h.position }, h.titre)),
          need.pour_tous.length ? el("optgroup", { label: "Pas de colonne : la même réponse partout" }, need.pour_tous.map(([value, text]) => el("option", { value, selected: t.choix[need.colonne] === value }, text))) : null);
        const hint = t.fcfa && need.colonne === "currency" ? "Vos lignes disent FCFA. Dites lequel : XAF (Afrique centrale) ou XOF (Afrique de l'Ouest)."
          : !need.obligatoire ? "" : need.pour_tous.length ? "Pas trouvée. Choisissez la colonne, ou une seule réponse pour toutes les lignes." : "Pas trouvée. Choisissez la colonne.";
        const proposal = t.proposes.includes(need.colonne) ? t.choix[need.colonne] : null;
        const row = el("div", { class: "need" }, el("label", { for: id }, need.libelle, need.obligatoire ? null : el("span", { class: "opt" }, "Facultatif")), pick, example);
        const show = () => {
          const found = t.entetes.find((h) => h.position === pick.value);
          example.textContent = found ? found.exemples.filter(Boolean).map((text) => text.replace(/^(\d{4})-(\d\d)-(\d\d)$/, "$3/$2/$1")).join("  |  ") || "(vide)" : pick.value ? "" : hint;
          if (proposal && pick.value === proposal) example.prepend(el("span", { class: "tag fresh" }, "Proposé"), " ");
          row.classList.toggle("miss", need.obligatoire && !pick.value);
          picks[t.role][need.colonne] = pick.value;
        };
        pick.addEventListener("change", () => {
          dirty = true;
          show();
          // One company mostly has one currency: the answer fills the tables that still wait for it.
          if (need.colonne === "currency" && pick.value.startsWith("=")) currencies.filter((c) => !c.pick.value).forEach((c) => { c.pick.value = pick.value; c.show(); });
          title();
        });
        if (need.colonne === "currency") currencies.push({ pick, show });
        show();
        return { row, open: (need.obligatoire && !pick.value) || Boolean(proposal) };
      });
      // What was asked or proposed stays in sight. What was recognised is one click away.
      const look = rows.filter((r) => r.open).map((r) => r.row), rest = rows.filter((r) => !r.open).map((r) => r.row);
      const sure = t.besoins.filter((need) => t.choix[need.colonne] && !t.proposes.includes(need.colonne)).length;
      return card(t.titre, t.place, look.length ? el("div", { class: "needs" }, look) : null,
        el("details", { class: "closer", open: ready }, el("summary", {}, el("span", { class: "k" }, "Reconnu"), `${many(sure, "colonne", "colonnes")}. Voir ou changer`),
          el("div", { class: "needs" }, rest)));
    });
    const usable = view.tableaux.some((t) => t.place);
    const confirm = () => act("/api/colonnes", { tableaux: picks }).then((done) => {
      if (!done) return;
      dirty = false;
      if (ready) go("a-traiter"); else draw();
    });
    const count = () => view.tableaux.filter((t) => !t.place).length + view.tableaux.reduce((sum, t) =>
      sum + (t.place ? t.besoins.filter((need) => need.obligatoire && !picks[t.role][need.colonne]).length : 0), 0);
    const missing = count();
    const named = new Set(view.tableaux.filter((t) => t.place && !t.reconnu).map((t) => t.titre.toLowerCase()));
    const shown = new Set(view.tableaux.map((t) => t.place));
    const refused = view.refus.filter((p) => !named.has(p.place) && !shown.has(p.place));  // the table below says it better
    const top = head(ready ? "Vos tableaux" : missing ? "Il manque une information" : "Gate a bien compris ?", ready ? "Les colonnes que vous avez confirmées. Vous pouvez en changer."
      : missing ? "Complétez ce qui est en rouge. Gate a trouvé le reste : jetez un œil à ce qui est marqué «\u00a0Proposé\u00a0». Une seule fois pour ce dossier."
      : "Gate a tout trouvé. Jetez un œil à ce qui est marqué «\u00a0Proposé\u00a0», puis lancez. Une seule fois pour ce dossier.",
    usable && !view.dossier.exemple ? button(ready ? "Enregistrer et relire" : "Lancer le contrôle", confirm, "primary") : null);
    const title = () => { if (!ready) top.querySelector("h2").textContent = count() ? "Il manque une information" : "Gate a bien compris ?"; };
    return [top,
    refused.length ? card("Ce qui bloque", null, fixes(refused, refused.length)) : null,
    view.dossier.exemple ? el("p", { class: "note" }, "L'exemple ne se modifie pas.") : null, blocks];
  }

  // ---- Settings
  function settings() {
    const r = view.reglages;
    const touch = () => { dirty = true; };
    const date = el("input", { class: "field", type: "date", id: "date", value: r.date, oninput: touch });
    const order = el("select", { class: "field", id: "ordre", onchange: touch }, [["", "Gate le trouve seul"], ["jma", "Jour / mois / année"], ["mja", "Mois / jour / année"]].map(([value, text]) =>
      el("option", { value, selected: value === r.ordre }, text)));
    const delay = el("input", { class: "field", type: "text", inputmode: "numeric", id: "delai", value: r.delai, oninput: touch });
    const limits = (r.devises.length ? r.devises : ["XAF"]).map((code) => [code, el("input", { class: "field", type: "text", inputmode: "decimal", id: `seuil-${code}`, value: r.seuils[code] || "", oninput: touch })]);
    const row = (id, label, hint, ...fields) => el("div", { class: "row" }, el("label", { for: id }, label), fields, el("p", { class: "hint" }, hint));
    const keep = () => act("/api/reglages", { date: date.value, ordre: order.value, delai: delay.value.trim(), seuils: Object.fromEntries(limits.map(([code, input]) => [code, input.value])) })
      .then((done) => { if (done) { dirty = false; go("a-traiter"); } });
    return [head("Réglages", "Ils ne valent que pour ce dossier.", button("Enregistrer", keep, "primary")),
      card("Seuil d'alerte", "Un écart plus petit sort des listes, jamais des totaux. Chaque cause dit combien d'écarts sont sous le seuil et ce qu'ils font ensemble.",
        el("div", { class: "form" }, limits.map(([code, input]) => el("div", { class: "money" }, el("label", { for: `seuil-${code}` }, code), input)),
          el("p", { class: "hint" }, "Laissez vide pour tout voir."))),
      card("Contrôle", null, el("div", { class: "form" },
        row("date", "Date du contrôle", "Vide : aujourd'hui. Une date plus ancienne sert à refaire une fin de mois.", date),
        row("delai", "Jours permis pour facturer", "Après l'échéance ou la livraison, avant que Gate le signale.", delay),
        row("ordre", "Dates écrites avec des barres", "Utile seulement si Gate demande ce qui vient en premier, le jour ou le mois.", order)))];
  }

  // ---- Start: the key is in the address once, then only in this tab
  const given = /^#cle=([\w-]+)$/.exec(location.hash);
  try {
    if (given) sessionStorage.setItem("gate", given[1]);
    key = sessionStorage.getItem("gate") || "";
  } catch { key = given ? given[1] : ""; }
  if (given) history.replaceState(null, "", "/");
  listen().catch(() => {});
})();
