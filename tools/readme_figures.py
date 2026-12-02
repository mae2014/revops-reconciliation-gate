"""Generate the figures shown in README.md from the files they describe.

Every number between `<!-- figures:NAME -->` and `<!-- /figures:NAME -->` in README.md is written
by this script, from ui/sample_run.json, the benchmark files, the error catalogue and the threat
model. A test fails when README.md differs from what this script would write.

    python tools/readme_figures.py           # rewrite the blocks in README.md
    python tools/readme_figures.py --check   # exit 1 if README.md is out of date
"""

from __future__ import annotations

import json
import re
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # run as a script: make the engine package importable
    sys.path.insert(0, str(ROOT))

from engine.errors import CATALOGUE  # noqa: E402

README = ROOT / "README.md"
BLOCK = re.compile(r"(<!-- figures:(?P<name>[a-z-]+) -->\n)(?P<body>.*?)(<!-- /figures:(?P=name) -->)", re.S)
CURRENCIES = ("EUR", "USD", "GBP")


def _load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((ROOT / "ui" / name).read_text(encoding="utf-8"))
    return data


def money(value: str) -> str:
    return f"{Decimal(value):,.2f}"


def facts() -> str:
    run = _load("sample_run.json")
    blind = _load("benchmark_blind.json")
    threats = len(re.findall(r"^\| T\d+ \|", (ROOT / "docs" / "threat-model.md").read_text(encoding="utf-8"), re.M))
    return (
        f"- Blind benchmark: **{blind['recall']['found']} of {blind['recall']['expected']}** planted leaks found, "
        f"**{blind['precision']['false_positives']}** false positive, "
        f"**{blind['amount_exact']['matching']} of {blind['amount_exact']['of']}** amounts exact to the cent, "
        f"**{len(blind['decoys']['fired'])} of {blind['decoys']['count']}** decoys fired.\n"
        f"- Demo run ({run['as_of_date']}): **{run['summary']['findings']}** findings, "
        f"**{money(run['kpis']['consolidated_eur']['revenue_leakage_at_risk'])} EUR** of revenue leakage to verify.\n"
        f"- **{threats}** threats modelled, each tied to the test that proves its control; "
        f"**{len(CATALOGUE)}** stable error codes, each with a runbook response.\n"
    )


def results() -> str:
    run = _load("sample_run.json")
    rows = run["row_counts"]
    sev = run["summary"]["by_severity"]
    k = run["kpis"]
    lines = [
        f"{rows['crm_deals']} deals, {rows['billing_invoices']} invoices, {rows['bank_settlements']} settlements, "
        f"{rows['fx_rates']} daily FX rates. {run['data_checks']['label']}.",
        f"{run['summary']['findings']} findings: {sev['High']} High, {sev['Medium']} Medium, {sev['Low']} Low.",
        "",
        "| Figure | EUR | USD | GBP | Consolidated EUR |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    figures = (
        ("Contracted ARR", "contracted_arr", money),
        ("Billed ARR", "billed_arr", money),
        ("ARR not billed", "arr_gap", money),
        ("Net collection rate", "net_collection_rate_pct", lambda v: f"{v} %"),
        ("Revenue leakage to verify", "revenue_leakage_at_risk", money),
        ("Possibly owed to customers", "customer_liability_at_risk", money),
        ("Reconciliations to complete", "to_verify_amount", money),
        ("Collections at risk (R4)", "collections_at_risk", money),
        ("Unapplied cash (R7)", "unapplied_cash_amount", money),
        ("Duplicate billing exposure (R8)", "billing_integrity_at_risk", money),
    )
    for label, key, fmt in figures:
        cells = [fmt(k["by_currency"][c][key]) for c in CURRENCIES] + [fmt(k["consolidated_eur"][key])]
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    lines += ["", f"Consolidation uses the {k['fx_closing_date']} closing rates of `fx_rates.csv` (synthetic)."]
    return "\n".join(lines) + "\n"


def benchmark() -> str:
    lines = [
        "| Set | Built by | Recall | Precision | Severity | Amounts exact | EUR gap | Decoys fired |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for file, label, tool in (
        ("benchmark_sample.json", "`sample_data` (development)", "`tools/generate_sample_data.py`"),
        ("benchmark_blind.json", "`blind_test_data` (validation)", "`tools/generate_blind_test.py`"),
    ):
        b = _load(file)
        tp, fp = b["precision"]["true_positives"], b["precision"]["false_positives"]
        lines.append(
            f"| {label} | {tool} | {b['recall']['found']} / {b['recall']['expected']} | {tp} / {tp + fp} "
            f"| {b['severity_agreement']['matching']} / {b['severity_agreement']['of']} "
            f"| {b['amount_exact']['matching']} / {b['amount_exact']['of']} | {money(b['financial']['abs_gap_eur'])} "
            f"| {len(b['decoys']['fired'])} / {b['decoys']['count']} |"
        )
    return "\n".join(lines) + "\n"


def finding() -> str:
    """The first billing-gap finding of the demo run, verbatim."""
    first = next(f for f in _load("sample_run.json")["findings"] if f["rule_id"] == "R9_BILLING_GAP")
    return "```json\n" + json.dumps(first, indent=2, ensure_ascii=False) + "\n```\n"


def _pct(part: Decimal, whole: Decimal) -> str:
    return f"{(part / whole * 100):.1f}" if whole else "0.0"


def insights() -> str:
    """Three readings of the demo run, computed from its findings (synthetic data: a demonstration)."""
    run = _load("sample_run.json")
    k = run["kpis"]["consolidated_eur"]
    leakage = Decimal(k["revenue_leakage_at_risk"])
    by_rule: dict[str, Decimal] = {}
    for f in run["findings"]:
        if f["exposure"] == "revenue_leakage":
            by_rule[f["rule_id"]] = by_rule.get(f["rule_id"], Decimal(0)) + Decimal(f["amount_at_risk_reporting_eur"])
    ends = by_rule.get("R1_UNBILLED_WON", Decimal(0)) + by_rule.get("R5_INVOICE_CASH_GAP", Decimal(0))
    gap = by_rule.get("R9_BILLING_GAP", Decimal(0))
    apart = Decimal(k["customer_liability_at_risk"]) + Decimal(k["to_verify_amount"])
    return (
        f"1. **{_pct(ends, leakage)} % of the revenue leakage sits at the two ends of the chain:** deals never "
        f"invoiced (R1) and invoices marked paid without the cash (R5).\n"
        f"2. **Billing that silently stopped adds {money(str(gap))} EUR ({_pct(gap, leakage)} %).** That is "
        f"leakage the first version of the rules could not see: R9 was added after the independent review.\n"
        f"3. **{money(str(apart))} EUR is kept out of the leakage figure.** Money possibly owed back to customers "
        f"and reconciliations still to complete are reported next to it, never added to it.\n"
    )


GENERATORS = {"insights": insights, "facts": facts, "results": results, "benchmark": benchmark, "finding": finding}


def render(text: str) -> str:
    found = {m.group("name") for m in BLOCK.finditer(text)}
    missing = set(GENERATORS) - found
    if missing:
        raise ValueError(f"README.md lacks figure blocks: {sorted(missing)}")
    return BLOCK.sub(lambda m: m.group(1) + GENERATORS[m.group("name")]() + m.group(4), text)


def main(argv: list[str]) -> int:
    current = README.read_text(encoding="utf-8")
    wanted = render(current)
    if "--check" in argv:
        if current != wanted:
            sys.stderr.write("README.md figures are out of date: run python tools/readme_figures.py\n")
            return 1
        return 0
    README.write_text(wanted, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
