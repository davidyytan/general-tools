"""Unit tests for the per-format converters and shared base helpers."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from general_tools.converters import docx, omml, pdf, pptx, xlsx
from general_tools.converters.base import (
    MEDIA_TOKEN,
    SUPPORTED_EXTENSIONS,
    UnsupportedFormatError,
    convert_file,
    is_supported,
    markdown_output_name,
)


# --------------------------------------------------------------------- base
def test_markdown_output_name_keeps_extension_visible():
    assert markdown_output_name(Path("a/word.docx")) == "word-docx.md"
    assert markdown_output_name(Path("deck.PPTX")) == "deck-pptx.md"


def test_is_supported_ignores_office_temp_files():
    assert is_supported(Path("real.docx"))
    assert not is_supported(Path("~$real.docx"))
    assert not is_supported(Path("notes.txt"))


def test_convert_file_rejects_unsupported(tmp_path: Path):
    bad = tmp_path / "notes.txt"
    bad.write_text("hello")
    with pytest.raises(UnsupportedFormatError):
        convert_file(bad)


def test_supported_extensions_cover_four_formats():
    assert set(SUPPORTED_EXTENSIONS) == {".docx", ".pptx", ".xlsx", ".pdf"}


# --------------------------------------------------------------------- docx
def test_docx_emits_heading_emphasis_bullet_and_link(docx_file: Path):
    result = docx.convert(docx_file)
    md = result.markdown
    assert "# Quarterly Report" in md
    assert "**Bold**" in md
    assert "[the site](https://example.com)" in md
    assert "- First bullet" in md


def test_docx_table_renders_rows(docx_file: Path):
    md = docx.convert(docx_file).markdown
    assert "| Region | Sales |" in md
    assert "| North | 100 |" in md


def test_docx_extracts_embedded_image(docx_file: Path):
    result = docx.convert(docx_file)
    assert f"![image1.png]({MEDIA_TOKEN}/image1.png)" in result.markdown
    assert "image1.png" in result.media
    assert result.media["image1.png"].startswith(b"\x89PNG")


# --------------------------------------------------------------------- omml
def _omath(inner: str) -> ET.Element:
    m = "http://schemas.openxmlformats.org/officeDocument/2006/math"
    return ET.fromstring(f'<m:oMath xmlns:m="{m}">{inner}</m:oMath>')


def test_omml_fraction_superscript_and_subscript():
    el = _omath(
        "<m:f><m:num><m:r><m:t>a</m:t></m:r></m:num>"
        "<m:den><m:sSup><m:e><m:r><m:t>c</m:t></m:r></m:e>"
        "<m:sup><m:r><m:t>2</m:t></m:r></m:sup></m:sSup></m:den></m:f>"
    )
    assert omml.to_latex(el) == r"\frac{a}{{c}^{2}}"


def test_omml_maps_greek_and_operators():
    el = _omath("<m:r><m:t>&#945;&#215;&#963;&#8804;&#948;</m:t></m:r>")
    assert omml.to_latex(el) == r"\alpha\times\sigma\leq\delta"


def test_omml_nary_sum_and_radical():
    nary = _omath(
        '<m:nary><m:naryPr><m:chr m:val="&#8721;"/></m:naryPr>'
        "<m:sub><m:r><m:t>i</m:t></m:r></m:sub><m:sup><m:r><m:t>n</m:t></m:r></m:sup>"
        "<m:e><m:r><m:t>i</m:t></m:r></m:e></m:nary>"
    )
    assert omml.to_latex(nary) == r"\sum_{i}^{n}{i}"
    rad = _omath("<m:rad><m:e><m:r><m:t>x</m:t></m:r></m:e></m:rad>")
    assert omml.to_latex(rad) == r"\sqrt{x}"


def test_omml_resolves_track_changes_inside_math():
    el = _omath(
        '<m:r><w:ins xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" w:id="1"><m:t>keep</m:t></w:ins></m:r>'
        '<m:r><w:del xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" w:id="2"><m:t>DROP</m:t></w:del></m:r>'
    )
    out = omml.to_latex(el)
    assert "keep" in out and "DROP" not in out


def test_omml_drops_fully_deleted_equation():
    # Every <m:t> is wrapped in <w:del>. Without revision-aware filtering the
    # fallback path used to resurrect this text. It must now render as empty.
    el = _omath(
        '<m:r><w:del xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" w:id="1">'
        "<m:t>DROP</m:t></w:del></m:r>"
    )
    assert omml.to_latex(el) == ""


def test_omml_drops_empty_skeleton_when_leaves_deleted():
    # The sSup structure is not wrapped in <w:del>, but every leaf is. Without
    # this guard we used to emit `{}^{}` from the empty skeleton.
    el = _omath(
        "<m:sSup>"
        '<m:e><m:r><w:del xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" w:id="1">'
        "<m:t>a</m:t></w:del></m:r></m:e>"
        '<m:sup><m:r><w:del xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" w:id="2">'
        "<m:t>2</m:t></w:del></m:r></m:sup>"
        "</m:sSup>"
    )
    assert omml.to_latex(el) == ""


def test_docx_renders_display_and_inline_equations(docx_math_file: Path):
    md = docx.convert(docx_math_file).markdown
    assert r"$${z}_{\alpha}=\frac{a}{{c}^{2}}$$" in md
    assert r"inline ${\sigma}^{2}$ done" in md
    assert "DELETED" not in md
    # back-to-back inline equations are space-separated, not fused into `$$`
    assert "$a$ $b$" in md
    assert "$a$$b$" not in md


def test_pptx_renders_wrapped_equation(pptx_math_file: Path):
    md = pptx.convert(pptx_math_file).markdown
    assert r"E=${mc}^{2}$" in md


# --------------------------------------------------------------------- pptx
def test_pptx_one_section_per_slide(pptx_file: Path):
    md = pptx.convert(pptx_file).markdown
    assert "## Slide 1" in md
    assert "Slide Title" in md


def test_pptx_indents_nested_bullets(pptx_file: Path):
    md = pptx.convert(pptx_file).markdown
    assert "Top level point" in md
    assert "- Nested point" in md


def test_pptx_includes_speaker_notes(pptx_file: Path):
    md = pptx.convert(pptx_file).markdown
    assert "**Notes:**" in md
    assert "Remember the budget" in md


# --------------------------------------------------------------------- xlsx
def test_xlsx_section_per_sheet_with_resolved_strings(xlsx_file: Path):
    md = xlsx.convert(xlsx_file).markdown
    assert "## Budget" in md
    assert "| Item | Cost |" in md
    assert "| Rent | 1200 |" in md


def test_xlsx_has_no_media(xlsx_file: Path):
    assert xlsx.convert(xlsx_file).media == {}


# --------------------------------------------------------------------- pdf
def test_pdf_emits_page_headings_and_text(pdf_file: Path):
    md = pdf.convert(pdf_file).markdown
    assert "## Page 1" in md
    assert "## Page 2" in md
    assert "Quarterly Report" in md
    assert "Revenue grew 12% year over year." in md
    assert "Appendix" in md


def test_pdf_extracts_embedded_image(pdf_file: Path):
    result = pdf.convert(pdf_file)
    # Image was embedded on page 2 of the fixture.
    assert "page2-img1.png" in result.media
    assert result.media["page2-img1.png"].startswith(b"\x89PNG")
    assert f"![page2-img1.png]({MEDIA_TOKEN}/page2-img1.png)" in result.markdown


def test_convert_file_dispatches_to_pdf(pdf_file: Path):
    result = convert_file(pdf_file)
    assert "## Page 1" in result.markdown


# --------------------------------------------------------------- formatting
@pytest.mark.parametrize(
    "conv,fixture",
    [(docx, "docx_file"), (pptx, "pptx_file"), (xlsx, "xlsx_file"), (pdf, "pdf_file")],
)
def test_markdown_is_trimmed_and_newline_terminated(conv, fixture, request):
    path = request.getfixturevalue(fixture)
    md = conv.convert(path).markdown
    assert md == md.strip() + "\n"
    assert "\n\n\n" not in md  # 3+ blank lines are squashed
