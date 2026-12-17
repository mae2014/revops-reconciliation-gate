"""§12. Complete actual local reads out of order, including after a clear or a report switch."""

# ruff: noqa: S101
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from helpers import DEMO, import_file, other_date, write
from test_atlas_batch3 import ROOT, cited, source_route
from test_workspace_screens import go

from tools.serve_ui import UI

# No timers. Delay only the chosen read, then deliver it at a precise step of the test.
READ_CONTROL = """(() => {
    const Reader = window.FileReader;
    window.FileReader = class extends Reader {
        handle(file, method) {
            if (file.name.startsWith('fail.')) {
                queueMicrotask(() => this.dispatchEvent(new ProgressEvent('error')));
                return;
            }
            if (!file.name.startsWith('held.')) return super[method](file);
            window.finishRead = () => new Promise(resolve => {
                this.addEventListener('loadend', resolve, { once: true });
                super[method](file);
            });
        }
        readAsText(f) { return this.handle(f, 'readAsText'); }
        readAsArrayBuffer(f) { return this.handle(f, 'readAsArrayBuffer'); }
    };
})()"""
SC = "[data-fk=sidecar]"
CSV = "[data-fk=srcfile]"


def local(page: Any, base_url: str) -> None:
    page.add_init_script(READ_CONTROL)
    go(page, base_url, "integrity")
    import_file(page, UI / "sample_run.json")
    page.wait_for_selector(SC)


def release(page: Any) -> None:
    assert page.evaluate("typeof window.finishRead") == "function"
    page.evaluate("() => window.finishRead()")


@pytest.mark.parametrize("action", ["replace", "clear", "newer"])
def test_late_checksum_is_discarded(page: Any, base_url: str, tmp_path: Path, action: str) -> None:
    local(page, base_url)
    poison = "f" * 64
    page.set_input_files(SC, str(write(tmp_path, "held.sha256", poison)))
    if action == "replace":
        import_file(page, write(tmp_path, "new.json", other_date(DEMO, "2026-09-30")))
        page.wait_for_selector("#run-title:has-text('2026-09-30')")
    elif action == "clear":
        page.click("#purge-btn")
        page.wait_for_selector("main .empty")
    else:
        page.set_input_files(SC, str(UI / "sample_run.json.sha256"))
        page.wait_for_selector("main .card:first-child .tag.ok")
    page.evaluate("window.activePage = document.querySelector('#main .page')")
    release(page)
    assert page.evaluate("window.activePage === document.querySelector('#main .page')"), "a stale read redrew the UI"
    assert not page.errors, page.errors
    assert poison not in page.inner_text("main")
    if action == "newer":
        assert page.locator("main .card:first-child .tag.ok").count() == 1


def test_checksum_read_error_removes_match_and_allows_retry(page: Any, base_url: str, tmp_path: Path) -> None:
    local(page, base_url)
    valid = str(UI / "sample_run.json.sha256")
    page.set_input_files(SC, valid)
    page.wait_for_selector("main .card:first-child .tag.ok")
    page.set_input_files(SC, str(write(tmp_path, "fail.sha256", "")))
    page.wait_for_selector("main [role=alert]")
    assert page.locator("main .card:first-child .tag.ok").count() == 0
    page.click("[data-lang=fr]")
    assert "lecture" in page.inner_text("main [role=alert]").lower()
    page.set_input_files(SC, valid)
    page.wait_for_selector("main .card:first-child .tag.ok")
    assert page.locator("main [role=alert]").count() == 0


def source(page: Any, base_url: str) -> Path:
    page.add_init_script(READ_CONTROL)
    _, src = cited()
    go(page, base_url, source_route(src))
    return ROOT / "sample_data" / str(src["file"])


def test_csv_read_error_clears_verified_row(page: Any, base_url: str, tmp_path: Path) -> None:
    real = source(page, base_url)
    page.set_input_files(CSV, str(real))
    page.wait_for_selector(".row-content")
    page.set_input_files(CSV, str(write(tmp_path, "fail.csv", "")))
    page.wait_for_selector("main [role=alert]")
    assert page.locator(".row-content").count() == 0
    page.set_input_files(CSV, str(real))
    page.wait_for_selector(".row-content")
    assert page.locator("main [role=alert]").count() == 0


def test_pending_csv_replaces_verified_row_immediately(page: Any, base_url: str, tmp_path: Path) -> None:
    real = source(page, base_url)
    page.set_input_files(CSV, str(real))
    page.wait_for_selector(".row-content")
    page.set_input_files(CSV, str(write(tmp_path, "held.csv", "a different file")))
    assert page.locator(".row-content").count() == 0
    assert page.locator("main [role=status]").count() == 1
    release(page)
    page.wait_for_selector("main [role=alert]")
    assert page.locator(".row-content").count() == 0


def test_late_csv_cannot_reverse_newer_match(page: Any, base_url: str, tmp_path: Path) -> None:
    real = source(page, base_url)
    page.set_input_files(CSV, str(write(tmp_path, "held.csv", "a different file")))
    page.set_input_files(CSV, str(real))
    page.wait_for_selector(".row-content")
    # Resolve after digest() and its awaiting caller have both had a chance to run.
    page.evaluate("""() => {
        const digest = crypto.subtle.digest.bind(crypto.subtle);
        window.done = new Promise(resolve => {
            crypto.subtle.digest = async (...args) => {
                const value = await digest(...args);
                setTimeout(resolve, 0);
                return value;
            };
        });
    }""")
    release(page)
    page.evaluate("window.done")
    assert page.locator(".row-content").count() == 1
    assert page.locator("main [role=alert]").count() == 0
    assert not page.errors


def test_local_citations_do_not_enter_history_and_reload_restores_demo(page: Any, base_url: str) -> None:
    local(page, base_url)
    page.click("[data-lang=fr]")
    page.click("[data-view=exceptions]")
    page.locator(".reg-d .chain .link").first.locator("button").first.click()
    page.wait_for_selector(CSV)
    assert page.evaluate("location.hash") == "#/overview?lang=fr"
    page.reload()
    page.wait_for_selector(".decide")
    assert page.evaluate("document.documentElement.lang") == "fr"
    assert "Données de démonstration fictives" in page.inner_text("#banner")
    assert not page.errors


def test_route_is_a_registered_view(page: Any, base_url: str) -> None:
    page.goto(base_url + "#/toString")
    page.wait_for_selector("#run-card:not([hidden])")
    assert page.locator(".decide").count() == 1
    assert not page.errors
