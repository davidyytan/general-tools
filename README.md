# general-tools

A general-purpose CLI toolkit. Designed to grow over time — the first capability
is **document conversion**: Word (`.docx`), PowerPoint (`.pptx`), Excel (`.xlsx`),
and PDF (`.pdf`) → LLM-friendly Markdown. OOXML formats are parsed with the Python
standard library only; PDF uses [PyMuPDF](https://pymupdf.readthedocs.io/) (AGPL).
The CLI shell matches `git-tools`.

## Installation

```bash
uv tool install -e .
general-tools --install-completion
```

If the tool is already installed and you want to refresh the installed tool environment:

```bash
uv tool install -e . --reinstall
```

Because the tool is installed in editable mode, normal source changes are picked up
without reinstalling. Use `--reinstall` after dependency changes.

## Usage

```bash
# Interactive menu (convert / config / exit)
general-tools

# Convert a single file
general-tools convert report.docx
general-tools report.docx            # shortcut: a bare path implies `convert`

# Convert a whole folder
general-tools convert ./decks
general-tools ./decks                # shortcut form also works for folders

# Options
general-tools convert ./docs --out-dir ./out   # custom output location
general-tools convert ./docs --no-media         # skip image extraction
general-tools convert ./docs --no-recurse       # top-level files only

# Configure defaults interactively
general-tools config
```

### Interactive vs non-interactive

- `general-tools` (no command) → interactive menu, prompts for a path (file or folder).
- `general-tools convert <path>` → non-interactive, uses defaults / flags.
- `general-tools <path>` → shortcut; a bare file/folder path is routed to `convert`.

## Output layout

| Target        | Output                                                          |
|---------------|-----------------------------------------------------------------|
| Single file   | `./<name>-md-<uuid>/<name>-<ext>.md` (in the current directory) |
| Folder        | `<folder>-md-<uuid>/` beside the source folder, mirroring its tree |

Each converted document is named `<stem>-<ext>.md` so the source format stays
visible and never collides — e.g. `word.docx` → `word-docx.md`,
`deck.pptx` → `deck-pptx.md`, `sheet.xlsx` → `sheet-xlsx.md`,
`report.pdf` → `report-pdf.md`.

Embedded images are extracted (unless `--no-media`) into a sibling
`<name>-<ext>-media/` folder and referenced from the Markdown.

## Markdown conventions

- **Word**: `#`-headings, bullets, bold/italic, hyperlinks, and Markdown tables.
- **PowerPoint**: one `## Slide {n}` section per slide, bullets by indent level,
  Markdown tables, extracted images, and speaker notes.
- **Excel**: one `## {name}` section per worksheet rendered as a Markdown table.
- **PDF**: one `## Page {n}` section per page; text blocks in reading order,
  detected tables rendered as Markdown, and embedded raster images extracted.

## Configuration

`general-tools config` saves settings to `~/.config/general-tools/config.env`.
A repo-local `general-tools.env` can override per directory (see
`general-tools.env.example`). Available settings:

- `GENERAL_TOOLS_EXTRACT_MEDIA` (default `true`)
- `GENERAL_TOOLS_RECURSE` (default `true`)
- `GENERAL_TOOLS_CONSOLE_WIDTH_OFFSET` (default `-2`)
