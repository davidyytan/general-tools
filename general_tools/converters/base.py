"""Shared styling and conversion primitives for general-tools.

This module mirrors the git-tools console/styling conventions exactly so the
two CLIs feel identical, and provides the format-agnostic plumbing every
converter shares: the :class:`ConversionResult` container, the media-path
token, output-name derivation, and the dispatch to per-format converters.
"""

from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional

from questionary import Style
from rich.console import Console
from rich.panel import Panel

from general_tools.settings.settings import settings

# Rich console for styled output
# - soft_wrap: prevents trailing spaces from creating phantom lines
# - force_terminal: ensures consistent TTY detection
# - width offset: fixes off-by-one terminal width issue on some terminals (Rich issue #7)
_auto_width = Console(force_terminal=True).width
_width_offset = settings.console_width_offset
console = Console(
    soft_wrap=True,
    force_terminal=True,
    width=_auto_width + _width_offset if _auto_width else None,
)

# ============================================================================
# Styling constants (matches Typer's rich_utils.py exactly)
# ============================================================================
STYLE_BORDER = "dim"  # STYLE_OPTIONS_PANEL_BORDER
ALIGN_PANEL = "left"
STYLE_PRIMARY = "bold cyan"  # STYLE_OPTION, STYLE_COMMANDS_TABLE_FIRST_COLUMN
STYLE_SUCCESS = "bold cyan"  # Same as STYLE_OPTION
STYLE_WARNING = "yellow"  # STYLE_USAGE
STYLE_ERROR = "red"  # STYLE_ERRORS_PANEL_BORDER, STYLE_ABORTED
STYLE_DIM = "dim"  # STYLE_OPTION_DEFAULT, STYLE_HELPTEXT


def info(message: str) -> None:
    """Print info message."""
    console.print(f"[{STYLE_SUCCESS}]• {message}[/{STYLE_SUCCESS}]")


def success(message: str) -> None:
    """Print success message."""
    console.print(f"[{STYLE_SUCCESS}]✓ {message}[/{STYLE_SUCCESS}]")


def warning(message: str) -> None:
    """Print warning message (yellow, needs attention)."""
    console.print(f"[{STYLE_WARNING}]⚠ {message}[/{STYLE_WARNING}]")


def error(message: str) -> None:
    """Print error message (red, needs action)."""
    console.print(f"[{STYLE_ERROR}]✗ {message}[/{STYLE_ERROR}]")


def print_panel(content: str, title: str = "", border_style: str = STYLE_BORDER) -> None:
    """Print content in a Typer-style panel."""
    console.print(
        Panel(
            content.strip(),
            title=f"[bold]{title}[/bold]" if title else "",
            border_style=border_style,
            title_align=ALIGN_PANEL,
        )
    )


# Style for questionary prompts (matches Typer's STYLE_OPTION = "bold cyan")
# Note: prompt_toolkit uses "ansicyan" not "cyan", and "noreverse" prevents filled background
TYPER_STYLE = Style(
    [
        ("qmark", ""),
        ("question", ""),
        ("answer", "bold ansicyan"),
        ("pointer", "bold ansicyan"),
        ("highlighted", "bold ansicyan noreverse"),
        ("selected", "noreverse"),
        ("instruction", ""),
        ("text", ""),
        ("disabled", ""),
    ]
)


# ============================================================================
# Conversion primitives
# ============================================================================

# Image references emitted by converters use this token as their directory.
# The writer rewrites it to the actual per-file media directory name so the
# converters stay agnostic of the output layout.
MEDIA_TOKEN = "__MEDIA__"

# Supported source extensions, mapped to a human-readable label.
SUPPORTED_EXTENSIONS: Dict[str, str] = {
    ".docx": "Word",
    ".pptx": "PowerPoint",
    ".xlsx": "Excel",
    ".pdf": "PDF",
}

# Legacy Office extensions. Real binary .doc/.ppt/.xls aren't supported, but
# files sometimes carry these extensions despite being modern Open XML inside
# (e.g. saved or renamed by Windows tooling). For these we sniff the contents
# and route to the matching modern converter.
_LEGACY_EXTENSIONS = frozenset({".doc", ".ppt", ".xls"})

# Marker entries inside an Open XML zip that identify the format.
_OPEN_XML_MARKERS = (
    ("word/document.xml", ".docx"),
    ("ppt/presentation.xml", ".pptx"),
    ("xl/workbook.xml", ".xlsx"),
)


class UnsupportedFormatError(ValueError):
    """Raised when a file's extension is not a supported document format."""


@dataclass
class ConversionResult:
    """The Markdown rendering of one document.

    Attributes:
        markdown: The rendered Markdown text. Image references use ``MEDIA_TOKEN``
            as their directory prefix.
        media: Mapping of media filename -> raw bytes for embedded images.
    """

    markdown: str
    media: Dict[str, bytes] = field(default_factory=dict)


def _sniff_open_xml_extension(path: Path) -> Optional[str]:
    """Return the matching modern extension if `path` is an Open XML zip, else None."""
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
    except (zipfile.BadZipFile, OSError):
        return None
    for marker, ext in _OPEN_XML_MARKERS:
        if marker in names:
            return ext
    return None


def _resolve_extension(path: Path) -> Optional[str]:
    """Return the effective document extension for `path`, sniffing content when needed."""
    suffix = path.suffix.lower()
    if suffix in SUPPORTED_EXTENSIONS:
        return suffix
    if suffix in _LEGACY_EXTENSIONS and path.is_file():
        return _sniff_open_xml_extension(path)
    return None


def is_supported(path: Path) -> bool:
    """Return True if the path is a supported document (ignoring temp files)."""
    if path.name.startswith("~$"):
        return False
    return _resolve_extension(path) is not None


def markdown_output_name(path: Path) -> str:
    """Derive the Markdown output filename for a source document.

    The name is ``{stem}-{ext}.md`` so a ``word.docx`` becomes ``word-docx.md``
    and the original format stays visible and collision-free across extensions.
    """
    ext = path.suffix.lstrip(".").lower()
    return f"{path.stem}-{ext}.md"


def convert_file(path: Path) -> ConversionResult:
    """Convert a single document to a :class:`ConversionResult`.

    Dispatches to the per-format converter based on the file extension.

    Raises:
        UnsupportedFormatError: If the extension is not supported.
    """
    ext = _resolve_extension(path)
    if ext == ".docx":
        from . import docx

        return docx.convert(path)
    if ext == ".pptx":
        from . import pptx

        return pptx.convert(path)
    if ext == ".xlsx":
        from . import xlsx

        return xlsx.convert(path)
    if ext == ".pdf":
        from . import pdf

        return pdf.convert(path)
    raise UnsupportedFormatError(
        f"Unsupported format: {path.suffix or '(none)'}. "
        f"Supported: {', '.join(SUPPORTED_EXTENSIONS)}."
    )
