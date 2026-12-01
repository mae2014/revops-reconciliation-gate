"""Serve ui/ locally with exactly the headers declared in ui/vercel.json.

Lets the Content-Security-Policy and other HTTP headers be tested before any deployment:

    python tools/serve_ui.py            # http://127.0.0.1:8000/?sample
"""

from __future__ import annotations

import json
import re
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

UI = Path(__file__).resolve().parents[1] / "ui"


def load_rules(config: Path = UI / "vercel.json") -> list[tuple[re.Pattern[str], list[tuple[str, str]]]]:
    """Translate vercel.json header rules (path-to-regexp style used here) into Python regexes."""
    rules = json.loads(config.read_text(encoding="utf-8"))["headers"]
    out = []
    for rule in rules:
        pattern = "^" + rule["source"].replace("\\\\", "\\") + "$"
        out.append((re.compile(pattern), [(h["key"], h["value"]) for h in rule["headers"]]))
    return out


def headers_for(path: str, rules: list[tuple[re.Pattern[str], list[tuple[str, str]]]]) -> dict[str, str]:
    """Later matching rules override earlier ones for the same header, as on Vercel."""
    out: dict[str, str] = {}
    for pattern, headers in rules:
        if pattern.match(path):
            out.update(dict(headers))
    return out


class Handler(SimpleHTTPRequestHandler):
    rules = load_rules()

    def end_headers(self) -> None:
        for key, value in headers_for(self.path.split("?", 1)[0], self.rules).items():
            self.send_header(key, value)
        super().end_headers()

    def log_message(self, format: str, *args: object) -> None:
        return


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    server = ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=str(UI)))
    print(f"serving ui/ with vercel.json headers on http://127.0.0.1:{port}/?sample")
    server.serve_forever()


if __name__ == "__main__":
    main()
