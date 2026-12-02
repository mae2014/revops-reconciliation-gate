"""Static guarantees of the web viewer, and synchronisation of its demo files with the engine."""

from __future__ import annotations

import re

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
    fr_limits = js[js.index("limits: { fx_closing_rate") : js.index("trailNote:")]
    for limit in KNOWN_LIMITS:
        assert f"{limit['id']}:" in fr_limits, limit["id"]
    for situations in re.findall(r"situations: \{(.+?)\}", js, re.S):
        for key in r5_invoice_cash_gap.SEVERITY:
            assert f"{key}:" in situations, key
    assert js.count("banner: ") == 2
    assert js.count("close: ") == 2
