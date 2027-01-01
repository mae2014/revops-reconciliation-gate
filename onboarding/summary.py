"""Write the results for the client: a one-page summary, the full register and the key table."""

from __future__ import annotations

import csv
from collections.abc import Iterable, Sequence
from datetime import date
from decimal import Decimal
from html import escape
from pathlib import Path
from typing import Any

from engine.audit import neutralize

from . import french
from .prepare import Prepared
from .reading import Problem

FIRST = 5
Findings = Sequence[tuple[dict[str, Any], Prepared]]  # with the part that knows the client's references
STYLE = """
:root{color-scheme:light dark;--bg:#fff;--ink:#1c1f24;--soft:#5b6270;--line:#dfe2e8;--mark:#a3260c}
@media (prefers-color-scheme:dark){:root{--bg:#16181c;--ink:#eceef2;--soft:#a9b0bd;--line:#343943;--mark:#ff9d85}}
body{margin:0 auto;max-width:46rem;padding:2rem 1rem 4rem;background:var(--bg);color:var(--ink);
font:1rem/1.55 system-ui,sans-serif}
h1{font-size:1.6rem;margin:0 0 .25rem}h2{font-size:1.15rem;margin:2.5rem 0 .75rem}
.soft{color:var(--soft)}ol{list-style:none;padding:0;margin:0}
ol li{border-top:1px solid var(--line);padding:1rem 0}
.top{display:flex;justify-content:space-between;gap:1rem;font-weight:600}
.amount{white-space:nowrap;font-variant-numeric:tabular-nums}.do{margin:.35rem 0}
.src{color:var(--soft);font-size:.9rem;overflow-wrap:anywhere}.high{color:var(--mark)}
table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.45rem 0;border-top:1px solid var(--line)}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}ul{padding-left:1.2rem}
"""


def euros(amount: str, currency: str = "EUR") -> str:
    """`1234.5` -> `1 234,50 €`, with spaces that never break a line."""
    text = f"{Decimal(amount):,.2f}".replace(",", "\u202f").replace(".", ",")
    return f"{text}\u00a0{'€' if currency == 'EUR' else currency}"


def _action(finding: dict[str, Any], prepared: Prepared) -> str:
    text = french.step(finding["recommended_action"])
    deal = finding["deal_id"]
    return text.replace(deal, prepared.client_key(deal)) if deal else text


def _sources(finding: dict[str, Any], prepared: Prepared) -> str:
    seen = (prepared.origin(s["file"], s["line"]) for s in finding["evidence"]["sources"])
    return ", ".join(f"{file} ligne {line}" for file, line in seen)


def _csv(path: Path, header: Iterable[str], rows: Iterable[Iterable[str | int]]) -> None:
    """A file a French spreadsheet opens as it is, where no text can run as a formula."""
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, delimiter=";", lineterminator="\r\n")
        writer.writerow(header)
        writer.writerows([neutralize(cell) for cell in row] for row in rows)


def write_problems(problems: list[Problem], path: Path) -> None:
    rows = ((p.file, p.line or "", p.column, p.value, p.text) for p in problems)
    _csv(path, ("fichier", "ligne", "colonne", "valeur", "a corriger"), rows)


def write_keys(prepared: Prepared, path: Path) -> None:
    rows = (
        (f"{part.name}/{new}" if part.name else new, old)
        for part in prepared.parts
        for kind in part.keys.values()
        for new, old in sorted(kind.items())
    )
    _csv(path, ("reference du rapport", "votre reference"), rows)


def write_register(found: Findings, path: Path) -> None:
    header = ("rang", "gravite", "probleme", "reference", "client", "montant", "devise", "montant_eur", "type")
    _csv(
        path,
        (*header, "responsable", "a_faire", "preuves"),
        (
            (
                rank,
                french.SEVERITIES[f["severity"]],
                french.RULES[f["rule_id"]],
                part.client_key(f["entity_id"]),
                f["account_name"] or "",
                f["amount_at_risk"].replace(".", ","),
                f["currency"],
                f["amount_at_risk_reporting_eur"].replace(".", ","),
                french.EXPOSURES[f["exposure"]],
                french.OWNERS[f["owner"]],
                _action(f, part),
                _sources(f, part),
            )
            for rank, (f, part) in enumerate(found, 1)
        ),
    )


def _item(finding: dict[str, Any], prepared: Prepared) -> str:
    who = " · ".join(x for x in (finding["account_name"], prepared.client_key(finding["entity_id"])) if x)
    mark = ' class="high"' if finding["severity"] == "High" else ""
    money = euros(finding["amount_at_risk"], finding["currency"])
    return (
        f'<li><div class="top"><span{mark}>{escape(french.RULES[finding["rule_id"]])}</span>'
        f'<span class="amount">{escape(money)}</span></div>'
        f"<div>{escape(who)}</div>"
        f'<p class="do">{escape(_action(finding, prepared))}</p>'
        f'<div class="src">Pour : {escape(french.OWNERS[finding["owner"]])}. '
        f"Preuve : {escape(_sources(finding, prepared))}</div></li>"
    )


def _listed(title: str, lines: list[str]) -> str:
    return f"<h2>{title}</h2><ul>{''.join(f'<li>{escape(x)}</li>' for x in lines)}</ul>" if lines else ""


def _left_out(doc: dict[str, Any]) -> list[str]:
    names = {
        "invoices_issued_after_as_of": "facture(s) émise(s) après cette date",
        "settlements_after_as_of": "paiement(s) reçu(s) après cette date",
        "deals_won_after_as_of": "affaire(s) signée(s) après cette date",
    }
    counts = doc["data_checks"]["point_in_time"]
    return [f"{counts[key]} {text}, laissée(s) de côté." for key, text in names.items() if counts[key]]


def write_page(doc: dict[str, Any], found: Findings, prepared: Prepared, as_of: date, path: Path) -> None:
    findings, totals = doc["findings"], doc["summary"]["at_risk_eur_by_exposure"]
    counts = {e: sum(f["exposure"] == e for f in findings) for e in french.EXPOSURES}
    rows = "".join(
        f'<tr><td>{label}</td><td class="n">{counts[e]}</td><td class="n">{escape(euros(totals[e]))}</td></tr>'
        for e, label in french.EXPOSURES.items()
        if counts[e]
    )
    first = "".join(_item(f, part) for f, part in found[:FIRST])
    if findings:
        shown = min(FIRST, len(findings))
        body = (
            f"<h2>{'À faire en premier' if shown > 1 else 'À faire'}</h2><ol>{first}</ol>"
            '<p class="soft">Classées par gravité, puis par montant. '
            f"{len(findings)} point(s) au total : la liste complète est dans constats.csv.</p>"
            '<h2>Par type</h2><table><tr><th>Type</th><th class="n">Points</th><th class="n">Montant</th></tr>'
            f'{rows}</table><p class="soft">Ces montants ne s\'additionnent pas : '
            "ils ne demandent pas la même action.</p>"
        )
    else:
        body = "<h2>Rien à signaler</h2><p>Aucun écart trouvé par les contrôles effectués.</p>"
    page = (
        '<!doctype html><html lang="fr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>Résumé au {as_of:%d/%m/%Y}</title><style>{STYLE}</style></head><body>"
        f'<h1>Du contrat à l\'encaissement</h1><p class="soft">Situation au {as_of:%d/%m/%Y}. '
        "Ces montants sont à vérifier : ce ne sont pas des pertes confirmées.</p>"
        f"{body}{_listed('À savoir', [*prepared.assumptions, *_left_out(doc)])}"
        f"{_listed('Comment vos fichiers ont été lus', prepared.notes)}</body></html>\n"
    )
    path.write_text(page, encoding="utf-8", newline="\n")
