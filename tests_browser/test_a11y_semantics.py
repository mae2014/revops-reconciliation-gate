"""F3 (G-11): the three axe-core rules found by the audit, checked without adding a dependency.

region: every piece of content sits in a landmark; empty-table-header: every column header has text;
scrollable-region-focusable: a table that scrolls sideways can be reached and named by keyboard.
"""

# ruff: noqa: S101  # pytest assertions; pyproject.toml (shared, not edited here) exempts only tests/*.py
from __future__ import annotations

from typing import Any

import pytest
from helpers import open_viewer

VIEWS = ("overview", "exceptions", "queue", "benchmark", "audit")
LANDMARKS = (
    "main, nav, aside, header, footer, [role=main], [role=navigation], [role=complementary], "
    "[role=contentinfo], [role=banner], [role=region][aria-label]"
)


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_g11_the_banner_sits_in_a_contentinfo_landmark(page: Any, base_url: str, lang: str) -> None:
    open_viewer(page, base_url, lang)
    assert page.evaluate("() => !!document.getElementById('banner').closest('footer, [role=contentinfo]')")


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_g11_every_visible_text_is_inside_a_landmark(page: Any, base_url: str, lang: str) -> None:
    open_viewer(page, base_url, lang)
    for view in VIEWS:
        page.evaluate(f"document.querySelector('[data-view={view}]').click()")
        orphans = page.evaluate(
            """(sel) => [...document.body.querySelectorAll('*')].filter(n => n.childNodes.length
              && [...n.childNodes].some(c => c.nodeType === 3 && c.textContent.trim())
              && n.getClientRects().length && !n.closest(sel)).map(n => n.id || n.className || n.tagName)""",
            LANDMARKS,
        )
        assert not orphans, (view, orphans[:5])


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_g11_no_empty_column_header(page: Any, base_url: str, lang: str) -> None:
    open_viewer(page, base_url, lang)
    for view in VIEWS:
        page.evaluate(f"document.querySelector('[data-view={view}]').click()")
        empty = page.evaluate("() => [...document.querySelectorAll('th')].filter(th => !th.textContent.trim()).length")
        assert empty == 0, view


@pytest.mark.parametrize("width", [390, 1440])
@pytest.mark.parametrize("lang", ["en", "fr"])
def test_g11_a_table_that_scrolls_is_a_named_keyboard_region(
    browser: Any, base_url: str, width: int, lang: str
) -> None:
    ctx = browser.new_context(viewport={"width": width, "height": 844}, reduced_motion="reduce")
    page = ctx.new_page()
    try:
        open_viewer(page, base_url, lang)
        for view in VIEWS:
            page.evaluate(f"document.querySelector('[data-view={view}]').click()")
            wraps = page.evaluate(
                """() => [...document.querySelectorAll('.wrap')].map(w => ({
                  scrolls: w.scrollWidth > w.clientWidth, tab: w.getAttribute('tabindex'),
                  role: w.getAttribute('role'), name: w.getAttribute('aria-label')}))"""
            )
            for w in wraps:
                if w["scrolls"]:
                    assert w["tab"] == "0", (view, w)
                    assert w["role"] == "region", (view, w)
                    assert w["name"], (view, w)
                else:
                    assert w["tab"] is None, (view, w)  # no extra tab stop where nothing scrolls
        if width == 390:
            page.evaluate("document.querySelector('[data-view=audit]').click()")
            assert page.evaluate(
                "() => [...document.querySelectorAll('.wrap')].some(w => w.scrollWidth > w.clientWidth)"
            ), "the audit view no longer scrolls at 390 px: this test would prove nothing"
    finally:
        ctx.close()


def test_g11_scroll_regions_follow_a_resize(page: Any, base_url: str) -> None:
    open_viewer(page, base_url)
    page.click("[data-view=audit]")
    regions = "() => document.querySelectorAll('.wrap[role=region][tabindex=\"0\"]').length"
    assert page.evaluate(regions) == 0
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_selector(".wrap[role=region]")
    assert page.evaluate(regions) > 0
    page.set_viewport_size({"width": 1440, "height": 900})
    page.wait_for_selector(".wrap[role=region]", state="detached")
