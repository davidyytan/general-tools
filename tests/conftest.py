"""Shared pytest fixtures for general-tools.

Each fixture builds a minimal but valid document in ``tmp_path``. OOXML
fixtures (docx/pptx/xlsx) are hand-assembled zips of XML parts so the stdlib
converters can be exercised end-to-end without any Office runtime. The PDF
fixture is built with pymupdf (the same library the PDF converter uses).
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

_CONTENT_TYPES = (
    '<?xml version="1.0"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Default Extension="png" ContentType="image/png"/>'
    "</Types>"
)

# A 1x1 transparent PNG — enough bytes to assert media extraction round-trips.
_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
    "890000000a49444154789c6360000002000154a24f5f0000000049454e44ae426082"
)


@pytest.fixture
def docx_file(tmp_path: Path) -> Path:
    """A .docx with a heading, bold + hyperlink runs, a bullet, a table, an image."""
    document = """<?xml version="1.0"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
            xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
<w:body>
<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Quarterly Report</w:t></w:r></w:p>
<w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Bold</w:t></w:r><w:r><w:t> and normal, see </w:t></w:r>
<w:hyperlink r:id="rId6"><w:r><w:t>the site</w:t></w:r></w:hyperlink></w:p>
<w:p><w:pPr><w:numPr><w:ilvl w:val="0"/></w:numPr></w:pPr><w:r><w:t>First bullet</w:t></w:r></w:p>
<w:p><w:r><w:drawing><a:blip r:embed="rId5"/></w:drawing></w:r></w:p>
<w:tbl>
<w:tr><w:tc><w:p><w:r><w:t>Region</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Sales</w:t></w:r></w:p></w:tc></w:tr>
<w:tr><w:tc><w:p><w:r><w:t>North</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>100</w:t></w:r></w:p></w:tc></w:tr>
</w:tbl>
</w:body></w:document>"""
    rels = """<?xml version="1.0"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId5" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image1.png"/>
<Relationship Id="rId6" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="https://example.com" TargetMode="External"/>
</Relationships>"""
    path = tmp_path / "report.docx"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", _CONTENT_TYPES)
        z.writestr("word/document.xml", document)
        z.writestr("word/_rels/document.xml.rels", rels)
        z.writestr("word/media/image1.png", _PNG)
    return path


@pytest.fixture
def docx_math_file(tmp_path: Path) -> Path:
    """A .docx whose paragraphs hold OMML equations (display + inline).

    Exercises the OMML→LaTeX walker: a display fraction with a subscript base and
    a squared denominator, an inline superscript, and track-change wrappers
    *inside* the math (an inserted ``=`` kept, a deleted run dropped).
    """
    m = "http://schemas.openxmlformats.org/officeDocument/2006/math"
    document = f"""<?xml version="1.0"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            xmlns:m="{m}">
<w:body>
<w:p><m:oMathPara><m:oMath>
  <m:sSub><m:e><m:r><m:t>z</m:t></m:r></m:e><m:sub><m:r><m:t>&#945;</m:t></m:r></m:sub></m:sSub>
  <m:r><w:ins w:id="1"><m:t>=</m:t></w:ins></m:r>
  <m:r><w:del w:id="2"><m:t>DELETED</m:t></w:del></m:r>
  <m:f><m:num><m:r><m:t>a</m:t></m:r></m:num>
       <m:den><m:sSup><m:e><m:r><m:t>c</m:t></m:r></m:e><m:sup><m:r><m:t>2</m:t></m:r></m:sup></m:sSup></m:den></m:f>
</m:oMath></m:oMathPara></w:p>
<w:p><w:r><w:t>inline </w:t></w:r><m:oMath><m:sSup><m:e><m:r><m:t>&#963;</m:t></m:r></m:e><m:sup><m:r><m:t>2</m:t></m:r></m:sup></m:sSup></m:oMath><w:r><w:t> done</w:t></w:r></w:p>
<w:p><m:oMath><m:r><m:t>a</m:t></m:r></m:oMath><m:oMath><m:r><m:t>b</m:t></m:r></m:oMath></w:p>
</w:body></w:document>"""
    path = tmp_path / "equations.docx"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", _CONTENT_TYPES)
        z.writestr("word/document.xml", document)
    return path


@pytest.fixture
def pptx_math_file(tmp_path: Path) -> Path:
    """A .pptx whose slide holds an OMML equation wrapped in a14:m (as Office writes it)."""
    m = "http://schemas.openxmlformats.org/officeDocument/2006/math"
    presentation = """<?xml version="1.0"?>
<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
                xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst></p:presentation>"""
    pres_rels = """<?xml version="1.0"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide1.xml"/>
</Relationships>"""
    slide = f"""<?xml version="1.0"?>
<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
       xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
       xmlns:a14="http://schemas.microsoft.com/office/drawing/2010/main"
       xmlns:m="{m}">
<p:cSld><p:spTree><p:sp><p:txBody>
<a:p><a:r><a:t>E=</a:t></a:r><a14:m><m:oMath><m:sSup><m:e><m:r><m:t>mc</m:t></m:r></m:e><m:sup><m:r><m:t>2</m:t></m:r></m:sup></m:sSup></m:oMath></a14:m></a:p>
</p:txBody></p:sp></p:spTree></p:cSld></p:sld>"""
    path = tmp_path / "mathdeck.pptx"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", _CONTENT_TYPES)
        z.writestr("ppt/presentation.xml", presentation)
        z.writestr("ppt/_rels/presentation.xml.rels", pres_rels)
        z.writestr("ppt/slides/slide1.xml", slide)
    return path


@pytest.fixture
def pptx_file(tmp_path: Path) -> Path:
    """A .pptx with one slide: title, a top-level line, a nested bullet, notes."""
    presentation = """<?xml version="1.0"?>
<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
                xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst></p:presentation>"""
    pres_rels = """<?xml version="1.0"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide1.xml"/>
</Relationships>"""
    slide = """<?xml version="1.0"?>
<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
       xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
       xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<p:cSld><p:spTree>
<p:sp><p:txBody>
<a:p><a:r><a:t>Slide Title</a:t></a:r></a:p>
<a:p><a:pPr lvl="0"/><a:r><a:t>Top level point</a:t></a:r></a:p>
<a:p><a:pPr lvl="1"/><a:r><a:t>Nested point</a:t></a:r></a:p>
</p:txBody></p:sp>
</p:spTree></p:cSld></p:sld>"""
    slide_rels = """<?xml version="1.0"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide" Target="../notesSlides/notesSlide1.xml"/>
</Relationships>"""
    notes = """<?xml version="1.0"?>
<p:notes xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
         xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
<p:cSld><p:spTree><p:sp><p:txBody>
<a:p><a:r><a:t>Remember the budget</a:t></a:r></a:p>
</p:txBody></p:sp></p:spTree></p:cSld></p:notes>"""
    path = tmp_path / "deck.pptx"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", _CONTENT_TYPES)
        z.writestr("ppt/presentation.xml", presentation)
        z.writestr("ppt/_rels/presentation.xml.rels", pres_rels)
        z.writestr("ppt/slides/slide1.xml", slide)
        z.writestr("ppt/slides/_rels/slide1.xml.rels", slide_rels)
        z.writestr("ppt/notesSlides/notesSlide1.xml", notes)
    return path


@pytest.fixture
def xlsx_file(tmp_path: Path) -> Path:
    """An .xlsx with one named sheet, a shared-string column, and numeric cells."""
    workbook = """<?xml version="1.0"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
          xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<sheets><sheet name="Budget" sheetId="1" r:id="rId1"/></sheets></workbook>"""
    wb_rels = """<?xml version="1.0"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
</Relationships>"""
    shared = """<?xml version="1.0"?>
<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<si><t>Item</t></si><si><t>Cost</t></si><si><t>Rent</t></si></sst>"""
    sheet = """<?xml version="1.0"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>
<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>
<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>1200</v></c></row>
</sheetData></worksheet>"""
    path = tmp_path / "budget.xlsx"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", _CONTENT_TYPES)
        z.writestr("xl/workbook.xml", workbook)
        z.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        z.writestr("xl/sharedStrings.xml", shared)
        z.writestr("xl/worksheets/sheet1.xml", sheet)
    return path


@pytest.fixture
def pdf_file(tmp_path: Path) -> Path:
    """A two-page .pdf built with pymupdf: text on page 1, image on page 2."""
    import pymupdf

    doc = pymupdf.open()
    page1 = doc.new_page()
    page1.insert_text((72, 72), "Quarterly Report", fontsize=18)
    page1.insert_text((72, 110), "Revenue grew 12% year over year.", fontsize=11)
    page2 = doc.new_page()
    page2.insert_text((72, 72), "Appendix", fontsize=18)
    # Build a small solid-color pixmap to embed as a valid PNG.
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 16, 16), False)
    pix.clear_with(200)
    page2.insert_image(pymupdf.Rect(72, 100, 172, 200), pixmap=pix)
    path = tmp_path / "report.pdf"
    doc.save(path)
    doc.close()
    return path


@pytest.fixture
def sample_dir(docx_file: Path, pptx_file: Path, xlsx_file: Path, pdf_file: Path) -> Path:
    """A folder holding one of each supported document (all built in tmp_path)."""
    return docx_file.parent
