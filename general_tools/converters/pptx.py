"""Convert .pptx files to Markdown using only the Python standard library.

A .pptx is a zip archive of OOXML PresentationML parts. Slides live in
ppt/slides/slideN.xml and their order is defined by ppt/presentation.xml.
This parser emits one Markdown section per slide, rendering shape text as
paragraphs/bullets, tables, embedded images, and speaker notes.
"""

from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from . import omml
from .base import MEDIA_TOKEN, ConversionResult

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def qa(tag):
    return f"{{{A}}}{tag}"


def qp(tag):
    return f"{{{P}}}{tag}"


def _load_rels(z, part_path):
    """Map relationship id -> (resolved_arcname, type) for a given part.

    ``part_path`` is the archive path of the part whose rels we want, e.g.
    ``ppt/slides/slide1.xml``. Targets are resolved relative to that part.
    """
    base_dir = os.path.dirname(part_path)
    rels_path = f"{base_dir}/_rels/{os.path.basename(part_path)}.rels"
    rels = {}
    try:
        data = z.read(rels_path)
    except KeyError:
        return rels
    root = ET.fromstring(data)
    for rel in root:
        rid = rel.get("Id")
        target = rel.get("Target", "")
        rtype = rel.get("Type", "")
        mode = rel.get("TargetMode", "")
        if mode == "External":
            resolved = target
        else:
            resolved = os.path.normpath(os.path.join(base_dir, target)).replace("\\", "/")
        rels[rid] = (resolved, rtype)
    return rels


def _ordered_slide_parts(z):
    """Return slide archive paths in presentation order."""
    try:
        pres = ET.fromstring(z.read("ppt/presentation.xml"))
    except KeyError:
        pres = None

    if pres is not None:
        rels = _load_rels(z, "ppt/presentation.xml")
        lst = pres.find(qp("sldIdLst"))
        if lst is not None:
            ordered = []
            for sld in lst.findall(qp("sldId")):
                rid = sld.get(f"{{{R}}}id")
                if rid and rid in rels:
                    ordered.append(rels[rid][0])
            if ordered:
                return ordered

    # Fallback: numeric sort of slide files.
    names = [
        n for n in z.namelist()
        if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)
    ]
    names.sort(key=lambda n: int(re.search(r"(\d+)\.xml$", n).group(1)))
    return names


def _para_to_text(para):
    """Render an <a:p> drawing paragraph to inline Markdown (bold/italic)."""
    parts = []
    for child in para:
        tag = child.tag
        if tag == qa("r"):
            t_el = child.find(qa("t"))
            text = t_el.text if t_el is not None and t_el.text else ""
            if not text:
                continue
            rpr = child.find(qa("rPr"))
            bold = italic = False
            if rpr is not None:
                bold = rpr.get("b") in ("1", "true")
                italic = rpr.get("i") in ("1", "true")
            core = text
            if bold:
                core = f"**{core}**"
            if italic:
                core = f"*{core}*"
            parts.append(core)
        elif tag == qa("br"):
            parts.append("\n")
        elif tag == qa("fld"):
            t_el = child.find(qa("t"))
            if t_el is not None and t_el.text:
                parts.append(t_el.text)
        else:
            # Equations are OMML, usually wrapped in mc:AlternateContent/a14:m.
            om = omml.first_omath(child)
            if om is not None:
                latex = omml.to_latex(om)
                if latex:
                    # Space-separate adjacent inline equations so their `$`
                    # delimiters don't fuse into a display-math `$$`.
                    if parts and parts[-1].endswith("$"):
                        parts.append(" ")
                    parts.append(f"${latex}$")
    return "".join(parts)


def _para_level(para):
    ppr = para.find(qa("pPr"))
    if ppr is None:
        return 0
    try:
        return int(ppr.get("lvl", "0"))
    except ValueError:
        return 0


def _txbody_paragraphs(txbody):
    """Yield (level, text) for each non-empty paragraph in a <p:txBody>."""
    result = []
    for para in txbody.findall(qa("p")):
        text = _para_to_text(para).strip()
        if text:
            result.append((_para_level(para), text))
    return result


def _render_table(tbl):
    """Render an <a:tbl> to a Markdown table."""
    rows = []
    for tr in tbl.findall(qa("tr")):
        cells = []
        for tc in tr.findall(qa("tc")):
            texts = []
            txbody = tc.find(qa("txBody"))
            if txbody is not None:
                for _, t in _txbody_paragraphs(txbody):
                    texts.append(t)
            cell = " ".join(texts).replace("\n", " ").replace("|", "\\|")
            cells.append(cell)
        rows.append(cells)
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


def _collect_images(node, rels, images):
    """Return Markdown image tags for blips under ``node`` and record media."""
    tags = []
    for blip in node.iter(qa("blip")):
        embed = blip.get(f"{{{R}}}embed") or blip.get("embed")
        if embed and embed in rels:
            target = rels[embed][0]
            name = os.path.basename(target)
            images.add(target)
            tags.append(f"![{name}]({MEDIA_TOKEN}/{name})")
    return tags


def _notes_text(z, slide_rels):
    """Return speaker-notes text for a slide, if any."""
    notes_path = None
    for target, rtype in slide_rels.values():
        if rtype.endswith("/notesSlide"):
            notes_path = target
            break
    if not notes_path:
        return []
    try:
        root = ET.fromstring(z.read(notes_path))
    except KeyError:
        return []
    # Shape text bodies are <p:txBody>; accept the <a:txBody> spelling too,
    # mirroring the slide renderer. Walk in document order to avoid duplicates.
    lines = []
    for el in root.iter():
        if el.tag in (qp("txBody"), qa("txBody")):
            for _, t in _txbody_paragraphs(el):
                lines.append(t)
    return lines


def _render_slide(z, slide_path, sindex, images):
    """Render one slide to a list of Markdown blocks."""
    root = ET.fromstring(z.read(slide_path))
    rels = _load_rels(z, slide_path)
    blocks = [f"## Slide {sindex}"]

    tree = root.find(qp("cSld"))
    sptree = tree.find(qp("spTree")) if tree is not None else None
    if sptree is not None:
        for shape in list(sptree):
            local = shape.tag.split("}")[-1]
            if local == "sp":
                txbody = shape.find(qp("txBody"))
                if txbody is None:
                    txbody = shape.find(qa("txBody"))
                if txbody is not None:
                    for lvl, text in _txbody_paragraphs(txbody):
                        if lvl > 0:
                            blocks.append("  " * (lvl - 1) + f"- {text}")
                        else:
                            blocks.append(text)
            elif local == "graphicFrame":
                for tbl in shape.iter(qa("tbl")):
                    rendered = _render_table(tbl)
                    if rendered:
                        blocks.append(rendered)
            elif local in ("pic", "grpSp"):
                blocks.extend(_collect_images(shape, rels, images))

    notes = _notes_text(z, rels)
    if notes:
        blocks.append("**Notes:**")
        blocks.extend(notes)

    return blocks


def convert(path: Path) -> ConversionResult:
    """Convert a .pptx file to a :class:`ConversionResult`."""
    images: set[str] = set()
    all_blocks: list[str] = []

    with zipfile.ZipFile(path) as z:
        slide_parts = _ordered_slide_parts(z)
        for sindex, slide_path in enumerate(slide_parts, start=1):
            try:
                all_blocks.extend(_render_slide(z, slide_path, sindex, images))
            except (KeyError, ET.ParseError):
                continue

        media: dict[str, bytes] = {}
        for target in images:
            try:
                media[os.path.basename(target)] = z.read(target)
            except KeyError:
                continue

    md_lines: list[str] = []
    for block in all_blocks:
        if md_lines:
            md_lines.append("")
        md_lines.append(block)
    text = "\n".join(md_lines)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if text:
        text += "\n"

    return ConversionResult(markdown=text, media=media)
