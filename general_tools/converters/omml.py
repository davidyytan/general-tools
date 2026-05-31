"""Convert OOXML math (OMML) elements to LaTeX, using only the standard library.

Word and PowerPoint store equations as **OMML** (Office Math Markup Language,
namespace ``…/officeDocument/2006/math``, the ``m:`` prefix) — *not* as text and
*not* as LaTeX. The docx/pptx text walkers only read text runs (``w:t`` / ``a:t``),
so without this module every ``<m:oMath>`` is silently dropped.

:func:`to_latex` walks an ``<m:oMath>`` / ``<m:oMathPara>`` subtree and renders it
to LaTeX. The symbols live in ``<m:t>``; the structure lives in the tags
(``m:f`` fraction, ``m:sSup``/``m:sSub`` scripts, ``m:rad`` root, ``m:nary`` Σ/∫,
``m:d`` delimiters, …), so a flat text dump is meaningless — the tree must be
honoured. Track-change wrappers (``w:ins``/``w:del``) that Word sprinkles *inside*
math runs are resolved with the same accept-all-changes semantics as the docx
walker.

Rendering never raises: any unrecognised or malformed construct degrades to the
concatenated ``m:t`` text so a single odd equation can't abort a whole document.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

# OMML math namespace.
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"


def qm(tag: str) -> str:
    """Qualify a tag in the OMML math namespace."""
    return f"{{{M}}}{tag}"


_VAL = qm("val")
_OMATH = qm("oMath")
_OMATH_PARA = qm("oMathPara")


def _local(tag: str) -> str:
    """Local name of a (possibly namespaced) ElementTree tag."""
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


# Unicode → LaTeX for the symbols that actually show up in math text runs.
# Anything not listed passes through verbatim (most renderers accept unicode in
# math mode), so this only needs to cover the cases where a LaTeX command reads
# better or a literal char would break compilation.
_SYMBOLS = {
    # Greek (lower)
    "α": r"\alpha", "β": r"\beta", "γ": r"\gamma", "δ": r"\delta",
    "ε": r"\epsilon", "ζ": r"\zeta", "η": r"\eta", "θ": r"\theta",
    "ι": r"\iota", "κ": r"\kappa", "λ": r"\lambda", "μ": r"\mu",
    "ν": r"\nu", "ξ": r"\xi", "π": r"\pi", "ρ": r"\rho",
    "σ": r"\sigma", "ς": r"\varsigma", "τ": r"\tau", "υ": r"\upsilon",
    "φ": r"\phi", "ϕ": r"\phi", "χ": r"\chi", "ψ": r"\psi", "ω": r"\omega",
    # Greek (upper)
    "Γ": r"\Gamma", "Δ": r"\Delta", "Θ": r"\Theta", "Λ": r"\Lambda",
    "Ξ": r"\Xi", "Π": r"\Pi", "Σ": r"\Sigma", "Φ": r"\Phi",
    "Ψ": r"\Psi", "Ω": r"\Omega",
    # Operators / relations
    "×": r"\times", "÷": r"\div", "±": r"\pm", "∓": r"\mp",
    "≤": r"\leq", "≥": r"\geq", "≠": r"\neq", "≈": r"\approx",
    "≡": r"\equiv", "∝": r"\propto", "∞": r"\infty", "⋅": r"\cdot",
    "·": r"\cdot", "∼": r"\sim", "≅": r"\cong", "→": r"\to",
    "∈": r"\in", "∉": r"\notin", "∀": r"\forall", "∃": r"\exists",
    "∂": r"\partial", "∇": r"\nabla", "√": r"\surd",
    "⌈": r"\lceil", "⌉": r"\rceil", "⌊": r"\lfloor", "⌋": r"\rfloor",
    "−": "-",  # U+2212 minus sign → ASCII hyphen
    "∗": "*",
    # LaTeX-special characters appearing literally in a run
    "%": r"\%", "&": r"\&", "#": r"\#", "$": r"\$", "_": r"\_",
    "{": r"\{", "}": r"\}", "~": r"\sim ", "^": r"\hat{}",
}

# n-ary operator chars (m:nary/m:naryPr/m:chr) → LaTeX big operators.
_NARY = {
    "∑": r"\sum", "∫": r"\int", "∏": r"\prod", "∐": r"\coprod",
    "⋃": r"\bigcup", "⋂": r"\bigcap", "⋁": r"\bigvee", "⋀": r"\bigwedge",
    "∮": r"\oint", "⨁": r"\bigoplus", "⨂": r"\bigotimes",
}

# Delimiter chars (m:d begChr/endChr) → LaTeX. "" means an omitted delimiter,
# which LaTeX writes as "." after \left / \right.
_DELIM = {
    "(": "(", ")": ")", "[": "[", "]": "]", "|": "|",
    "{": r"\{", "}": r"\}", "‖": r"\|", "⟨": r"\langle", "⟩": r"\rangle",
    "⌈": r"\lceil", "⌉": r"\rceil", "⌊": r"\lfloor", "⌋": r"\rfloor",
    "": ".",
}

# Accent chars (m:acc/m:accPr/m:chr) → LaTeX accent commands.
_ACCENTS = {
    "̂": r"\hat", "̃": r"\tilde", "̄": r"\bar", "̅": r"\bar",
    "̇": r"\dot", "̈": r"\ddot", "⃗": r"\vec", "̆": r"\breve",
    "̌": r"\check", "̀": r"\grave", "́": r"\acute",
}


def _revised_children(el):
    """Yield children of ``el`` with track-changes wrappers resolved.

    ``w:ins`` / ``w:moveTo`` are descended into (their math content is kept);
    ``w:del`` / ``w:moveFrom`` subtrees are skipped — matching the docx walker's
    accept-all-changes behaviour, since Word wraps inserted math runs this way.
    """
    for child in el:
        ln = _local(child.tag)
        if ln in ("ins", "moveTo"):
            yield from _revised_children(child)
        elif ln in ("del", "moveFrom"):
            continue
        else:
            yield child


def _find(el, name):
    """First revision-resolved child of ``el`` with local tag ``name``, or None."""
    for child in _revised_children(el):
        if _local(child.tag) == name:
            return child
    return None


def _seq(el) -> str:
    """Render every child of ``el`` in document order and concatenate."""
    return "".join(_render(child) for child in _revised_children(el))


def _arg(el, name) -> str:
    """Render the contents of ``el``'s ``<m:NAME>`` child (e.g. num/den/e/sub)."""
    child = _find(el, name)
    return _seq(child) if child is not None else ""


def _map_text(text: str) -> str:
    return "".join(_SYMBOLS.get(ch, ch) for ch in text)


def _pr_chr(el, pr_name, attr_owner, default=""):
    """Read a control char like m:naryPr/m:chr@m:val (returns ``default`` if absent)."""
    pr = _find(el, pr_name)
    if pr is None:
        return default
    owner = _find(pr, attr_owner)
    if owner is None:
        return default
    return owner.get(_VAL, default)


# --------------------------------------------------------------------------- #
# Per-construct handlers. Each takes the OMML element and returns LaTeX.
# --------------------------------------------------------------------------- #
def _h_frac(el) -> str:
    return r"\frac{%s}{%s}" % (_arg(el, "num"), _arg(el, "den"))


def _h_ssup(el) -> str:
    return r"{%s}^{%s}" % (_arg(el, "e"), _arg(el, "sup"))


def _h_ssub(el) -> str:
    return r"{%s}_{%s}" % (_arg(el, "e"), _arg(el, "sub"))


def _h_ssubsup(el) -> str:
    return r"{%s}_{%s}^{%s}" % (_arg(el, "e"), _arg(el, "sub"), _arg(el, "sup"))


def _h_rad(el) -> str:
    deg = _arg(el, "deg")
    body = _arg(el, "e")
    return r"\sqrt[%s]{%s}" % (deg, body) if deg else r"\sqrt{%s}" % body


def _h_nary(el) -> str:
    chr_ = _pr_chr(el, "naryPr", "chr", default="∫")
    op = _NARY.get(chr_, chr_)
    out = op
    sub, sup, body = _arg(el, "sub"), _arg(el, "sup"), _arg(el, "e")
    if sub:
        out += "_{%s}" % sub
    if sup:
        out += "^{%s}" % sup
    if body:
        out += "{%s}" % body
    return out


def _h_delim(el) -> str:
    beg_el = _find(_find(el, "dPr") or el, "begChr")
    end_el = _find(_find(el, "dPr") or el, "endChr")
    beg = beg_el.get(_VAL, "") if beg_el is not None else "("
    end = end_el.get(_VAL, "") if end_el is not None else ")"
    parts = [_seq(e) for e in _revised_children(el) if _local(e.tag) == "e"]
    inner = ", ".join(p for p in parts) if len(parts) > 1 else (parts[0] if parts else "")
    lb = _DELIM.get(beg, beg or ".")
    rb = _DELIM.get(end, end or ".")
    return r"\left%s %s \right%s" % (lb, inner, rb)


def _h_func(el) -> str:
    return "%s%s" % (_arg(el, "fName"), _arg(el, "e"))


def _h_acc(el) -> str:
    chr_ = _pr_chr(el, "accPr", "chr", default="̂")
    cmd = _ACCENTS.get(chr_, r"\hat")
    return r"%s{%s}" % (cmd, _arg(el, "e"))


def _h_bar(el) -> str:
    pos = _pr_chr(el, "barPr", "pos", default="top")
    cmd = r"\underline" if pos == "bot" else r"\overline"
    return r"%s{%s}" % (cmd, _arg(el, "e"))


def _h_limlow(el) -> str:
    return r"{%s}_{%s}" % (_arg(el, "e"), _arg(el, "lim"))


def _h_limupp(el) -> str:
    return r"{%s}^{%s}" % (_arg(el, "e"), _arg(el, "lim"))


def _h_groupchr(el) -> str:
    return _arg(el, "e")


def _h_matrix(el) -> str:
    rows = []
    for mr in _revised_children(el):
        if _local(mr.tag) != "mr":
            continue
        cells = [_seq(e) for e in _revised_children(mr) if _local(e.tag) == "e"]
        rows.append(" & ".join(cells))
    body = r" \\ ".join(rows)
    return r"\begin{matrix} %s \end{matrix}" % body


_HANDLERS = {
    "f": _h_frac,
    "sSup": _h_ssup,
    "sSub": _h_ssub,
    "sSubSup": _h_ssubsup,
    "rad": _h_rad,
    "nary": _h_nary,
    "d": _h_delim,
    "func": _h_func,
    "acc": _h_acc,
    "bar": _h_bar,
    "limLow": _h_limlow,
    "limUpp": _h_limupp,
    "groupChr": _h_groupchr,
    "m": _h_matrix,
}


def _render(el) -> str:
    ln = _local(el.tag)
    if ln.endswith("Pr"):  # property elements (fPr, sSupPr, rPr, ctrlPr, …)
        return ""
    handler = _HANDLERS.get(ln)
    if handler is not None:
        return handler(el)
    if ln == "t":  # math text run content
        return _map_text(el.text or "")
    # Containers (oMath, oMathPara, e, num, den, r, …) and anything unknown:
    # render children in order. Unknown constructs thus degrade to their text.
    return _seq(el)


def _has_meaningful_text(el) -> bool:
    """True if any ``<m:t>`` under ``el`` survives revision filtering with non-blank text.

    Walks the tree honouring ``w:ins`` / ``w:del`` so equations whose leaves are
    all inside ``<w:del>`` — leaving only the structural skeleton (sSup, sSubSup,
    d, …) — report no content and can be dropped by ``to_latex``.
    """
    for child in _revised_children(el):
        if _local(child.tag) == "t":
            if (child.text or "").strip():
                return True
        elif _has_meaningful_text(child):
            return True
    return False


def _revised_text(el) -> str:
    """Concatenated text of every ``<m:t>`` under ``el``, revision-filtered."""
    parts = []
    for child in _revised_children(el):
        if _local(child.tag) == "t":
            parts.append(child.text or "")
        else:
            parts.append(_revised_text(child))
    return "".join(parts)


def to_latex(element: ET.Element) -> str:
    """Render an ``<m:oMath>`` / ``<m:oMathPara>`` element to a LaTeX string.

    The returned string carries no ``$`` delimiters — the caller decides inline
    (``$…$``) vs display (``$$…$$``). Returns ``""`` for empty math (including
    equations whose contents are entirely track-change-deleted). Never raises:
    on any rendering error it falls back to the concatenated ``m:t`` text,
    likewise revision-filtered so deleted runs do not resurface.
    """
    if not _has_meaningful_text(element):
        return ""
    try:
        latex = _render(element).strip()
    except Exception:
        latex = ""
    if not latex:
        # Degrade gracefully to the raw symbols rather than dropping the equation.
        latex = _map_text(_revised_text(element)).strip()
    return latex


def first_omath(node):
    """Return the first ``<m:oMath>`` at/under ``node`` (handles wrapped math).

    PowerPoint nests math in ``mc:AlternateContent``/``a14:m``; this finds the
    OMML regardless of wrapper. Returns ``node`` itself if it *is* an ``oMath``.
    """
    if _local(node.tag) == "oMath":
        return node
    return node.find(f".//{_OMATH}")
