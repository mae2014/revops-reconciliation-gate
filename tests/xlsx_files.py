"""Write small .xlsx files by hand, so that every odd cell Excel can hold is written exactly."""

import zipfile
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE = "http://schemas.openxmlformats.org/package/2006/relationships"


class Cell:
    """A number with a format, or raw XML for what a test needs exactly."""

    def __init__(self, value="", code="General", *, struck=False, xml=None):
        self.value, self.code, self.struck, self.xml = value, code, struck, xml


def day(year, month, number, *, mac=False, code="dd/mm/yyyy"):
    return Cell((date(year, month, number) - (date(1904, 1, 1) if mac else date(1899, 12, 30))).days, code)


def letters(column):
    text = ""
    column += 1
    while column:
        column, left = divmod(column - 1, 26)
        text = chr(65 + left) + text
    return text


def book(path: Path, sheets, *, mac=False, hidden=(), merges=(), hidden_rows=(), replace=None):
    """`sheets`: name -> rows of str, int, float, None or Cell. `replace`: part -> bytes, or None to drop it."""
    styles, strings = [("General", False)], []

    def cell(value, ref):
        if value is None or value == "":
            return ""
        if isinstance(value, str):
            strings.append(value)
            return f'<c r="{ref}" t="s"><v>{len(strings) - 1}</v></c>'
        item = value if isinstance(value, Cell) else Cell(value)
        key = (item.code, item.struck)
        if key not in styles:
            styles.append(key)
        style = styles.index(key)
        if item.xml is not None:
            return item.xml.format(ref=ref, style=style)
        if isinstance(item.value, str):
            return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t>{escape(item.value)}</t></is></c>'
        return f'<c r="{ref}" s="{style}"><v>{item.value!r}</v></c>'

    parts = {}
    for number, rows in enumerate(sheets.values(), start=1):
        lines = "".join(
            f'<row r="{at}"{" hidden=" + quoteattr("1") if at in hidden_rows else ""}>'
            + "".join(cell(value, f"{letters(c)}{at}") for c, value in enumerate(row))
            + "</row>"
            for at, row in enumerate(rows, start=1)
        )
        merged = "".join(f'<mergeCell ref="{ref}"/>' for ref in merges)
        parts[f"xl/worksheets/sheet{number}.xml"] = (
            f'<worksheet xmlns="{MAIN}"><sheetData>{lines}</sheetData>'
            + (f"<mergeCells>{merged}</mergeCells>" if merged else "")
            + "</worksheet>"
        )
    listed = "".join(
        f'<sheet name={quoteattr(name)} sheetId="{i}" r:id="r{i}" state="{"hidden" if name in hidden else "visible"}"/>'
        for i, name in enumerate(sheets, start=1)
    )
    parts["xl/workbook.xml"] = (
        f'<workbook xmlns="{MAIN}" xmlns:r="{REL}"><workbookPr date1904="{int(mac)}"/>'
        f"<sheets>{listed}</sheets></workbook>"
    )
    links = [(f"r{i}", "worksheet", f"worksheets/sheet{i}.xml") for i in range(1, len(sheets) + 1)]
    links += [("rs", "sharedStrings", "/xl/sharedStrings.xml"), ("ry", "styles", "styles.xml")]
    for part, items in (
        ("xl/_rels/workbook.xml.rels", links),
        ("_rels/.rels", [("r1", "officeDocument", "xl/workbook.xml")]),
    ):
        inside = "".join(f'<Relationship Id="{i}" Type="{REL}/{kind}" Target="{target}"/>' for i, kind, target in items)
        parts[part] = f'<Relationships xmlns="{PACKAGE}">{inside}</Relationships>'
    texts = "".join(f'<si><t xml:space="preserve">{escape(text)}</t></si>' for text in strings)
    parts["xl/sharedStrings.xml"] = f'<sst xmlns="{MAIN}">{texts}</sst>'
    formats = "".join(
        f"<numFmt numFmtId={quoteattr(str(164 + i))} formatCode={quoteattr(c)}/>" for i, (c, _) in enumerate(styles)
    )
    cells = "".join(f'<xf numFmtId="{164 + i}" fontId="{int(struck)}"/>' for i, (_, struck) in enumerate(styles))
    parts["xl/styles.xml"] = (
        f'<styleSheet xmlns="{MAIN}"><numFmts>{formats}</numFmts><fonts><font/><font><strike/></font></fonts>'
        f"<cellXfs>{cells}</cellXfs></styleSheet>"
    )
    parts.update(replace or {})
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as packed:
        for name, content in parts.items():
            if content is not None:
                packed.writestr(name, content)
    return path
