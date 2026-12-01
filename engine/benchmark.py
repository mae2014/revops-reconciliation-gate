"""Precision benchmark against a labelled dataset.

    python -m engine.benchmark --data blind_test_data
    python -m engine.benchmark --data sample_data --out output/benchmark_sample.json

The engine run (`report.build`) never sees the labels. This module alone reads
`expected_findings.csv` and `manifest.json` from the dataset folder, after the run.

Pass criteria: recall >= 95 % and precision = 100 %. Exit code 0 when met, 1 otherwise,
2 on usage error.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from .audit import dumps
from .paths import UnsafePathError, safe_path
from .report import build

MIN_RECALL = Decimal("95")
MIN_PRECISION = Decimal("100")
ZERO = Decimal(0)


def pct(num: int, den: int) -> Decimal:
    return (Decimal(num) / Decimal(den) * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if den else ZERO


def score(data_dir: Path, as_of: date | None = None) -> dict[str, Any]:
    manifest = json.loads((data_dir / "manifest.json").read_text(encoding="utf-8"))
    as_of = as_of or date.fromisoformat(manifest["as_of_date"])
    doc = build(data_dir, as_of)  # label-blind run
    if doc["status"] != "ok":
        return {
            "dataset": data_dir.name,
            "as_of_date": as_of.isoformat(),
            "status": "blocked",
            "anomalies": doc["data_checks"]["anomalies"],
            "passed": False,
        }

    with (data_dir / "expected_findings.csv").open("r", encoding="utf-8", newline="") as f:
        expected = {(r["rule_id"], r["entity_id"]): r for r in csv.DictReader(f)}
    got = {(f["rule_id"], f["entity_id"]): f for f in doc["findings"]}
    tp = sorted(set(got) & set(expected))
    fn = sorted(set(expected) - set(got))
    fp = sorted(set(got) - set(expected))

    severity_ok = [k for k in tp if got[k]["severity"] == expected[k]["expected_severity"]]
    amount_ok = [
        k
        for k in tp
        if (got[k]["amount_at_risk"], got[k]["currency"]) == (expected[k]["amount_at_risk"], expected[k]["currency"])
    ]
    exp_eur = sum((Decimal(r["amount_at_risk_reporting_eur"]) for r in expected.values()), ZERO)
    got_eur = sum((Decimal(f["amount_at_risk_reporting_eur"]) for f in got.values()), ZERO)

    decoys = manifest.get("decoys", {})
    fired = sorted({k for f in doc["findings"] for k in (f["entity_id"], f["deal_id"]) if k in decoys})

    per_rule: dict[str, dict[str, int]] = defaultdict(lambda: {"expected": 0, "found": 0, "false_positives": 0})
    for r, _ in expected:
        per_rule[r]["expected"] += 1
    for r, _ in tp:
        per_rule[r]["found"] += 1
    for r, _ in fp:
        per_rule[r]["false_positives"] += 1

    recall, precision = pct(len(tp), len(expected)), pct(len(tp), len(tp) + len(fp))
    return {
        "dataset": data_dir.name,
        "as_of_date": as_of.isoformat(),
        "status": "ok",
        "recall": {"found": len(tp), "expected": len(expected), "pct": str(recall)},
        "precision": {"true_positives": len(tp), "false_positives": len(fp), "pct": str(precision)},
        "severity_agreement": {"matching": len(severity_ok), "of": len(tp)},
        "amount_exact": {"matching": len(amount_ok), "of": len(tp)},
        "financial": {
            "expected_total_eur": str(exp_eur),
            "detected_total_eur": str(got_eur),
            "abs_gap_eur": str(abs(exp_eur - got_eur)),
        },
        "decoys": {"count": len(decoys), "fired": fired},
        "per_rule": {k: per_rule[k] for k in sorted(per_rule)},
        "missed": [{"rule_id": r, "entity_id": e, "scenario": expected[(r, e)].get("scenario", "")} for r, e in fn],
        "false_positives": [{"rule_id": r, "entity_id": e} for r, e in fp],
        "mismatched_details": [
            {
                "rule_id": r,
                "entity_id": e,
                "severity": [expected[(r, e)]["expected_severity"], got[(r, e)]["severity"]],
                "amount": [expected[(r, e)]["amount_at_risk"], got[(r, e)]["amount_at_risk"]],
            }
            for r, e in tp
            if (r, e) not in set(severity_ok) & set(amount_ok)
        ],
        "criteria": {"min_recall_pct": str(MIN_RECALL), "min_precision_pct": str(MIN_PRECISION)},
        "passed": recall >= MIN_RECALL and precision >= MIN_PRECISION and not fired,
    }


def render(s: dict[str, Any]) -> str:
    if s["status"] != "ok":
        return f"{s['dataset']}: BLOCKED by validation ({len(s['anomalies'])} anomalies)"
    lines = [
        f"Benchmark — {s['dataset']} (as of {s['as_of_date']})",
        f"  Recall      {s['recall']['found']} / {s['recall']['expected']}  ({s['recall']['pct']} %)",
        f"  Precision   {s['precision']['true_positives']} / "
        f"{s['precision']['true_positives'] + s['precision']['false_positives']}  ({s['precision']['pct']} %)",
        f"  Severity    {s['severity_agreement']['matching']} / {s['severity_agreement']['of']} match",
        f"  Amounts     {s['amount_exact']['matching']} / {s['amount_exact']['of']} exact to the cent",
        f"  EUR total   expected {s['financial']['expected_total_eur']} | detected "
        f"{s['financial']['detected_total_eur']} | gap {s['financial']['abs_gap_eur']}",
        f"  Decoys      {len(s['decoys']['fired'])} of {s['decoys']['count']} fired",
        "  Per rule    "
        + ", ".join(
            f"{k[:2]} {v['found']}/{v['expected']}" + (f" (+{v['false_positives']} FP)" if v["false_positives"] else "")
            for k, v in s["per_rule"].items()
        ),
    ]
    lines.extend(f"  MISSED      {m['rule_id']} {m['entity_id']} — {m['scenario']}" for m in s["missed"])
    lines.extend(f"  FALSE POS.  {m['rule_id']} {m['entity_id']}" for m in s["false_positives"])
    lines.extend(
        f"  DETAIL      {m['rule_id']} {m['entity_id']} severity {m['severity']} amount {m['amount']}"
        for m in s["mismatched_details"]
    )
    lines.append(
        f"  Result      {'PASS' if s['passed'] else 'FAIL'} (recall >= {s['criteria']['min_recall_pct']} %, "
        f"precision = {s['criteria']['min_precision_pct']} %, no decoy fired)"
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="engine.benchmark")
    ap.add_argument("--data", default="blind_test_data")
    ap.add_argument("--as-of", type=date.fromisoformat, help="defaults to manifest.json as_of_date")
    ap.add_argument("--out", help="optional JSON output path")
    args = ap.parse_args(argv)
    try:
        data = safe_path(args.data, kind="--data", must_exist=True)
        out = safe_path(args.out, kind="--out", suffix=".json") if args.out else None
    except UnsafePathError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    s = score(data, args.as_of)
    print(render(s))
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(dumps(s), encoding="utf-8")
    return 0 if s["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
