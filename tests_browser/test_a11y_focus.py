"""F3 (G-07): a control that re-draws the page keeps the keyboard focus (WCAG 2.4.3, 3.2.2)."""

# ruff: noqa: S101  # pytest assertions; pyproject.toml (shared, not edited here) exempts only tests/*.py
from __future__ import annotations

from typing import Any

import pytest
from helpers import open_viewer

ACTIVE_LABEL = "() => document.activeElement && document.activeElement.getAttribute('aria-label')"


def open_register_filters(page: Any, base_url: str, lang: str = "en") -> None:
    open_viewer(page, base_url, lang)
    page.click("[data-view=exceptions]")
    page.focus(".reg-l .filters button")
    page.keyboard.press("Enter")


def test_g07_the_filter_button_keeps_focus_after_opening_the_filters(page: Any, base_url: str) -> None:
    open_register_filters(page, base_url)
    assert page.evaluate("() => document.activeElement.matches('.reg-l .filters button')")
    assert page.locator(".reg-l select").count() == 5


@pytest.mark.parametrize("label", ["Severity · All", "Currency · All"])
def test_g07_a_filter_change_keeps_focus_on_its_select(page: Any, base_url: str, label: str) -> None:
    open_register_filters(page, base_url)
    name = label.split(" · ", maxsplit=1)[0]
    select = page.locator(f".reg-l select[aria-label='{name}']")
    select.focus()
    select.select_option(index=1)
    assert page.evaluate(ACTIVE_LABEL) == name
    page.keyboard.press("ArrowDown")  # the next keystroke still reaches the same select
    assert page.evaluate(ACTIVE_LABEL) == name


def test_g07_focus_is_not_moved_when_nothing_held_it(page: Any, base_url: str) -> None:
    open_viewer(page, base_url)
    page.click("[data-view=exceptions]")
    page.evaluate("() => document.activeElement.blur()")
    page.click("[data-lang=fr]")
    assert page.evaluate("() => document.activeElement.matches('[data-lang=fr]')")
