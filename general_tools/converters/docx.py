"""Convert .docx files to Markdown using only the Python standard library.

A .docx is a zip archive whose main content is word/document.xml (OOXML).
This parser walks the XML and emits Markdown for paragraphs, headings,
bold/italic runs, hyperlinks, lists, tables and embedded images.
"""

from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from . import omml
from .base import MEDIA_TOKEN, ConversionResult

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"


def q(tag):
    return f"{{{W}}}{tag}"


# Track-change wrappers. Insertions and moves-to are descended into so their
# contained runs are emitted; deletions and moves-from are skipped entirely.
# Together this implements "accept all changes" semantics, including the
# nested case <w:ins><w:del>…</w:del></w:ins> (text inserted then deleted →
# dropped).
_REVISION_KEEP = frozenset({q("ins"), q("moveTo")})
_REVISION_DROP = frozenset({q("del"), q("moveFrom")})


def iter_revised(node):
    """Yield children of ``node`` with track-changes revisions resolved.

    Insertion wrappers are transparently descended into; deletion wrappers
    are skipped along with their subtrees. Non-revision children are yielded
    as-is and are not recursed into (callers handle their own structure).
    """
    for child in node:
        tag = child.tag
        if tag in _REVISION_KEEP:
            yield from iter_revised(child)
        elif tag in _REVISION_DROP:
            continue
        else:
            yield child


def load_rels(z):
    """Map relationship id -> (target, type) from document.xml.rels."""
    rels = {}
    try:
        data = z.read("word/_rels/document.xml.rels")
    except KeyError:
        return rels
    root = ET.fromstring(data)
    for rel in root:
        rid = rel.get("Id")
        target = rel.get("Target")
        rtype = rel.get("Type", "")
        rels[rid] = (target, rtype)
    return rels


def run_text(run):
    """Extract text from a <w:r> run, including tabs/breaks."""
    parts = []
    for el in run.iter():
        tag = el.tag
        if tag == q("t"):
            parts.append(el.text or "")
        elif tag == q("tab"):
            parts.append("\t")
        elif tag == q("br") or tag == q("cr"):
            parts.append("\n")
    return "".join(parts)


def run_props(run):
    """Return (bold, italic) for a run."""
    rpr = run.find(q("rPr"))
    bold = italic = False
    if rpr is not None:
        b = rpr.find(q("b"))
        if b is not None and b.get(q("val"), "true") not in ("false", "0"):
            bold = True
        i = rpr.find(q("i"))
        if i is not None and i.get(q("val"), "true") not in ("false", "0"):
            italic = True
    return bold, italic


def emit_segment(text, bold, italic):
    """Wrap text in Markdown emphasis markers, keeping whitespace outside."""
    if not text or not (bold or italic):
        return text
    lead = text[: len(text) - len(text.lstrip())]
    trail = text[len(text.rstrip()) :]
    core = text.strip()
    if not core:
        return text
    if bold:
        core = f"**{core}**"
    if italic:
        core = f"*{core}*"
    return f"{lead}{core}{trail}"


def para_text(p, rels, images):
    """Render the inline content of a <w:p> paragraph to Markdown.

    Consecutive text runs sharing the same bold/italic state are merged so
    that Word's run-splitting doesn't produce ``**A****B**`` artifacts.
    """
    segments = []

    def add_run(run):
        img = run_image(run, rels, images)
        if img is not None:
            segments.append({"raw": img})
            return
        text = run_text(run)
        if not text:
            return
        bold, italic = run_props(run)
        segments.append({"text": text, "bold": bold, "italic": italic})

    for child in iter_revised(p):
        tag = child.tag
        if tag == q("r"):
            add_run(child)
        elif tag == omml.qm("oMathPara"):
            latex = omml.to_latex(child)
            if latex:
                segments.append({"raw": f"$${latex}$$"})
        elif tag == omml.qm("oMath"):
            latex = omml.to_latex(child)
            if latex:
                segments.append({"raw": f"${latex}$"})
        elif tag == q("hyperlink"):
            inner_runs = []
            for r in iter_revised(child):
                if r.tag != q("r"):
                    continue
                img = run_image(r, rels, images)
                inner_runs.append(img if img is not None else run_text(r))
            inner = "".join(inner_runs)
            # The hyperlink target lives in r:id (relationships namespace); fall
            # back to the w: namespace just in case a producer omits the prefix.
            rid = child.get(f"{{{R}}}id") or child.get(q("id"))
            if rid and rid in rels and inner:
                segments.append({"raw": f"[{inner}]({rels[rid][0]})"})
            elif rid and rid in rels:
                segments.append({"raw": f"<{rels[rid][0]}>"})
            else:
                segments.append({"raw": inner})

    # Merge adjacent text segments with identical formatting.
    merged = []
    for seg in segments:
        if "raw" in seg:
            merged.append(seg)
        elif (
            merged
            and "text" in merged[-1]
            and merged[-1]["bold"] == seg["bold"]
            and merged[-1]["italic"] == seg["italic"]
        ):
            merged[-1]["text"] += seg["text"]
        else:
            merged.append(dict(seg))

    out = []
    for seg in merged:
        if "raw" in seg:
            piece = seg["raw"]
        else:
            piece = emit_segment(seg["text"], seg["bold"], seg["italic"])
        # Keep back-to-back inline equations from fusing their `$` delimiters
        # into a `$$` that a Markdown/math renderer would read as display math.
        if out and out[-1].endswith("$") and piece.startswith("$"):
            out.append(" ")
        out.append(piece)
    return "".join(out)


def run_image(run, rels, images):
    """Return a Markdown image tag if the run holds a drawing, else None."""
    for blip in run.iter(f"{{{A}}}blip"):
        embed = blip.get(q("embed")) or blip.get(f"{{{R}}}embed")
        if embed and embed in rels:
            target = rels[embed][0]
            name = os.path.basename(target)
            images.add(target)
            return f"![{name}]({MEDIA_TOKEN}/{name})"
    return None


def get_style(p):
    ppr = p.find(q("pPr"))
    if ppr is None:
        return None, None
    style = ppr.find(q("pStyle"))
    style_val = style.get(q("val")) if style is not None else None
    numpr = ppr.find(q("numPr"))
    return style_val, numpr


def heading_level(style_val):
    if not style_val:
        return 0
    s = style_val.lower()
    m = re.match(r"heading(\d+)", s)
    if m:
        return int(m.group(1))
    if s in ("title",):
        return 1
    if s in ("subtitle",):
        return 2
    return 0


def render_table(tbl, rels, images):
    """Render a table to Markdown."""
    rows = []
    for tr in iter_revised(tbl):
        if tr.tag != q("tr"):
            continue
        cells = []
        for tc in iter_revised(tr):
            if tc.tag != q("tc"):
                continue
            texts = []
            for p in iter_revised(tc):
                if p.tag != q("p"):
                    continue
                t = para_text(p, rels, images).strip()
                if t:
                    texts.append(t)
            cell = " ".join(texts).replace("\n", " ").replace("|", "\\|")
            cells.append(cell)
        rows.append(cells)
    if not rows:
        return ""
    ncol = max(len(r) for r in rows)
    rows = [r + [""] * (ncol - len(r)) for r in rows]
    lines = []
    lines.append("| " + " | ".join(rows[0]) + " |")
    lines.append("| " + " | ".join(["---"] * ncol) + " |")
    for r in rows[1:]:
        lines.append("| " + " | ".join(r) + " |")
    return "\n".join(lines)


def _resolve_media(z, target):
    """Return raw bytes for an image target referenced from word/document.xml."""
    if target.startswith(".."):
        arc = os.path.normpath("word/" + target).replace("\\", "/")
    else:
        arc = "word/" + target.lstrip("/")
    try:
        return z.read(arc)
    except KeyError:
        try:
            return z.read(target)
        except KeyError:
            return None


def convert(path: Path) -> ConversionResult:
    """Convert a .docx file to a :class:`ConversionResult`."""
    with zipfile.ZipFile(path) as z:
        rels = load_rels(z)
        root = ET.fromstring(z.read("word/document.xml"))
        body = root.find(q("body"))
        images: set[str] = set()
        out = []

        for el in iter_revised(body) if body is not None else []:
            tag = el.tag
            if tag == q("p"):
                style_val, numpr = get_style(el)
                text = para_text(el, rels, images)
                content = text.strip()
                if not content:
                    continue
                lvl = heading_level(style_val)
                if lvl:
                    out.append("#" * min(lvl, 6) + " " + content)
                elif numpr is not None:
                    ilvl_el = numpr.find(q("ilvl"))
                    ilvl = int(ilvl_el.get(q("val"))) if ilvl_el is not None else 0
                    indent = "  " * ilvl
                    out.append(f"{indent}- {content}")
                else:
                    out.append(content)
            elif tag == q("tbl"):
                out.append(render_table(el, rels, images))

        # One blank line between every block (paragraphs and tables alike).
        md_lines = []
        for block in out:
            if md_lines:
                md_lines.append("")
            md_lines.append(block)
        text = "\n".join(md_lines)
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        if text:
            text += "\n"

        media: dict[str, bytes] = {}
        for target in images:
            data = _resolve_media(z, target)
            if data is not None:
                media[os.path.basename(target)] = data

    return ConversionResult(markdown=text, media=media)
