# general-tools

A general-purpose CLI toolkit. Designed to grow over time — the first capability
is **document conversion**: Word (`.docx`), PowerPoint (`.pptx`), Excel (`.xlsx`),
and PDF (`.pdf`) → LLM-friendly Markdown. OOXML formats are parsed with the Python
standard library only; PDF uses [PyMuPDF](https://pymupdf.readthedocs.io/) (AGPL).
The CLI shell matches its sibling repo [git-tools](https://github.com/davidyytan/git-tools).

## Installation

```bash
uv tool install -e . && general-tools --install-completion
```

If the tool is already installed and you want to refresh the installed tool environment:

```bash
uv tool install -e . --reinstall
```

Because the tool is installed in editable mode, normal source changes are picked up
without reinstalling. Use `--reinstall` when you want to refresh the tool environment
itself, such as after dependency changes.

After install, the main entrypoints are:

```bash
# Configure defaults
general-tools settings

# Interactive menu
general-tools

# Direct commands
general-tools convert report.docx
general-tools report.docx            # shortcut: a bare path implies `convert`
```

Configuration and local state live here:

- `~/.general-tools/settings.env`
  Written by `general-tools settings`. Stores user-level default overrides. Delete `~/.general-tools/` to reset all user settings from scratch. (A legacy `~/.config/general-tools/config.env` is migrated automatically on first run.)
- `./general-tools.env`
  Optional repo-local env override file for the current working directory.

## Configuration

Run the settings command to configure conversion defaults:

```bash
general-tools settings
```

This opens an interactive picker (press Esc or choose ← Back to go up a level) and saves settings to `~/.general-tools/settings.env`. You can also edit a single setting directly:

```bash
general-tools settings extract-media false
general-tools settings recurse true
general-tools settings console-width-offset -2
```

Alternatively, copy the example env file for a repo-local override:

```bash
cp general-tools.env.example general-tools.env
```

Available settings:

- `GENERAL_TOOLS_EXTRACT_MEDIA` (default `true`)
- `GENERAL_TOOLS_RECURSE` (default `true`)
- `GENERAL_TOOLS_CONSOLE_WIDTH_OFFSET` (default `-2`)

Environment variables always take precedence. See [Settings](docs/settings.md) for the full reference.

## Usage

### Convert documents

```bash
# Convert a single file
general-tools convert report.docx
general-tools report.docx            # shortcut: a bare path implies `convert`

# Convert a whole folder
general-tools convert ./decks
general-tools ./decks                # shortcut form also works for folders

# Options
general-tools convert ./docs --out-dir ./out    # custom output location
general-tools convert ./docs --no-media         # skip image extraction
general-tools convert ./docs --no-recurse       # top-level files only
```

### Configure defaults

```bash
general-tools settings
```

`general-tools settings` is interactive. Use it to set media extraction, folder recursion, and console width defaults. Press Esc (or pick ← Back) to go up one menu level. `general-tools settings <name> [value]` edits a single setting directly, e.g. `general-tools settings extract-media false`.

### Interactive menu

```bash
general-tools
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

For per-format details and how to add a new converter, see [Converters](docs/converters.md).

## Options

### Convert

| Option | Short | Description |
|--------|-------|-------------|
| `--out-dir` | `-o` | Output directory (overrides the default location) |
| `--media/--no-media` | | Extract embedded images into a per-file media folder |
| `--recurse/--no-recurse` | | Recurse into subfolders when converting a folder |

### Settings

`general-tools settings` is interactive when run bare. It also accepts direct arguments: `general-tools settings <name> [value]` where `<name>` is one of `extract-media`, `recurse`, `console-width-offset`.

## Documentation

- [Settings](docs/settings.md) — where settings live, precedence, and the full reference
- [Converters](docs/converters.md) — supported formats, output layout, and extension points
- [GitHub Setup](docs/github-setup.md) — release workflow and branch policy
- [Style Guide](STYLE.md) — console conventions shared with git-tools

## Contributing

For development setup, branch naming, validation steps, and contribution expectations, see [Contributing](CONTRIBUTING.md).

## Code of Conduct

Community expectations and reporting guidance are in [Code of Conduct](CODE_OF_CONDUCT.md).
