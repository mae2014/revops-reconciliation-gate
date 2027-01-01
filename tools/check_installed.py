"""After the icon was opened: wait for the installed application, read the example through it, then stop it."""

from __future__ import annotations

import http.client
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # run as a script
    sys.path.insert(0, str(ROOT))

from local_app import system  # noqa: E402
from local_app.server import KEY  # noqa: E402


def ask(port: int, key: str, method: str, path: str) -> dict[str, object]:
    line = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    line.request(method, path, body="{}" if method == "POST" else None, headers={KEY: key})
    answer = line.getresponse()
    found: dict[str, object] = json.loads(answer.read())
    if answer.status != http.client.OK:
        raise SystemExit(f"{path}: {answer.status} {found}")
    return found


def main(patience: float = 60) -> None:
    session = system.memory() / "session.json"
    end = time.monotonic() + patience
    while not session.exists():
        if time.monotonic() > end:
            raise SystemExit("the icon started nothing")
        time.sleep(0.2)
    known = json.loads(session.read_text(encoding="utf-8"))
    port, key = known["port"], known["cle"]
    ask(port, key, "POST", "/api/exemple")
    while (view := ask(port, key, "GET", "/api/etat")).get("etape") != "resultat":
        if time.monotonic() > end:
            raise SystemExit(f"no result: {view}")
        time.sleep(0.2)
    causes = view["causes"]
    if not isinstance(causes, list) or sum(c["nombre"] for c in causes) != 22:
        raise SystemExit("the example does not give its 22 findings")
    ask(port, key, "POST", "/api/quitter")
    print("installed application: started by its icon, 22 findings on the example, stopped")


if __name__ == "__main__":
    main()
