"""Convert .xlsx files to Markdown using only the Python standard library.

An .xlsx is a zip archive of OOXML SpreadsheetML parts. Worksheets live in
xl/worksheets/sheetN.xml, their order/names come from xl/workbook.xml, and
string cells are interned in xl/sharedStrings.xml. This parser emits one
Markdown table per sheet.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from .base import ConversionResult

S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def qs(tag):
    return f"{{{S}}}{tag}"


def _col_to_index(col_letters: str) -> int:
    """Convert spreadsheet column letters (A, B, ..., AA) to a 0-based index."""
    idx = 0
    for ch in col_letters:
        idx = idx * 26 + (ord(ch.upper()) - ord("A") + 1)
    return idx - 1


def _split_ref(ref: str):
    """Split a cell ref like 'AB12' into (col_index, row_number)."""
    m = re.match(r"([A-Za-z]+)(\d+)", ref or "")
    if not m:
        return None, None
    return _col_to_index(m.group(1)), int(m.group(2))


def _load_shared_strings(z):
    """Return the shared-string table as a list of plain strings."""
    try:
        root = ET.fromstring(z.read("xl/sharedStrings.xml"))
    except KeyError:
        return []
    strings = []
    for si in root.findall(qs("si")):
        # A shared string is either a single <t> or several <r><t> runs.
        parts = [t.text or "" for t in si.iter(qs("t"))]
        strings.append("".join(parts))
    return strings


def _ordered_sheets(z):
    """Return [(sheet_name, worksheet_arcname)] in workbook order."""
    try:
        wb = ET.fromstring(z.read("xl/workbook.xml"))
    except KeyError:
        return []

    # Map r:id -> worksheet target via workbook rels.
    rels = {}
    try:
        rels_root = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        for rel in rels_root:
            rid = rel.get("Id")
            target = rel.get("Target", "")
            if target.startswith("/"):
                resolved = target.lstrip("/")
            else:
                resolved = "xl/" + target.lstrip("./")
            rels[rid] = resolved
    except KeyError:
        pass

    sheets = []
    sheets_el = wb.find(qs("sheets"))
    if sheets_el is None:
        return []
    for i, sheet in enumerate(sheets_el.findall(qs("sheet")), start=1):
        name = sheet.get("name", f"Sheet{i}")
        rid = sheet.get(f"{{{R}}}id")
        target = rels.get(rid)
        if target is None:
            target = f"xl/worksheets/sheet{i}.xml"
        sheets.append((name, target))
    return sheets


def _cell_value(c, shared):
    """Resolve the display string for a <c> cell element."""
    ctype = c.get("t", "n")
    if ctype == "inlineStr":
        is_el = c.find(qs("is"))
        if is_el is not None:
            return "".join(t.text or "" for t in is_el.iter(qs("t")))
        return ""
    v = c.find(qs("v"))
    raw = v.text if v is not None and v.text is not None else ""
    if ctype == "s":
        try:
            return shared[int(raw)]
        except (ValueError, IndexError):
            return ""
    if ctype == "b":
        return "TRUE" if raw == "1" else "FALSE"
    return raw


def _render_sheet(z, name, target, shared):
    """Render one worksheet to a list of Markdown blocks."""
    try:
        root = ET.fromstring(z.read(target))
    except KeyError:
        return []

    data = root.find(qs("sheetData"))
    if data is None:
        return [f"## {name}", "_(empty sheet)_"]

    # Build a sparse grid keyed by (row_number, col_index).
    grid: dict[tuple[int, int], str] = {}
    max_col = -1
    row_numbers: list[int] = []
    for row in data.findall(qs("row")):
        try:
            rnum = int(row.get("r"))
        except (TypeError, ValueError):
            rnum = (row_numbers[-1] + 1) if row_numbers else 1
        has_value = False
        for cidx, c in enumerate(row.findall(qs("c"))):
            col, _ = _split_ref(c.get("r", ""))
            if col is None:
                col = cidx
            text = _cell_value(c, shared).replace("\n", " ").replace("|", "\\|").strip()
            if text:
                grid[(rnum, col)] = text
                max_col = max(max_col, col)
                has_value = True
        if has_value:
            row_numbers.append(rnum)

    heading = f"## {name}"
    if not row_numbers or max_col < 0:
        return [heading, "_(empty sheet)_"]

    row_numbers = sorted(set(row_numbers))
    ncol = max_col + 1

    def row_cells(rnum):
        return [grid.get((rnum, col), "") for col in range(ncol)]

    lines = []
    first = row_numbers[0]
    lines.append("| " + " | ".join(row_cells(first)) + " |")
    lines.append("| " + " | ".join(["---"] * ncol) + " |")
    for rnum in row_numbers[1:]:
        lines.append("| " + " | ".join(row_cells(rnum)) + " |")

    return [heading, "\n".join(lines)]


def convert(path: Path) -> ConversionResult:
    """Convert an .xlsx file to a :class:`ConversionResult`."""
    all_blocks: list[str] = []
    with zipfile.ZipFile(path) as z:
        shared = _load_shared_strings(z)
        for name, target in _ordered_sheets(z):
            all_blocks.extend(_render_sheet(z, name, target, shared))

    md_lines: list[str] = []
    for block in all_blocks:
        if md_lines:
            md_lines.append("")
        md_lines.append(block)
    text = "\n".join(md_lines)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if text:
        text += "\n"

    return ConversionResult(markdown=text, media={})
