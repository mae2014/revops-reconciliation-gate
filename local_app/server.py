"""The page and its data, for this computer only. The safety rules are in docs/local-app.md."""

from __future__ import annotations

import hmac
import json
import secrets
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from . import system
from .gate import Gate, RefusedError

ROOT = Path(__file__).resolve().parents[1]
WEB, UI = Path(__file__).resolve().parent / "web", ROOT / "ui"
MAX_BODY = 64 * 1024
LOOK_EVERY = 2.0  # seconds
IDLE = 30 * 60.0
KEY = "X-Gate-Cle"
FILES = {
    "/": (WEB / "index.html", "text/html; charset=utf-8"),
    "/app.js": (WEB / "app.js", "text/javascript; charset=utf-8"),
    "/app.css": (WEB / "app.css", "text/css; charset=utf-8"),
    "/styles.css": (UI / "styles.css", "text/css; charset=utf-8"),
    "/favicon.svg": (UI / "favicon.svg", "image/svg+xml"),
    **{f"/fonts/{n}.woff2": (UI / "fonts" / f"{n}.woff2", "font/woff2") for n in ("Urbanist", "Geist", "GeistMono")},
}
HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; "
    "frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cache-Control": "no-store",
}


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, gate: Gate, choose: Callable[[], str | None] = system.choose_folder, port: int = 0) -> None:
        super().__init__(("127.0.0.1", port), Handler)
        self.gate, self.choose = gate, choose
        self.key = secrets.token_urlsafe(32)
        self.host = f"127.0.0.1:{self.server_address[1]}"
        self.last_heard = time.monotonic()
        self.window = threading.Lock()  # one folder window at a time
        self.stopping = threading.Event()

    @property
    def address(self) -> str:
        """The key is after the #: a browser never sends that part."""
        return f"http://{self.host}/#cle={self.key}"

    def watch(self) -> None:
        """The worker: looks at the folder, and stops everything when no page has asked for a long time."""
        while not self.stopping.is_set():
            self.gate.look()
            if time.monotonic() - self.last_heard > IDLE:
                self.stop()
            self.gate.wake.wait(LOOK_EVERY)
            self.gate.wake.clear()

    def stop(self) -> None:
        self.stopping.set()
        self.gate.wake.set()
        threading.Thread(target=self.shutdown, daemon=True).start()

    def run(self) -> None:
        worker = threading.Thread(target=self.watch, daemon=True)
        worker.start()
        try:
            self.serve_forever()
        finally:
            self.stopping.set()
            self.gate.wake.set()
            self.server_close()


def _text(body: dict[str, Any], name: str) -> str:
    value = body.get(name, "")
    if not isinstance(value, str):
        raise TypeError(name)
    return value


def _texts(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict) or not all(isinstance(v, str) for v in raw.values()):
        raise TypeError("texts")
    return raw


class Handler(BaseHTTPRequestHandler):
    server: Server
    protocol_version = "HTTP/1.1"
    timeout = 30

    def log_message(self, format: str, *args: object) -> None:
        """Nothing is logged: an address or a name has no reason to be written anywhere."""

    def version_string(self) -> str:
        return "Gate"

    def _send(self, status: int, body: bytes, kind: str = "application/json; charset=utf-8", **more: str) -> None:
        self.send_response(status)
        for name, value in {**HEADERS, "Content-Type": kind, "Content-Length": str(len(body)), **more}.items():
            self.send_header(name.replace("_", "-"), value)
        if status >= 400:
            self.close_connection = True  # the body of a refused request may not have been read
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, document: dict[str, Any]) -> None:
        self._send(status, json.dumps(document, ensure_ascii=False).encode())

    def _refuse(self, status: int, text: str) -> None:
        self._json(status, {"erreur": text})

    def _at_home(self) -> bool:
        """This exact address. A hostile name that leads to this computer does not pass."""
        return self.headers.get_all("Host") == [self.server.host]

    def _known(self) -> bool:
        given = self.headers.get(KEY, "").encode("utf-8", "replace")
        if not hmac.compare_digest(given, self.server.key.encode()):
            return False
        self.server.last_heard = time.monotonic()
        return True

    def do_GET(self) -> None:
        where = urlsplit(self.path)
        if not self._at_home():
            self._refuse(403, "adresse refusée")
        elif where.path in FILES:
            path, kind = FILES[where.path]
            self._send(200, path.read_bytes(), kind)
        elif not self._known():
            self._refuse(401, "clé absente")
        elif where.path == "/api/etat":
            known = parse_qs(where.query).get("vu", [""])[0]
            self._json(200, self.server.gate.state(int(known) if known.isdecimal() else None))
        elif where.path == "/api/liste.csv":
            self._listing()
        else:
            self._refuse(404, "introuvable")

    def _listing(self) -> None:
        try:
            text = self.server.gate.listing()
        except RefusedError as exc:
            self._refuse(409, str(exc))
        else:
            self._send(200, text.encode("utf-8"), "text/csv; charset=utf-8")

    def do_POST(self) -> None:
        if (
            not self._at_home()
            or self.headers.get("Origin", f"http://{self.server.host}") != f"http://{self.server.host}"
        ):
            self._refuse(403, "adresse refusée")
            return
        if not self._known():
            self._refuse(401, "clé absente")
            return
        size = self.headers.get("Content-Length", "")
        if not size.isdecimal() or int(size) > MAX_BODY:
            self._refuse(413, "demande trop longue")
            return
        try:
            body = json.loads(self.rfile.read(int(size)) or b"{}")
            if not isinstance(body, dict):
                raise TypeError("body")
            self._act(self.path, body)
        except RefusedError as exc:
            self._refuse(409, str(exc))
        except (ValueError, TypeError, AttributeError, RecursionError):
            self._refuse(400, "demande illisible")

    def _act(self, path: str, body: dict[str, Any]) -> None:
        gate = self.server.gate
        if path == "/api/choisir":
            self._choose()
        elif path == "/api/dossier":
            gate.open_folder(_text(body, "chemin"))
        elif path == "/api/exemple":
            gate.open_example()
        elif path == "/api/fermer":
            gate.close_folder()
        elif path == "/api/relire":
            gate.read_again()
        elif path == "/api/colonnes":
            gate.confirm(
                {role: _texts(picks) for role, picks in body["tableaux"].items()} if "tableaux" in body else {}
            )
        elif path == "/api/reglages":
            order = _text(body, "ordre") or None
            gate.set_up(_text(body, "date"), order, _text(body, "delai"), _texts(body.get("seuils", {})))
        elif path == "/api/quitter":
            self._json(200, {"arret": True})
            self.server.stop()
            return
        else:
            self._refuse(404, "introuvable")
            return
        self._json(200, {"fait": True})

    def _choose(self) -> None:
        if not self.server.window.acquire(blocking=False):
            raise RefusedError("la fenêtre de choix est déjà ouverte ; regardez derrière votre navigateur")
        try:
            chosen = self.server.choose()
        finally:
            self.server.window.release()
        self.server.last_heard = time.monotonic()
        if chosen is None:
            raise RefusedError("la fenêtre de l'ordinateur ne s'est pas ouverte ; collez le chemin du dossier")
        if chosen:
            self.server.gate.open_folder(chosen)
