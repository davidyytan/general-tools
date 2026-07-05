# Converters

`general-tools convert` turns Office documents and PDFs into LLM-friendly Markdown. OOXML formats are parsed with the Python standard library only; PDF uses [PyMuPDF](https://pymupdf.readthedocs.io/) (AGPL).

## Supported Formats

| Extension | Format | Converter |
|-----------|--------|-----------|
| `.docx` | Word | `general_tools/converters/docx.py` |
| `.pptx` | PowerPoint | `general_tools/converters/pptx.py` |
| `.xlsx` | Excel | `general_tools/converters/xlsx.py` |
| `.pdf` | PDF | `general_tools/converters/pdf.py` |

Two special cases handled by `general_tools/converters/base.py`:

- **Legacy extensions** (`.doc`, `.ppt`, `.xls`): real binary legacy files are not supported, but files sometimes carry these extensions despite being modern Open XML inside (e.g. saved or renamed by Windows tooling). These are content-sniffed and routed to the matching modern converter when they are actually Open XML zips.
- **Office temp files** (names starting with `~$`) are always skipped.

## Output Layout

| Target | Output |
|--------|--------|
| Single file | `./<name>-md-<uuid>/<name>-<ext>.md` (in the current directory) |
| Folder | `<folder>-md-<uuid>/` beside the source folder, mirroring its tree |

Pass `--out-dir <dir>` to override the default location.

Each converted document is named `<stem>-<ext>.md` so the source format stays visible and never collides — e.g. `word.docx` → `word-docx.md`, `deck.pptx` → `deck-pptx.md`, `sheet.xlsx` → `sheet-xlsx.md`, `report.pdf` → `report-pdf.md`.

Embedded images are extracted (unless `--no-media` or `extract-media` is off) into a sibling `<name>-<ext>-media/` folder and referenced from the Markdown.

## Markdown Conventions

- **Word**: `#`-headings, bullets, bold/italic, hyperlinks, and Markdown tables.
- **PowerPoint**: one `## Slide {n}` section per slide, bullets by indent level, Markdown tables, extracted images, and speaker notes.
- **Excel**: one `## {name}` section per worksheet rendered as a Markdown table.
- **PDF**: one `## Page {n}` section per page; text blocks in reading order, detected tables rendered as Markdown, and embedded raster images extracted.

## Adding a New Converter

1. Create `general_tools/converters/<format>.py` exposing `convert(path: Path) -> ConversionResult`.
2. Return the rendered Markdown in `ConversionResult.markdown`. Image references must use `MEDIA_TOKEN` as their directory prefix — the writer rewrites it to the actual per-file media directory, so converters stay agnostic of the output layout. Put raw image bytes in `ConversionResult.media` keyed by filename.
3. Register the extension in `SUPPORTED_EXTENSIONS` and add the dispatch branch in `convert_file()` (both in `general_tools/converters/base.py`).
4. Add tests in `tests/` and update [README](../README.md) and this document.

Keep console output aligned with the [Style Guide](../STYLE.md): converters render content; the runner (`general_tools/converters/runner.py`) owns progress display, summaries, and spacing.
