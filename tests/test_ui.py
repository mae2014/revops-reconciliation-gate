"""Static guarantees of the web viewer, and synchronisation of its demo files with the engine."""

from __future__ import annotations

import csv
import json
import re

from engine import benchmark
from engine.audit import dumps
from engine.benchmark import score
from engine.report import BANNER, build
from engine.rules import r2_contract_invoice_mismatch, r4_failed_payment_dunning, r5_invoice_cash_gap, r7_unapplied_cash

from .conftest import AS_OF, ROOT, SAMPLE

UI = ROOT / "ui"
CODE = [UI / "index.html", UI / "app.js", UI / "styles.css"]


def _strip_js_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)^\s*//.*$", "", text)


def test_content_security_policy_is_strict():
    html = (UI / "index.html").read_text(encoding="utf-8")
    m = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', html)
    assert m, "CSP meta tag missing"
    directives = {d.split()[0]: d.split()[1:] for d in (x.strip() for x in m.group(1).split(";")) if d}
    assert directives["default-src"] == ["'self'"]
    assert directives["connect-src"] == ["'self'"]
    assert directives["script-src"] == ["'self'"]
    assert directives["style-src"] == ["'self'"]
    assert directives["object-src"] == ["'none'"]
    assert directives["base-uri"] == ["'none'"]
    assert "<script>" not in html
    assert " style=" not in html
    assert "onclick" not in html


def test_no_html_injection_sinks_or_persistent_storage():
    js = _strip_js_comments((UI / "app.js").read_text(encoding="utf-8"))
    for sink in (
        r"\.innerHTML",
        r"\.outerHTML",
        r"insertAdjacentHTML",
        r"document\.write",
        r"\beval\(",
        r"new Function",
        r"localStorage",
        r"sessionStorage",
        r"indexedDB",
        r"document\.cookie",
    ):
        assert not re.search(sink, js), sink
    assert "textContent" in js
    assert "createTextNode" in js


def test_no_third_party_resource():
    for p in CODE:
        assert not re.search(r"https?://(?!www\.w3\.org/2000/svg)", p.read_text(encoding="utf-8")), p


def test_permanent_banner_and_bilingual_demo_badge():
    html = (UI / "index.html").read_text(encoding="utf-8")
    js = (UI / "app.js").read_text(encoding="utf-8")
    assert BANNER in html
    assert '"Demo · Synthetic data"' in js
    assert '"Démo · Données fictives"' in js
    for view in ("overview", "exceptions", "queue", "benchmark", "audit"):
        assert f'data-view="{view}"' in html


def test_demo_run_is_in_sync_with_the_engine():
    expected = dumps(build(SAMPLE, AS_OF))
    assert (UI / "sample_run.json").read_text(encoding="utf-8") == expected, (
        "regenerate: python -m engine.cli --data sample_data --as-of 2026-11-30 --out ui/sample_run.json"
    )


def test_demo_benchmarks_are_in_sync_with_the_engine():
    assert (UI / "benchmark_blind.json").read_text(encoding="utf-8") == dumps(score(ROOT / "blind_test_data"))
    assert (UI / "benchmark_sample.json").read_text(encoding="utf-8") == dumps(score(SAMPLE))


def test_every_recommended_action_has_a_french_translation() -> None:
    """The FR view must never fall back to English for an action the engine can emit."""

    js = (UI / "app.js").read_text(encoding="utf-8")
    block = js[js.index("const ACTIONS_FR = [") : js.index("];", js.index("const ACTIONS_FR = ["))]
    patterns = [re.compile(p.replace("\\/", "/")) for p in re.findall(r"\[/(.+?)/,", block)]
    actions = {f["recommended_action"] for f in build(SAMPLE, AS_OF)["findings"]}
    for module in (r2_contract_invoice_mismatch, r4_failed_payment_dunning, r5_invoice_cash_gap, r7_unapplied_cash):
        actions |= set(module.ACTIONS.values())
    for text in sorted(actions):
        body = text.removeprefix("Escalate today. ")
        assert any(p.search(body) for p in patterns), f"no French translation for: {text}"


def test_every_known_limit_and_situation_is_labelled_in_both_languages() -> None:
    from engine.report import KNOWN_LIMITS  # noqa: PLC0415

    js = (UI / "app.js").read_text(encoding="utf-8")
    fr_limits = js[js.index("limitText: { fx_closing_rate") : js.index("trailNote:")]
    for limit in KNOWN_LIMITS:
        assert f"{limit['id']}:" in fr_limits, limit["id"]
    for situations in re.findall(r"situations: \{(.+?)\}", js, re.S):
        for key in r5_invoice_cash_gap.SEVERITY:
            assert f"{key}:" in situations, key
    assert js.count("banner: ") == 2
    assert js.count("close: ") == 2


# ---- redesign (v1.1): font, exposure strip, evidence chain ------------------------------------------
def test_every_english_string_has_a_french_one() -> None:
    """A key added to T.en and forgotten in T.fr would show English, or nothing, in the French view."""
    js = (UI / "app.js").read_text(encoding="utf-8")
    en = js[js.index("    en: {") : js.index("    fr: {")]
    fr = js[js.index("    fr: {") : js.index("  const RULE_NAMES")]
    top = re.compile(r"(?m)^      (\w+):|,\s(\w+):\s")
    keys = lambda text: {a or b for a, b in top.findall(text)}  # noqa: E731
    missing = keys(en) - keys(fr)
    assert not missing, f"French strings missing: {sorted(missing)}"


def test_fonts_are_self_hosted_with_their_licences() -> None:
    from ops.integrity import PUBLISHED  # noqa: PLC0415

    css = (UI / "styles.css").read_text(encoding="utf-8")
    for face in ("Urbanist", "Geist", "GeistMono"):
        assert f'url("fonts/{face}.woff2")' in css, face
        assert (UI / "fonts" / f"{face}.woff2").read_bytes()[:4] == b"wOF2", face
        assert "SIL Open Font License" in (UI / "fonts" / f"{face}-OFL.txt").read_text(encoding="utf-8"), face
        assert {f"fonts/{face}.woff2", f"fonts/{face}-OFL.txt"} <= set(PUBLISHED), face
    # Amounts in columns use the mono face, which has tabular figures.
    assert re.search(r"\.mono, \.num, \.amt \{ font-family: var\(--mono\)", css)


def test_figures_never_animate() -> None:
    """Text is true at every frame: no figure counts up, nothing is driven frame by frame."""
    js = (UI / "app.js").read_text(encoding="utf-8")
    assert "requestAnimationFrame" not in js
    assert "setInterval" not in js


def test_every_file_in_ui_is_published_and_checked() -> None:
    from ops.integrity import PUBLISHED  # noqa: PLC0415

    served = {p.relative_to(UI).as_posix() for p in UI.rglob("*") if p.is_file() and p.name != "vercel.json"}
    assert served == set(PUBLISHED)


def test_every_exposure_has_a_card() -> None:
    from engine.rules.common import EXPOSURES  # noqa: PLC0415

    js = (UI / "app.js").read_text(encoding="utf-8")
    block = js[js.index("const EXPOSURES = [") : js.index("];", js.index("const EXPOSURES = ["))]
    pairs = dict(re.findall(r'\["(\w+)", "(\w+)"\]', block))
    assert set(pairs) == set(EXPOSURES)
    run = build(SAMPLE, AS_OF)
    for kpi in pairs.values():
        assert kpi in run["kpis"]["consolidated_eur"], kpi


def test_every_evidence_source_has_a_node_kind() -> None:
    """Regression: the chain labelled billing_invoices.csv by its raw name (the map used invoices.csv)."""
    js = (UI / "app.js").read_text(encoding="utf-8")
    block = js[js.index("const SOURCE_KIND = {") : js.index("};", js.index("const SOURCE_KIND = {"))]
    mapped = set(re.findall(r'"([\w.]+\.csv)":', block))
    cited = {src["file"] for f in build(SAMPLE, AS_OF)["findings"] for src in f["evidence"]["sources"]}
    assert cited <= mapped, cited - mapped


def test_stylesheet_follows_the_design_system() -> None:
    """docs/design-system.md is the source of the look; its core tokens must be the ones the CSS uses."""
    doc = (ROOT / "docs" / "design-system.md").read_text(encoding="utf-8").lower()
    css = (UI / "styles.css").read_text(encoding="utf-8").lower()
    for token, value in (
        ("--canvas", "#e6e6e5"),
        ("--surface", "#f6f6f5"),
        ("--raised", "#ffffff"),
        ("--ink", "#0a0a0a"),
        ("--accent", "#2313e6"),
        ("--signal", "#e2ff3b"),
        ("--crit", "#b3261e"),
    ):
        assert f"`{token}` | `{value}`" in doc, token
        assert f"{token}: {value};" in css, token
    assert "prefers-reduced-motion" in css
    assert ' style="' not in (UI / "index.html").read_text(encoding="utf-8")


# ---- F2 (G-01): no translation key is silently overridden ------------------------------------------
def _object_keys_by_literal(source: str) -> list[tuple[int, list[str]]]:
    """Keys of every object literal in a JS source made of object literals, strings and arrow functions.

    A duplicate key in a JS object literal is legal and the last one wins, so `T.fr.limits` once replaced
    the card title "Limites connues" by a map and the French audit view showed "[object Object]" (G-01).
    """
    frames: list[tuple[int, list[str]]] = []
    done: list[tuple[int, list[str]]] = []
    i, n, expect_key = 0, len(source), False
    while i < n:
        ch = source[i]
        if ch in "\"'`":
            end = i + 1
            while source[end] != ch:
                end += 2 if source[end] == "\\" else 1
            i = end + 1
            continue
        if ch == "{":
            frames.append((i, []))
            expect_key = True
        elif ch == "}":
            done.append(frames.pop())
            expect_key = False
        elif ch == ",":
            expect_key = True
        elif expect_key and not ch.isspace():
            m = re.match(r"(\w+)\s*:", source[i:])
            if m and frames:
                frames[-1][1].append(m.group(1))
                i += m.end()
            expect_key = False
            continue
        i += 1
    assert not frames, "unbalanced braces"
    return done


def test_no_duplicate_key_in_the_translation_tables() -> None:
    js = (UI / "app.js").read_text(encoding="utf-8")
    for start, end in (("  const T = {", "  const RULE_NAMES"), ("  const RULE_NAMES = {", "  const OWNERS_FR")):
        block = js[js.index(start) + len(start) - 1 : js.index(end)].rstrip().rstrip(";")
        for at, keys in _object_keys_by_literal(block):
            dupes = sorted({k for k in keys if keys.count(k) > 1})
            assert not dupes, f"duplicate keys {dupes} in the object literal at offset {at}"


# ---- workspace screens (G01-P03 batch 1): the control library shows the specification, never its own -----------
def test_control_library_matches_the_engine_and_the_contract() -> None:
    """UI-19/UI-20 show each rule's owner, exposures and thresholds; they must be the engine's and the contract's."""
    from engine.rules import RULES  # noqa: PLC0415

    js = (UI / "app.js").read_text(encoding="utf-8")
    spec = {
        rid: (owner, set(re.findall(r'"(\w+)"', exp)), set(re.findall(r'"(\w+)"', thr)))
        for rid, owner, exp, thr in re.findall(
            r'(R\d_\w+): \{ owner: "([^"]+)", exposures: \[([^\]]*)\], thresholds: \[([^\]]*)\]', js
        )
    }
    owners = {module.RULE_ID: module.OWNER for module in RULES}
    assert set(spec) == set(owners)
    assert len(owners) == 9
    contract = (ROOT / "contracts" / "README.md").read_text(encoding="utf-8")
    exposure_rows = re.findall(r"(?m)^\| `(\w+)` \| [^|]+ \| ([^|]+) \|$", contract.split("## Rules")[0])
    thresholds = re.findall(r"(?m)^\| `(\w+)` \| \w+ \| [\d.]+ \| ([^|]+) \|$", contract)
    for rid, (owner, exposures, used) in spec.items():
        code = rid[:2]
        assert owner == owners[rid], rid
        assert exposures == {e for e, cited in exposure_rows if re.search(rf"\b{code}\b", cited)}, rid
        assert used == {k for k, cited in thresholds if re.search(rf"\b{code}\b", cited)}, rid


def test_every_workspace_screen_is_in_the_menu() -> None:
    html = (UI / "index.html").read_text(encoding="utf-8")
    js = (UI / "app.js").read_text(encoding="utf-8")
    views = re.findall(r'data-view="(\w+)"', html)
    order = re.findall(
        r'"(\w+)"', js[js.index("const VIEW_ORDER = [") : js.index("];", js.index("const VIEW_ORDER = ["))]
    )
    assert sorted(views) == sorted(order) == sorted(set(views))
    for v in views:
        assert f"{v}: view" in js, v  # every menu entry draws a screen (VIEWS)


# ---- batch 3: the rule-specific limits quote the specification's "Known limits", no more and no less -------------
def test_rule_limits_match_the_specification() -> None:
    js = (UI / "app.js").read_text(encoding="utf-8")
    block = js[js.index("const RULE_LIMITS = {") : js.index("const RULE_SPEC = {")]
    ours = {
        h: set(rules.replace('"', "").replace(" ", "").split(","))
        for h, rules in re.findall(r'heading: "([^"]+)", rules: \[([^\]]+)\]', block)
    }
    readme = (ROOT / "contracts" / "README.md").read_text(encoding="utf-8")
    section = readme[readme.index("## Known limits") : readme.index("\n## ", readme.index("## Known limits") + 3)]
    spec = {}
    for bullet in re.split(r"\n- ", section)[1:]:
        m = re.match(r"\*\*(.+?)\*\*(.*)", bullet, re.S)
        assert m, bullet
        codes = set(re.findall(r"\bR(\d)\b", m.group(1) + m.group(2)))
        spec[m.group(1)] = codes
    assert set(ours) == set(spec), set(ours) ^ set(spec)
    for heading, rules in ours.items():
        assert {r[1] for r in rules} == spec[heading], heading
        assert all(r in js for r in rules), rules


# ---- UI-82: the benchmark method states the scorer's own criteria and scores ------------------------------------
def test_benchmark_method_matches_the_scorer() -> None:
    js = (UI / "app.js").read_text(encoding="utf-8")
    m = re.search(r'BENCH_CRITERIA = \{ minRecall: "(\d+)", minPrecision: "(\d+)" \}', js)
    assert m, "BENCH_CRITERIA not found"
    assert m.group(1) == str(benchmark.MIN_RECALL)
    assert m.group(2) == str(benchmark.MIN_PRECISION)
    published = json.loads((UI / "benchmark_blind.json").read_text(encoding="utf-8"))
    for key in ("recall", "precision", "severity_agreement", "amount_exact", "financial", "decoys"):
        assert key in published, key
    assert published["criteria"] == {"min_recall_pct": m.group(1), "min_precision_pct": m.group(2)}
    block = js[js.index("const BENCH_METHOD = {") : js.index("function viewBenchmarkMethod")]
    assert "2027" not in block, "a dataset date is written in the method instead of read from the results"


# ---- the atlas matrix lists every atlas entry exactly once -----------------------------------------------------
def test_atlas_matrix_lists_every_atlas_entry() -> None:
    docs = ROOT / "docs" / "frontend"
    with (docs / "atlas-screen-map.csv").open(encoding="utf-8-sig", newline="") as f:
        atlas = [(r["Identifiant"], r["Statut"].startswith("Viewer")) for r in csv.DictReader(f)]
    assert len(atlas) == 94
    rows = [
        ln.split("|")
        for ln in (docs / "atlas-matrix.md").read_text(encoding="utf-8").splitlines()
        if re.match(r"\| (UI|ETAT)-\d", ln)
    ]
    listed = [(c[1].strip(), c[3].strip() == "V", c[4].strip()) for c in rows]
    assert [(i, v) for i, v, _ in listed] == atlas
    for i, v, status in listed:
        assert status.startswith(("Built", "Covered")) if v else status.startswith("Not built"), i
