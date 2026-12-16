"""F3 (G-10): clickable table rows are operable from the keyboard through a real button."""

# ruff: noqa: S101  # pytest assertions; pyproject.toml (shared, not edited here) exempts only tests/*.py
from __future__ import annotations

from typing import Any

import pytest
from helpers import open_viewer


def test_g10_every_clickable_row_has_a_button_and_no_row_tab_stop(page: Any, base_url: str) -> None:
    open_viewer(page, base_url)
    rows = page.evaluate(
        "() => [...document.querySelectorAll('.tbl tr.go')].map(r => ({tab: r.hasAttribute('tabindex'), "
        "btn: !!r.querySelector('td:first-child button[type=button]')}))"
    )
    assert rows, "no clickable row on the overview"
    assert all(r["btn"] for r in rows), rows
    assert not any(r["tab"] for r in rows), rows


@pytest.mark.parametrize("key", ["Enter", " "])
@pytest.mark.parametrize("table", [0, 1])
def test_g10_a_row_button_opens_its_finding_with_enter_or_space(page: Any, base_url: str, key: str, table: int) -> None:
    open_viewer(page, base_url)
    button = page.locator(".tbl").nth(table).locator("tr.go td:first-child button").first
    button.focus()
    page.keyboard.press("Space" if key == " " else key)
    page.wait_for_selector("[data-view=exceptions][aria-current=page]")
    assert page.locator(".reg-list [aria-selected=true]").count() == 1
