"""F3 (G-08, G-09): arrow keys act on the findings list only, and the list follows the ARIA listbox pattern."""

# ruff: noqa: S101  # pytest assertions; pyproject.toml (shared, not edited here) exempts only tests/*.py
from __future__ import annotations

from typing import Any

from helpers import open_viewer

SELECTED = (
    "() => [...document.querySelectorAll('.reg-list [role=option]')]"
    ".findIndex(o => o.getAttribute('aria-selected') === 'true')"
)
WATCH = """() => { window.__prevented = null;
  window.addEventListener('keydown', (e) => { window.__prevented = e.defaultPrevented; }); }"""


def register(page: Any, base_url: str) -> None:
    open_viewer(page, base_url)
    page.click("[data-view=exceptions]")


# ---------------------------------------------------------------------------------------------- G-08
def test_g08_arrows_outside_the_list_do_not_move_the_selection(page: Any, base_url: str) -> None:
    register(page, base_url)
    before = page.evaluate(SELECTED)
    page.evaluate(WATCH)
    page.focus("[data-view=audit]")
    page.keyboard.press("ArrowDown")
    assert page.evaluate(SELECTED) == before
    assert page.evaluate("() => window.__prevented") is False, "the page could not scroll with the keyboard"


def test_g08_arrows_on_the_main_region_scroll_instead_of_selecting(page: Any, base_url: str) -> None:
    register(page, base_url)
    before = page.evaluate(SELECTED)
    page.evaluate(WATCH)
    page.focus("#main")
    page.keyboard.press("ArrowDown")
    assert page.evaluate(SELECTED) == before
    assert page.evaluate("() => window.__prevented") is False


# ---------------------------------------------------------------------------------------------- G-09
def test_g09_the_list_is_one_tab_stop(page: Any, base_url: str) -> None:
    register(page, base_url)
    stops = page.evaluate(
        "() => [...document.querySelectorAll('.reg-list [role=option]')].filter(o => o.tabIndex >= 0).length"
    )
    assert stops == 1


def test_g09_exactly_one_option_is_selected_and_aria_current_is_not_used(page: Any, base_url: str) -> None:
    register(page, base_url)
    states = page.evaluate(
        "() => [...document.querySelectorAll('.reg-list [role=option]')].map(o => o.getAttribute('aria-selected'))"
    )
    assert states.count("true") == 1
    assert set(states) == {"true", "false"}
    assert page.locator(".reg-list [aria-current]").count() == 0
    assert page.evaluate("() => document.querySelector('.reg-list [aria-selected=true]').tabIndex") == 0


def test_g09_arrows_home_and_end_move_selection_and_focus_together(page: Any, base_url: str) -> None:
    register(page, base_url)
    total = page.locator(".reg-list [role=option]").count()
    page.focus(".reg-list [aria-selected=true]")
    focused = "() => [...document.querySelectorAll('.reg-list [role=option]')].indexOf(document.activeElement)"
    page.keyboard.press("ArrowDown")
    assert page.evaluate(SELECTED) == 1
    assert page.evaluate(focused) == 1
    page.keyboard.press("End")
    assert page.evaluate(SELECTED) == total - 1
    assert page.evaluate(focused) == total - 1
    page.keyboard.press("ArrowDown")  # stays on the last option
    assert page.evaluate(SELECTED) == total - 1
    page.keyboard.press("Home")
    assert page.evaluate(SELECTED) == 0
    assert page.evaluate(focused) == 0
    page.keyboard.press("ArrowUp")  # stays on the first option
    assert page.evaluate(SELECTED) == 0


def test_g09_tab_leaves_the_list_in_one_step(page: Any, base_url: str) -> None:
    register(page, base_url)
    page.focus(".reg-list [aria-selected=true]")
    page.keyboard.press("Tab")
    assert not page.evaluate("() => document.activeElement.matches('.reg-list [role=option]')")
