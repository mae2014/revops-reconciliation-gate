"""Viewer acceptance §11. Test what fits inside each clipping ancestor and which button receives the click."""

# ruff: noqa: S101
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest
from helpers import DEMO, import_file, open_viewer, rebalance, write
from test_workspace_screens import go


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("width", [320, 390, 901, 1440])
def test_parent_button_is_visible_and_returns_to_the_list(page: Any, base_url: str, width: int, lang: str) -> None:
    page.set_viewport_size({"width": width, "height": 900})
    for route in ("controls/R2_CONTRACT_INVOICE_MISMATCH", "exposure/collections"):
        go(page, base_url, route, lang)
        page.evaluate("document.fonts.ready")
        button = page.locator("#crumbs button")
        assert button.evaluate("""b => {
            const r = b.getBoundingClientRect(), c = b.parentNode.getBoundingClientRect();
            return r.width >= 24 && r.height >= 24 && r.left >= c.left && r.right <= c.right
              && r.top >= c.top && r.bottom <= c.bottom
              && document.elementFromPoint(r.left + r.width/2, r.top + r.height/2) === b;
        }"""), route
        assert page.locator(".seg").evaluate("n => n.getBoundingClientRect().right <= innerWidth")
        button.click()
        assert page.evaluate("location.hash") == "#/" + route.split("/")[0]


@pytest.mark.parametrize(
    ("lang", "labels"), [("en", ["Identifier", "Description"]), ("fr", ["Identifiant", "Description"])]
)
def test_known_limits_have_column_headers(page: Any, base_url: str, lang: str, labels: list[str]) -> None:
    go(page, base_url, "audit", lang)
    table = page.locator("table").filter(has_text=DEMO["known_limits"][0]["id"])
    assert table.locator('thead th[scope="col"]').all_inner_texts() == labels


def test_rule_limit_groups_follow_the_card_heading(page: Any, base_url: str) -> None:
    go(page, base_url, "controls/R2_CONTRACT_INVOICE_MISMATCH")
    section = page.locator("section.card:has(.lim-h)")
    assert section.locator("h3.card-t").count() == 1
    assert section.locator("h4.lim-h").count() >= 1


@pytest.mark.parametrize(("lang", "message"), [("en", "has no finding"), ("fr", "ne contient aucun constat")])
def test_no_ranking_or_review_action_for_an_empty_report(
    page: Any, base_url: str, tmp_path: Path, lang: str, message: str
) -> None:
    doc = copy.deepcopy(DEMO)
    doc["findings"] = []
    open_viewer(page, base_url, lang)
    assert page.locator(".decide .item").count() == 4
    import_file(page, write(tmp_path, "empty.json", rebalance(doc)))
    page.wait_for_selector("main .meta .tag.fill.info")
    assert message in page.inner_text(".decide")
    assert page.locator(".decide .items, .stats .stat:first-child button, table:has(tbody:empty)").count() == 0
    page.click("[data-view=exceptions]")
    assert message in page.inner_text("main")
    assert not page.errors


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_refresh_after_clear_reopens_the_synthetic_demo(page: Any, base_url: str, lang: str) -> None:
    open_viewer(page, base_url, lang)
    demo = page.inner_text("#banner")
    page.click("#purge-btn")
    assert page.locator("#run-card").is_hidden()
    page.reload()
    page.wait_for_selector(".decide")
    assert page.inner_text("#banner") == demo
    assert page.locator(".decide .item").count() == 4
