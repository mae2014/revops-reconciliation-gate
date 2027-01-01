"""The explicit accessibility target. axe-core runs via Playwright, outside the shipped viewer."""

# ruff: noqa: S101
from __future__ import annotations

import copy
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from helpers import DEMO, import_file, rebalance, write
from test_workspace_screens import SCREENS, blocked_report, go

AXE = Path(__file__).parent / "node_modules" / "axe-core" / "axe.min.js"
TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"]
STATES = ["empty", "blocked", "invalid", "cleared"]
RUN = """async tags => {
    const a = await axe.run(document, {
        runOnly: {type: 'tag', values: tags},
        resultTypes: ['violations', 'incomplete']
    });
    return {violations: a.violations.map(v => [v.id, v.nodes.length, v.nodes[0].target]),
            review: a.incomplete.map(v => v.id), passes: a.passes.length};
}"""


def prepare(page: Any, base_url: str, lang: str, route: str, tmp_path: Path) -> None:
    go(page, base_url, "overview" if route in STATES else route, lang)
    if route == "cleared":
        page.click("#purge-btn")
        page.wait_for_selector("main .empty")
    elif route == "invalid":
        import_file(page, write(tmp_path, "invalid.json", {}))
        page.wait_for_selector("main [role=alert]")
    elif route in ("empty", "blocked"):
        if route == "empty":
            doc = copy.deepcopy(DEMO)
            doc["findings"] = []
            rebalance(doc)
        else:
            doc = blocked_report()
        import_file(page, write(tmp_path, route + ".json", doc))
        page.wait_for_selector("main .meta .tag.fill.info")
        page.wait_for_selector(".decide.clear" if route == "empty" else "main [role=alert]")
    page.evaluate("document.fonts.ready")


def check_queue_counters(page: Any) -> None:
    # The queue uses opaque sRGB surfaces and small text. Include the count's own opacity.
    readings = page.locator(".qseg button .count").evaluate_all("""nodes => {
        const rgb = value => value.match(/[0-9.]+/g).map(Number);
        const luminance = values => values.reduce((sum, n, i) => {
            const v = n / 255;
            return sum + [0.2126, 0.7152, 0.0722][i] *
                (v <= 0.04045 ? v/12.92 : ((v+0.055)/1.055)**2.4);
        }, 0);
        return nodes.map(node => {
            const style = getComputedStyle(node), alpha = Number(style.opacity);
            let background;
            for (let p = node; p; p = p.parentElement) {
                background = rgb(getComputedStyle(p).backgroundColor);
                if (background.length === 3) break;
                if (background[3] !== 0) throw Error("Expected a solid queue surface");
            }
            const ink = rgb(style.color);
            if (ink.length !== 3 || background.length !== 3) throw Error("Expected sRGB colours");
            const effective = ink.map((x, i) => x * alpha + background[i] * (1 - alpha));
            const fg = luminance(effective), bg = luminance(background);
            return (Math.max(fg, bg)+0.05) / (Math.min(fg, bg)+0.05);
        });
    }""")
    assert len(readings) == 3
    assert min(readings) >= 4.5, readings


@pytest.mark.parametrize("width", [320, 390, 1440])
@pytest.mark.parametrize("lang", ["en", "fr"])
def test_viewer_accessibility(page: Any, base_url: str, width: int, lang: str, tmp_path: Path, *, request: Any) -> None:
    if not AXE.is_file():
        pytest.fail("Missing axe-core. Run npm ci --prefix tests_browser --ignore-scripts.")
    source = AXE.read_text(encoding="utf-8")
    page.set_viewport_size({"width": width, "height": 900})
    routes = [*SCREENS, *STATES]
    assert len(set(routes)) >= 19
    manual: Counter[str] = Counter()
    failures = {}
    for route in routes:
        prepare(page, base_url, lang, route, tmp_path)
        assert page.evaluate("document.documentElement.lang") == lang
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), route
        if route == "queue":
            check_queue_counters(page)
        page.evaluate("() => {" + source + "\n}")
        result = page.evaluate(RUN, TAGS)
        assert result["passes"] > 0, route
        if result["violations"]:
            failures[route] = result["violations"]
        manual.update(result["review"])
    reporter = request.config.pluginmanager.get_plugin("terminalreporter")
    reporter.write_line(f"axe-core {lang} {width}px, {len(routes)} states, manual review by rule {dict(manual)}")
    assert not page.errors, page.errors
    assert not failures, failures
