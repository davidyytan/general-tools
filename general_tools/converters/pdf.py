"""Convert .pdf files to Markdown using PyMuPDF (``pymupdf`` / ``fitz``).

PDFs are layout-driven, not semantic, so this parser walks each page in
reading order and emits:

- ``## Page {n}`` heading per page
- text blocks as paragraphs
- detected tables (``page.find_tables()``) as Markdown tables
- embedded raster images, referenced via ``MEDIA_TOKEN`` and returned in
  :attr:`ConversionResult.media`
"""

from __future__ import annotations

import re
from pathlib import Path

import pymupdf

# Silence pymupdf 1.27+'s "Consider using the pymupdf_layout package" notice on
# first table-extraction call. The helper is a no-op on older versions.
if hasattr(pymupdf, "no_recommend_layout"):
    pymupdf.no_recommend_layout()

from .base import MEDIA_TOKEN, ConversionResult


def _render_table(rows: list[list[str]]) -> str:
    """Render a 2-D list of cells as a Markdown table; empty input → ''."""
    rows = [[(c or "").replace("\n", " ").replace("|", "\\|").strip() for c in r] for r in rows]
    rows = [r for r in rows if any(c for c in r)]
    if not rows:
        return ""
    ncol = max(len(r) for r in rows)
    rows = [r + [""] * (ncol - len(r)) for r in rows]
    lines = [
        "| " + " | ".join(rows[0]) + " |",
        "| " + " | ".join(["---"] * ncol) + " |",
    ]
    for r in rows[1:]:
        lines.append("| " + " | ".join(r) + " |")
    return "\n".join(lines)


def _extract_tables(page) -> tuple[list[str], list[tuple[float, float, float, float]]]:
    """Return (rendered_tables, table_bboxes) for a page.

    bboxes are returned so the caller can suppress the same text when emitting
    block text (otherwise table content would be duplicated).
    """
    try:
        finder = page.find_tables()
    except Exception:
        return [], []
    rendered: list[str] = []
    bboxes: list[tuple[float, float, float, float]] = []
    for tbl in finder.tables:
        try:
            data = tbl.extract()
        except Exception:
            continue
        md = _render_table(data)
        if md:
            rendered.append(md)
            bboxes.append(tuple(tbl.bbox))
    return rendered, bboxes


def _bbox_overlaps(a, b) -> bool:
    """True if two (x0, y0, x1, y1) bboxes overlap."""
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def _extract_text_blocks(page, table_bboxes) -> list[str]:
    """Yield text blocks in reading order, skipping ones inside table bboxes."""
    blocks = page.get_text("blocks") or []
    # blocks: (x0, y0, x1, y1, text, block_no, block_type)
    out: list[str] = []
    for b in blocks:
        if len(b) < 7:
            continue
        x0, y0, x1, y1, text, _bno, btype = b[:7]
        if btype != 0:  # 0 = text, 1 = image
            continue
        if not text or not text.strip():
            continue
        bbox = (x0, y0, x1, y1)
        if any(_bbox_overlaps(bbox, tb) for tb in table_bboxes):
            continue
        # Collapse internal whitespace runs but keep paragraph breaks.
        cleaned = re.sub(r"[ \t]+", " ", text).strip()
        out.append(cleaned)
    return out


def _extract_images(doc, page, page_index: int, media: dict[str, bytes]) -> list[str]:
    """Save embedded images on a page and return Markdown image tags for them."""
    tags: list[str] = []
    for img_index, info in enumerate(page.get_images(full=True), start=1):
        xref = info[0]
        try:
            pix = pymupdf.Pixmap(doc, xref)
        except Exception:
            continue
        # Convert CMYK / non-RGB to RGB so the PNG bytes are universally usable.
        if pix.n - pix.alpha >= 4:
            pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
        try:
            data = pix.tobytes("png")
        except Exception:
            continue
        name = f"page{page_index}-img{img_index}.png"
        media[name] = data
        tags.append(f"![{name}]({MEDIA_TOKEN}/{name})")
    return tags


def convert(path: Path) -> ConversionResult:
    """Convert a .pdf file to a :class:`ConversionResult`."""
    blocks: list[str] = []
    media: dict[str, bytes] = {}

    with pymupdf.open(path) as doc:
        for page_index, page in enumerate(doc, start=1):
            blocks.append(f"## Page {page_index}")
            tables, table_bboxes = _extract_tables(page)
            text_blocks = _extract_text_blocks(page, table_bboxes)
            blocks.extend(text_blocks)
            blocks.extend(tables)
            blocks.extend(_extract_images(doc, page, page_index, media))

    md_lines: list[str] = []
    for block in blocks:
        if md_lines:
            md_lines.append("")
        md_lines.append(block)
    text = "\n".join(md_lines)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if text:
        text += "\n"

    return ConversionResult(markdown=text, media=media)
