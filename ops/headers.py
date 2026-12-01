"""HTTP header rules of the demo, read from ui/vercel.json.

One parser serves both the local server (tools/serve_ui.py) and the live integrity check
(ops/integrity.py), so what is tested locally is exactly what is checked in production.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

UI_DIR = Path(__file__).resolve().parents[1] / "ui"
Rules = list[tuple[re.Pattern[str], list[tuple[str, str]]]]


def load_rules(config: Path = UI_DIR / "vercel.json") -> Rules:
    """Translate vercel.json header rules (path-to-regexp style used here) into Python regexes."""
    rules = json.loads(config.read_text(encoding="utf-8"))["headers"]
    out: Rules = []
    for rule in rules:
        pattern = "^" + rule["source"].replace("\\\\", "\\") + "$"
        out.append((re.compile(pattern), [(h["key"], h["value"]) for h in rule["headers"]]))
    return out


def headers_for(path: str, rules: Rules) -> dict[str, str]:
    """Later matching rules override earlier ones for the same header, as on Vercel."""
    out: dict[str, str] = {}
    for pattern, headers in rules:
        if pattern.match(path):
            out.update(dict(headers))
    return out
