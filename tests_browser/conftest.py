"""Shared fixtures for the browser suite, and its enforcement switch.

With RRG_BROWSER_REQUIRED=1 (the mandatory browser target), a missing Playwright or Chromium, a module that
cannot be collected, any skipped test, or an empty run makes the session fail instead of passing quietly.
Without it (a developer machine), the suite is skipped when the browser stack is absent.
"""

from __future__ import annotations

import os
import threading
from collections.abc import Iterator
from functools import partial
from http.server import ThreadingHTTPServer
from typing import Any

import pytest

from tools.serve_ui import UI, Handler

REQUIRED = os.environ.get("RRG_BROWSER_REQUIRED") == "1"
_skipped: list[str] = []
_ran: set[str] = set()


def pytest_addoption(parser: Any) -> None:
    parser.addoption("--min-browser-passed", type=int, default=1, help="Minimum distinct passing browser cases")


def pytest_collectreport(report: Any) -> None:
    if report.skipped or report.failed:
        _skipped.append(f"collection of {report.nodeid}")


def pytest_runtest_logreport(report: Any) -> None:
    if report.when == "call" and report.passed:
        _ran.add(report.nodeid)
    if report.skipped:
        _skipped.append(report.nodeid)


def pytest_sessionfinish(session: Any, exitstatus: int) -> None:
    minimum = max(1, session.config.getoption("--min-browser-passed"))
    if REQUIRED and (_skipped or len(_ran) < minimum):
        reason = f"{len(_skipped)} skipped or uncollected, {len(_ran)} distinct passes, minimum {minimum}"
        session.config.pluginmanager.get_plugin("terminalreporter").write_line(
            f"RRG_BROWSER_REQUIRED=1: browser suite incomplete ({reason}): {_skipped[:5]}", red=True
        )
        session.exitstatus = 1


def _sync_api() -> Any:
    try:
        from playwright import sync_api  # noqa: PLC0415
    except ImportError:
        if REQUIRED:
            pytest.fail("RRG_BROWSER_REQUIRED=1 but Playwright is not installed", pytrace=False)
        pytest.skip("Playwright is not installed")
    return sync_api


@pytest.fixture(scope="module")
def base_url() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(UI)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()


@pytest.fixture(scope="module")
def browser() -> Iterator[Any]:
    with _sync_api().sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # pragma: no cover - environment without a browser build
            if REQUIRED:
                pytest.fail(f"RRG_BROWSER_REQUIRED=1 but Chromium cannot start: {exc}", pytrace=False)
            pytest.skip(f"no Chromium build: {exc}")
        yield b
        b.close()


@pytest.fixture
def page(browser: Any) -> Iterator[Any]:
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    pg = context.new_page()
    pg.set_default_timeout(5000)
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.errors = errors
    yield pg
    context.close()
