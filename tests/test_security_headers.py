"""HTTP security headers of the hosted demo (ui/vercel.json) and their consistency with the page.

The same headers were verified in Chrome through tools/serve_ui.py: injected inline script and
cross-origin fetch blocked, framing by another origin refused.
"""

from __future__ import annotations

import importlib.util
import json
import re
from types import ModuleType
from typing import Any

from .conftest import ROOT

UI = ROOT / "ui"
REQUIRED = {
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}


def _config() -> dict[str, Any]:
    data: dict[str, Any] = json.loads((UI / "vercel.json").read_text(encoding="utf-8"))
    return data


def _global_headers() -> dict[str, str]:
    rule = next(r for r in _config()["headers"] if r["source"] == "/(.*)")
    return {h["key"]: h["value"] for h in rule["headers"]}


def _csp(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for part in text.split(";"):
        tokens = part.split()
        if tokens:
            out[tokens[0]] = tokens[1:]
    return out


def _serve_ui() -> ModuleType:
    spec = importlib.util.spec_from_file_location("serve_ui", ROOT / "tools" / "serve_ui.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_response_carries_the_security_headers() -> None:
    headers = _global_headers()
    for key, value in REQUIRED.items():
        assert headers.get(key) == value, key
    assert "camera=()" in headers["Permissions-Policy"]
    assert "geolocation=()" in headers["Permissions-Policy"]


def test_hsts_lasts_at_least_one_year() -> None:
    match = re.search(r"max-age=(\d+)", _global_headers()["Strict-Transport-Security"])
    assert match is not None
    assert int(match.group(1)) >= 31_536_000


def test_header_csp_is_strict_and_forbids_framing() -> None:
    csp = _csp(_global_headers()["Content-Security-Policy"])
    assert csp["default-src"] == ["'self'"]
    assert csp["frame-ancestors"] == ["'none'"]
    assert csp["object-src"] == ["'none'"]
    assert csp["base-uri"] == ["'none'"]
    for directive, sources in csp.items():
        assert not any(s.startswith("'unsafe-") for s in sources), directive
        assert "*" not in sources, directive
        assert not any(s.startswith(("http:", "https:", "data:")) for s in sources), directive


def test_page_csp_and_header_csp_agree() -> None:
    html = (UI / "index.html").read_text(encoding="utf-8")
    meta = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)">', html)
    assert meta is not None
    page, header = _csp(meta.group(1)), _csp(_global_headers()["Content-Security-Policy"])
    for directive, sources in page.items():
        assert header.get(directive) == sources, directive


def test_cache_rules_never_serve_stale_reports() -> None:
    serve = _serve_ui()
    rules = serve.load_rules(UI / "vercel.json")
    assert serve.headers_for("/sample_run.json", rules)["Cache-Control"] == "no-cache"
    assert serve.headers_for("/index.html", rules)["Cache-Control"] == "no-cache"
    assert serve.headers_for("/sample_run.json.sha256", rules)["Cache-Control"] == "no-cache"
    assert "max-age=3600" in serve.headers_for("/app.js", rules)["Cache-Control"]
    assert serve.headers_for("/", rules)["X-Frame-Options"] == "DENY"
