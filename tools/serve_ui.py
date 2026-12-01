"""Serve ui/ locally with exactly the headers declared in ui/vercel.json.

Lets the Content-Security-Policy and other HTTP headers be tested before any deployment:

    python tools/serve_ui.py            # http://127.0.0.1:8000/?sample
"""

from __future__ import annotations

import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # run as a script: make the engine package importable
    sys.path.insert(0, str(ROOT))

from ops.headers import UI_DIR as UI  # noqa: E402
from ops.headers import headers_for, load_rules  # noqa: E402

__all__ = ["UI", "Handler", "headers_for", "load_rules", "main"]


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
