"""Read the cells of an .xlsx workbook with the standard library. The rules are in docs/onboarding-files.md."""

from __future__ import annotations

import bisect
import posixpath
import re
import zipfile
import zlib
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Context, Decimal, InvalidOperation
from pathlib import Path
from types import TracebackType
from typing import Any
from xml.parsers import expat

from .convert import UnreadableError

SUFFIXES = (".xlsx", ".xlsm")
MAX_UNPACKED = 1024 * 1024 * 1024
MAX_PARTS = 10_000
MAX_COLUMNS = 16_384
CHUNK = 256 * 1024

DAMAGED = "classeur abîmé ou illisible ; ouvrez-le dans Excel et enregistrez-le à nouveau"
OLD_OR_LOCKED = "ancien format Excel, ou mot de passe ; enregistrez une copie en .xlsx, sans mot de passe"
STRUCK = "texte barré ; supprimez la ligne si elle ne compte plus, sinon retirez le trait"
NO_RESULT = "formule sans résultat ; ouvrez le fichier dans Excel et enregistrez-le"
TOO_LONG = "nombre de plus de 15 chiffres : Excel a perdu les derniers ; saisissez-le en texte"
MADE_UP = "ce numéro vient du format de la cellule ; écrivez-le en entier, en texte"
MERGED = "cellules fusionnées ; séparez-les et remplissez chaque ligne"

_DATES = {*range(14, 18), 22, *range(27, 32), 36, *range(50, 59)}  # built-in formats; 18 to 21 and 45 to 47 are times
_PERCENT = {9, 10}
_LITERAL = r'"[^"]*"|\\.|[-/ ]'
_PREFIXED = re.compile(rf"((?:{_LITERAL})*)(0+)")
_ESCAPED = re.compile(r"_x([0-9A-Fa-f]{4})_")
_REF = re.compile(r"\$?([A-Z]{1,3})\$?([0-9]{1,7})")
_FIFTEEN = Context(prec=15)

Merge = tuple[int, int, int, int]  # first line, first column, last line, last column


@dataclass(frozen=True, slots=True)
class Style:
    kind: str = ""  # "", date, percent, made_up
    prefix: str = ""
    digits: int = 0
    struck: bool = False


@dataclass(frozen=True, slots=True)
class Sheet:
    name: str
    part: str
    hidden: bool


def _local(name: str) -> str:
    return name.rpartition(":")[2]


def _column(letters: str) -> int:
    number = 0
    for letter in letters:
        number = number * 26 + ord(letter) - 64
    if number > MAX_COLUMNS:
        raise ValueError("column")
    return number - 1


def _place(ref: str) -> tuple[int, int]:
    hit = _REF.fullmatch(ref)
    if hit is None:
        raise ValueError("reference")
    return int(hit[2]), _column(hit[1])


def _true(raw: str | None) -> bool:
    return raw in ("1", "true")


# ---- Formats and numbers -------------------------------------------------------------------------------


def _unquoted(raw: str) -> str:
    return re.sub(r'"([^"]*)"|\\(.)', lambda m: m[1] if m[1] is not None else m[2], raw)


def style_of(code: str) -> Style:
    """What a number format changes in the meaning of a number. Only the part for positive numbers counts."""
    first = re.match(r'(?:"[^"]*"|\\.|[^;"\\])*', code)
    code = re.sub(r"\[[^\]]*\]|_.|\*.", "", first[0] if first else "")
    bare = re.sub(r'"[^"]*"|\\.', "", code).lower()
    if re.search("[dy]", bare) or ("m" in bare and not re.search("[hs]", bare)):
        return Style("date")
    if "%" in bare:
        return Style("percent")
    if hit := _PREFIXED.fullmatch(code):
        return Style(prefix=_unquoted(hit[1]), digits=len(hit[2]))
    if not re.search("[.,]", bare) and re.search("[0#?]|general", bare):
        head, *parts = re.split("(?:[0#?]|[Gg]eneral)+", code)
        if re.search(r"\w", _unquoted(head)) or any(_unquoted(part).strip() for part in parts[:-1]):
            return Style("made_up")
    return Style()


def _plain_number(value: Decimal) -> str:
    text = format(_FIFTEEN.plus(value).normalize(), "f")
    if re.fullmatch(r"-?[0-9]{1,3}\.[0-9]{3}", text):
        return text + "0"  # 1.234 from a cell is a decimal; as text it could be 1234
    return "0" if text == "-0" else text


def number_text(raw: str, style: Style, *, mac: bool) -> tuple[str, str]:
    """The text of a number, and why it cannot be used. One of the two is empty."""
    value = Decimal(raw)
    if not value.is_finite():
        raise ValueError("number")
    if abs(value) >= Decimal(10) ** 15:
        return "", TOO_LONG
    if style.kind == "date" and (0 if mac else 61) <= value < 2_958_466:
        day = datetime(1904, 1, 1) if mac else datetime(1899, 12, 30)  # noqa: DTZ001 - a cell has no time zone
        seconds = min(round((value % 1) * 86_400), 86_399)
        moment = day + timedelta(days=int(value), seconds=seconds)
        return moment.isoformat() if seconds else moment.date().isoformat(), ""
    if style.kind == "percent":
        return _plain_number(value * 100) + "%", ""
    if style.kind == "made_up":
        return "", MADE_UP
    if style.digits and value >= 0 and value == int(value) and (style.prefix or style.digits > 1):
        return f"{style.prefix}{int(value):0{style.digits}d}", ""
    return _plain_number(value), ""


# ---- XML -----------------------------------------------------------------------------------------------


class _Xml:
    """A streaming parser that refuses any document type, hence any entity."""

    def __init__(self) -> None:
        self.parser = expat.ParserCreate()
        self.parser.buffer_text = True
        self.parser.StartDoctypeDeclHandler = self._refuse
        self.parser.StartElementHandler = lambda name, attrs: self.start(_local(name), attrs)
        self.parser.EndElementHandler = lambda name: self.end(_local(name))
        self.parser.CharacterDataHandler = self.text

    def _refuse(self, *_: Any) -> None:
        raise UnreadableError(DAMAGED)

    def start(self, name: str, attrs: dict[str, str]) -> None: ...

    def end(self, name: str) -> None: ...

    def text(self, data: str) -> None: ...


class _Elements(_Xml):
    """Small parts: every element with its path and attributes."""

    def __init__(self) -> None:
        super().__init__()
        self.path: list[str] = []
        self.found: list[tuple[str, dict[str, str]]] = []

    def start(self, name: str, attrs: dict[str, str]) -> None:
        self.path.append(name)
        self.found.append(("/".join(self.path), {_local(k): v for k, v in attrs.items()}))

    def end(self, name: str) -> None:
        self.path.pop()


class _Strings(_Xml):
    """The texts shared by all cells. Phonetic guides are not part of the text."""

    def __init__(self) -> None:
        super().__init__()
        self.values: list[str] = []
        self.parts: list[str] = []
        self.keep = self.phonetic = False

    def start(self, name: str, attrs: dict[str, str]) -> None:
        if name == "si":
            self.parts = []
        elif name == "rPh":
            self.phonetic = True
        elif name == "t":
            self.keep = not self.phonetic

    def end(self, name: str) -> None:
        if name == "si":
            self.values.append(_clean("".join(self.parts)))
        elif name == "rPh":
            self.phonetic = False
        elif name == "t":
            self.keep = False

    def text(self, data: str) -> None:
        if self.keep:
            self.parts.append(data)


def _clean(raw: str) -> str:
    return _ESCAPED.sub(lambda m: chr(int(m[1], 16)), raw)


@dataclass(slots=True)
class _Line:
    number: int
    cells: dict[int, str]
    broken: dict[int, str]


class _Cells(_Xml):
    """The lines of one sheet, ready as soon as their end is read."""

    def __init__(self, book: Workbook) -> None:
        super().__init__()
        self.book = book
        self.ready: list[_Line] = []
        self.merges: list[Merge] = []
        self.hidden = 0
        self.line = _Line(0, {}, {})
        self.column = -1
        self.is_hidden = self.keep = self.phonetic = self.formula = False
        self.kind = ""
        self.style = Style()
        self.parts: list[str] = []

    def start(self, name: str, attrs: dict[str, str]) -> None:
        if name == "c":
            self.column = _place(attrs["r"])[1] if "r" in attrs else self.column + 1
            self.kind, self.parts, self.formula = attrs.get("t", "n"), [], False
            self.style = self.book.styles[int(attrs["s"])] if "s" in attrs and self.book.styles else Style()
        elif name in ("v", "t"):
            self.keep = not self.phonetic
        elif name == "f":
            self.formula = True
        elif name == "rPh":
            self.phonetic = True
        elif name == "row":
            number = int(attrs["r"]) if "r" in attrs else self.line.number + 1
            if number <= self.line.number:
                raise ValueError("order of lines")
            self.line, self.column, self.is_hidden = _Line(number, {}, {}), -1, _true(attrs.get("hidden"))
        elif name == "mergeCell":
            first, _, last = attrs["ref"].partition(":")
            self.merges.append((*_place(first), *_place(last or first)))

    def end(self, name: str) -> None:
        if name in ("v", "t"):
            self.keep = False
        elif name == "rPh":
            self.phonetic = False
        elif name == "c":
            self.close()
        elif name == "row" and (self.line.cells or self.line.broken):
            self.ready.append(self.line)
            self.hidden += self.is_hidden

    def text(self, data: str) -> None:
        if self.keep:
            self.parts.append(data)

    def close(self) -> None:
        text, why = self.read("".join(self.parts))
        if self.style.struck and text.strip():
            text, why = "", STRUCK
        if why:
            self.line.broken[self.column] = why
        elif text.strip():
            self.line.cells[self.column] = text

    def read(self, raw: str) -> tuple[str, str]:
        if self.kind == "s":
            return (self.book.strings[int(raw)] if raw else ""), ""
        if self.kind in ("str", "inlineStr", "d"):
            return _clean(raw), ""
        if self.kind == "b":
            return "VRAI" if _true(raw) else "FAUX", ""
        if self.kind == "e":
            return "", "erreur Excel dans la cellule ; corrigez la formule ou écrivez la valeur"
        if not raw.strip():
            return "", NO_RESULT if self.formula else ""
        return number_text(raw.strip(), self.style, mac=self.book.mac)


# ---- The workbook --------------------------------------------------------------------------------------


class Workbook:
    """Open with `with`. Anything wrong in the file is an UnreadableError, never another exception."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.strings: list[str] = []
        self.styles: list[Style] = []
        self.sheets: list[Sheet] = []
        self.mac = False

    def __enter__(self) -> Workbook:
        with self.path.open("rb") as handle:
            if handle.read(4) == b"\xd0\xcf\x11\xe0":
                raise UnreadableError(OLD_OR_LOCKED)
        with _readable():
            self.zip = zipfile.ZipFile(self.path)
        try:
            with _readable():
                self._open()
        except BaseException:
            self.zip.close()
            raise
        return self

    def __exit__(self, kind: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None) -> None:
        self.zip.close()

    def _open(self) -> None:
        parts = self.zip.infolist()
        if len(parts) > MAX_PARTS or sum(p.file_size for p in parts) > MAX_UNPACKED:
            raise UnreadableError("classeur trop gros une fois ouvert")
        main = next(target for kind, target in self._links("").values() if kind == "officeDocument")
        links = self._links(main)
        for kind, target in links.values():
            if kind == "sharedStrings":
                shared = _Strings()
                self._parse(target, shared)
                self.strings = shared.values
            elif kind == "styles":
                self.styles = self._read_styles(target)
        for path, attrs in self._elements(main):
            if path == "workbook/workbookPr":
                self.mac = _true(attrs.get("date1904"))
            elif path == "workbook/sheets/sheet" and links[attrs["id"]][0] == "worksheet":
                hidden = attrs.get("state", "visible") != "visible"
                self.sheets.append(Sheet(attrs["name"], links[attrs["id"]][1], hidden))

    def _links(self, part: str) -> dict[str, tuple[str, str]]:
        folder, name = posixpath.split(part)
        return {
            a["Id"]: (a["Type"].rpartition("/")[2], posixpath.normpath(posixpath.join("/", folder, a["Target"]))[1:])
            for path, a in self._elements(posixpath.join(folder, "_rels", f"{name}.rels"))
            if path == "Relationships/Relationship"
        }

    def _elements(self, part: str) -> list[tuple[str, dict[str, str]]]:
        found = _Elements()
        self._parse(part, found)
        return found.found

    def _parse(self, part: str, into: _Xml) -> None:
        for _ in self._feed(part, into):
            pass

    def _feed(self, part: str, into: _Xml) -> Iterator[None]:
        with self.zip.open(part) as handle:
            while chunk := handle.read(CHUNK):
                into.parser.Parse(chunk, False)
                yield
        into.parser.Parse(b"", True)
        yield

    def _read_styles(self, part: str) -> list[Style]:
        codes: dict[int, str] = {}
        struck: list[bool] = []
        styles: list[Style] = []
        for path, attrs in self._elements(part):
            if path == "styleSheet/numFmts/numFmt":
                codes[int(attrs["numFmtId"])] = attrs["formatCode"]
            elif path == "styleSheet/fonts/font":
                struck.append(False)
            elif path == "styleSheet/fonts/font/strike":
                struck[-1] = attrs.get("val", "1") in ("1", "true")
            elif path == "styleSheet/cellXfs/xf":
                number, font = int(attrs.get("numFmtId", "0")), int(attrs.get("fontId", "0"))
                known = Style("date" if number in _DATES else "percent" if number in _PERCENT else "")
                style = style_of(codes[number]) if number in codes else known
                styles.append(Style(style.kind, style.prefix, style.digits, bool(struck) and struck[font]))
        return styles


class _readable:  # noqa: N801 - used as a `with` statement
    """Every way a damaged file can fail, as one message without a path or a value."""

    def __enter__(self) -> None: ...

    def __exit__(self, kind: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None) -> None:
        if isinstance(exc, UnreadableError):
            return
        if isinstance(
            exc,
            zipfile.BadZipFile
            | zlib.error
            | expat.ExpatError
            | InvalidOperation
            | LookupError
            | ValueError
            | RuntimeError  # a protected part
            | NotImplementedError
            | EOFError
            | StopIteration
            | OSError,  # a damaged index can point before the start of the file
        ) and not isinstance(exc, PermissionError):
            raise UnreadableError(DAMAGED) from exc


class SheetReader:
    """The lines of a sheet with the interface of `csv.reader`: an iterator of lists and `line_num`."""

    def __init__(self, book: Workbook, sheet: Sheet) -> None:
        self.cells = _Cells(book)
        self.line_num = 0
        self.width = 0  # 0 until the header is known: then each line has one cell per column of the header
        self.broken: dict[int, str] = {}  # column -> why, on the current line
        self.lines = self._lines(book, sheet)

    def _lines(self, book: Workbook, sheet: Sheet) -> Iterator[_Line]:
        with _readable():
            for _ in book._feed(sheet.part, self.cells):
                ready, self.cells.ready = self.cells.ready, []
                yield from ready

    def __iter__(self) -> SheetReader:
        return self

    def __next__(self) -> list[str]:
        line = next(self.lines)
        self.line_num, self.broken = line.number, line.broken
        width = self.width or max([*line.cells, *line.broken]) + 1
        return [line.cells.get(i, "") for i in range(width)]

    def under_merge(self, lines: list[int], columns: set[int]) -> Iterator[tuple[int, int]]:
        """Positions in `lines`, with the column, of the cells that a merged range leaves empty. Call at the end."""
        for top, left, bottom, right in self.cells.merges:
            inside = [c for c in columns if left <= c <= right]
            if not inside:
                continue
            for at in range(bisect.bisect_left(lines, top), bisect.bisect_right(lines, bottom)):
                yield from ((at, c) for c in inside if (lines[at], c) != (top, left))
