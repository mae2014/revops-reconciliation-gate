"""`python -m local_app`: open the application. `python -m local_app installer`: install it. See docs/local-app.md."""

from __future__ import annotations

import argparse
import http.client
import json
import sys
import webbrowser
from pathlib import Path

from . import install, system
from .gate import Gate
from .server import KEY, Server
from .settings import Settings, write_private

SESSION = "session.json"


def _ask(session: Path, method: str, path: str) -> str | None:
    """The address of the application already running, if it answers to its own key."""
    try:
        known = json.loads(session.read_text(encoding="utf-8"))
        line = http.client.HTTPConnection("127.0.0.1", int(known["port"]), timeout=3)
        try:
            line.request(method, path, body="{}" if method == "POST" else None, headers={KEY: known["cle"]})
            answered = line.getresponse().status == http.client.OK
        finally:
            line.close()
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        return None
    return f"http://127.0.0.1:{known['port']}/#cle={known['cle']}" if answered else None


def launch(memory: Path, *, browser: bool) -> int:
    session = memory / SESSION
    if address := _ask(session, "GET", "/api/etat?vu=0"):
        if browser:
            webbrowser.open(address)
        return 0
    server = Server(Gate(Settings.load(memory / "reglages.json")))
    own = json.dumps({"port": server.server_address[1], "cle": server.key})
    write_private(session, own)
    if browser:
        webbrowser.open(server.address)
    elif sys.stdout:
        print(server.address, flush=True)
    try:
        server.run()
    except KeyboardInterrupt:
        server.stopping.set()
    finally:
        if session.exists() and session.read_text(encoding="utf-8") == own:
            session.unlink()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m local_app", description="Gate, sur cet ordinateur.")
    parser.add_argument("action", nargs="?", choices=("ouvrir", "installer"), default="ouvrir")
    parser.add_argument("--sans-navigateur", action="store_true", help="écrire l'adresse au lieu d'ouvrir la page")
    args = parser.parse_args(argv)
    if args.action == "ouvrir":
        return launch(system.memory(), browser=not args.sans_navigateur)
    try:
        _ask(system.memory() / SESSION, "POST", "/api/quitter")  # the version being replaced must not stay open
        print(install.install())
    except install.InstallError as exc:
        print(f"Installation impossible : {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
