"""Convert one cell or one file's text to the contract's format, or say why it cannot be done safely."""

from __future__ import annotations

import re
from collections.abc import Iterable

from .catalogue import WORDS, choices, plain

SPACES = str.maketrans("", "", " \u00a0\u202f\u2009'\u2019")
_GROUPED_SPACES = re.compile(r"-?[0-9]{1,3}([ \u00a0\u202f\u2009'\u2019][0-9]{3})+([.,][0-9]+)?|-?[0-9]+([.,][0-9]+)?")
_ISO = re.compile(r"([0-9]{4})-([0-9]{1,2})-([0-9]{1,2})([T ].*)?")
_SLASH = re.compile(r"([0-9]{1,2})[/.-]([0-9]{1,2})[/.-]([0-9]{4})([T ].*)?")

DAY_FIRST, MONTH_FIRST, CONFLICT = "jma", "mja", "conflit"
WHICH_FIRST = "impossible de savoir si le jour ou le mois vient en premier"


class UnreadableError(ValueError):
    """A cell that has no reading, or more than one. The message is for the client."""


def amount(raw: str) -> str:
    """`1 234,56`, `1.234,56`, `1,234.56` or `1234.56`. A lone separator before three digits is ambiguous."""
    text = raw.replace("€", "").strip()
    if re.fullmatch(r"-?[0-9]{1,3}([.,][0-9]{3})+[.,][0-9]+", text):
        groups, decimals = re.split(r"[.,](?=[0-9]+$)", text)
        inner, last = set(groups) & {".", ","}, text[len(groups)]
        if len(inner) == 1 and last not in inner:
            return groups.replace(inner.pop(), "") + "." + decimals
        if inner == {last}:  # 1.234.567: the same mark throughout can only group thousands
            return _same_mark(text, last)
        raise UnreadableError("nombre illisible")
    if not _GROUPED_SPACES.fullmatch(text):
        raise UnreadableError("nombre illisible ; écrivez par exemple 1234,56")
    bare = text.translate(SPACES)
    grouped_with_spaces = bare != text
    if not grouped_with_spaces and re.fullmatch(r"-?[1-9][0-9]{0,2}[.,][0-9]{3}", bare):
        whole, part = re.split(r"[.,]", bare)
        raise UnreadableError(f"deux lectures possibles : {whole}{part} ou {whole},{part}. Écrivez {whole}{part},00")
    return bare.replace(",", ".")


def _same_mark(text: str, mark: str) -> str:
    if len(text.rsplit(mark, 1)[1]) != 3:
        raise UnreadableError("nombre illisible")
    return text.replace(mark, "")


def number(raw: str) -> str:
    """A rate, a percentage or a count: a comma or a dot is always the decimal mark."""
    text = raw.replace("%", "").strip().replace(",", ".")
    if not re.fullmatch(r"-?[0-9]+(\.[0-9]+)?", text):
        raise UnreadableError("nombre illisible ; écrivez par exemple 12,5")
    return text


def day_order(values: Iterable[str]) -> str | None:
    """Which of day and month comes first, only when the file itself proves it."""
    first, second = False, False
    for value in values:
        if hit := _SLASH.fullmatch(value.strip()):
            first |= int(hit[1]) > 12
            second |= int(hit[2]) > 12
    if first and second:
        return CONFLICT
    return DAY_FIRST if first else MONTH_FIRST if second else None


def swapped(values: Iterable[str]) -> bool:
    """The trace Excel leaves when it read day and month in the wrong order: see docs/onboarding-files.md."""
    texts, real = [], []
    for value in values:
        if hit := _SLASH.fullmatch(value.strip()):
            texts.append(max(int(hit[1]), int(hit[2])) > 12)
        elif hit := _ISO.fullmatch(value.strip()):
            real.append(int(hit[3]) <= 12)
    return bool(texts and real) and all(texts) and all(real)


SWAPPED = "cette colonne mélange du texte et de vraies dates : Excel a pu inverser jour et mois ; refaites l'export"


def is_slash_date(raw: str) -> bool:
    return _SLASH.fullmatch(raw.strip()) is not None


def iso_date(raw: str, order: str | None) -> str:
    """ISO text for the engine, which still checks that the day exists."""
    text = raw.strip()
    if hit := _ISO.fullmatch(text):
        return f"{hit[1]}-{hit[2]:0>2}-{hit[3]:0>2}"
    hit = _SLASH.fullmatch(text)
    if not hit:
        raise UnreadableError("date illisible ; écrivez par exemple 30/11/2026")
    if order == CONFLICT:
        raise UnreadableError("ce fichier mélange jour/mois et mois/jour ; utilisez un seul ordre")
    if order is None:
        raise UnreadableError(f"{WHICH_FIRST} ; ajoutez --dates jma ou mja")
    day, month = (hit[1], hit[2]) if order == DAY_FIRST else (hit[2], hit[1])
    return f"{hit[3]}-{month:0>2}-{day:0>2}"


def has_time(raw: str) -> bool:
    hit = _ISO.fullmatch(raw.strip()) or _SLASH.fullmatch(raw.strip())
    return hit is not None and bool(hit[4])


def word(raw: str, key: str) -> str:
    wanted = plain(raw)
    for canonical, aliases in WORDS[key].items():
        if wanted in {plain(canonical), *(plain(a) for a in aliases)}:
            return canonical
    raise UnreadableError(f"mot non reconnu ; choisissez : {choices(key)}")
