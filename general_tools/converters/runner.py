"""Conversion orchestration for general-tools.

Resolves the target (a single file or a folder), creates the output layout,
runs the per-format converters, writes Markdown plus extracted media, and
reports progress using the shared git-tools-style console.

Output layout:
    Single file:  ./<stem>-md-<uuid>/<stem>-<ext>.md
    Folder:       <folder>.parent / <folder>-md-<uuid>/  (mirrors the tree)
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import questionary
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
)

from general_tools.settings.settings import settings

from .base import (
    MEDIA_TOKEN,
    SUPPORTED_EXTENSIONS,
    TYPER_STYLE,
    ConversionResult,
    UnsupportedFormatError,
    console,
    convert_file,
    error,
    info,
    is_supported,
    markdown_output_name,
    print_panel,
    success,
    warning,
    STYLE_DIM,
    STYLE_ERROR,
    STYLE_PRIMARY,
)


class ConversionError(RuntimeError):
    """Raised for user-facing conversion failures (bad path, etc.)."""


@dataclass
class FileOutcome:
    source: Path
    output: Optional[Path]
    media_count: int = 0
    ok: bool = True
    detail: str = ""


class ConversionRunner:
    """Drives file/folder conversion in interactive or non-interactive mode."""

    def __init__(
        self,
        interactive: bool = False,
        extract_media: Optional[bool] = None,
        recurse: Optional[bool] = None,
    ) -> None:
        self.logger = logging.getLogger(self.__class__.__name__)
        self.interactive = interactive
        self.extract_media = settings.extract_media if extract_media is None else extract_media
        self.recurse = settings.recurse if recurse is None else recurse

    # ------------------------------------------------------------------ entry
    def run(self, target: Optional[str], out_dir: Optional[str] = None) -> None:
        """Resolve ``target`` and convert it (file or folder)."""
        resolved = self._resolve_target(target)

        if resolved.is_file():
            if not is_supported(resolved):
                raise ConversionError(
                    f"Unsupported file: {resolved.name}. "
                    f"Supported formats: {', '.join(SUPPORTED_EXTENSIONS)}."
                )
            self._convert_single(resolved, out_dir)
        elif resolved.is_dir():
            self._convert_folder(resolved, out_dir)
        else:
            raise ConversionError(f"Path is neither a file nor a folder: {resolved}")

    def _resolve_target(self, target: Optional[str]) -> Path:
        if target is None:
            if not self.interactive:
                raise ConversionError("No path provided. Pass a file or folder to convert.")
            target = self._prompt_path()
        path = Path(target).expanduser()
        if not path.exists():
            raise ConversionError(f"Path does not exist: {path}")
        return path.resolve()

    def _prompt_path(self) -> str:
        answer = questionary.path(
            "Path to a file or folder to convert:",
            style=TYPER_STYLE,
            qmark="❯",
        ).ask()
        if not answer or not answer.strip():
            raise ConversionError("No path provided.")
        return answer.strip()

    # ------------------------------------------------------------------ single
    def _convert_single(self, src: Path, out_dir: Optional[str]) -> None:
        if out_dir:
            out_base = Path(out_dir).expanduser().resolve()
        else:
            out_base = Path.cwd() / f"{src.stem}-md-{uuid.uuid4().hex[:8]}"
        out_base.mkdir(parents=True, exist_ok=True)

        out_md = out_base / markdown_output_name(src)

        console.print()
        info(f"Source:  {src}")
        info(f"Output:  {out_base}")
        console.print()

        outcome = self._convert_one(src, out_md)
        self._print_summary(out_base, [outcome])

    # ------------------------------------------------------------------ folder
    def _convert_folder(self, folder: Path, out_dir: Optional[str]) -> None:
        files = self._collect_files(folder)
        if not files:
            raise ConversionError(
                f"No supported documents ({', '.join(SUPPORTED_EXTENSIONS)}) found in {folder}."
            )

        if out_dir:
            out_base = Path(out_dir).expanduser().resolve()
        else:
            out_base = folder.parent / f"{folder.name}-md-{uuid.uuid4().hex[:8]}"
        out_base.mkdir(parents=True, exist_ok=True)

        console.print()
        info(f"Source:  {folder}")
        info(f"Output:  {out_base}")
        info(f"Files:   {len(files)}" + ("" if self.recurse else " (top-level only)"))
        console.print()

        outcomes: List[FileOutcome] = []
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            MofNCompleteColumn(),
            console=console,
            transient=True,
        ) as progress:
            task = progress.add_task("Converting", total=len(files))
            for src in files:
                rel = src.relative_to(folder)
                out_md = out_base / rel.parent / markdown_output_name(src)
                out_md.parent.mkdir(parents=True, exist_ok=True)
                progress.update(task, description=f"Converting {rel}")
                outcomes.append(self._convert_one(src, out_md, quiet=True))
                progress.advance(task)

        self._print_summary(out_base, outcomes)

    def _collect_files(self, folder: Path) -> List[Path]:
        it = folder.rglob("*") if self.recurse else folder.glob("*")
        return sorted(p for p in it if p.is_file() and is_supported(p))

    # ------------------------------------------------------------------ helpers
    def _convert_one(self, src: Path, out_md: Path, quiet: bool = False) -> FileOutcome:
        try:
            result = convert_file(src)
        except UnsupportedFormatError as exc:
            if not quiet:
                error(str(exc))
            return FileOutcome(src, None, ok=False, detail="unsupported")
        except Exception as exc:  # noqa: BLE001 - report and continue
            self.logger.error("Failed to convert %s: %s", src, exc, exc_info=True)
            if not quiet:
                error(f"Failed to convert {src.name}: {exc}")
            return FileOutcome(src, None, ok=False, detail=str(exc))

        media_count = self._write_result(result, out_md)
        if not quiet:
            success(f"Wrote {out_md}")
        return FileOutcome(src, out_md, media_count=media_count, ok=True)

    def _write_result(self, result: ConversionResult, out_md: Path) -> int:
        media_dir_name = f"{out_md.stem}-media"
        markdown = result.markdown.replace(MEDIA_TOKEN, media_dir_name)
        out_md.write_text(markdown, encoding="utf-8")

        if not (self.extract_media and result.media):
            return 0

        media_dir = out_md.parent / media_dir_name
        media_dir.mkdir(parents=True, exist_ok=True)
        for name, data in result.media.items():
            (media_dir / name).write_bytes(data)
        return len(result.media)

    def _print_summary(self, out_base: Path, outcomes: List[FileOutcome]) -> None:
        converted = [o for o in outcomes if o.ok]
        failed = [o for o in outcomes if not o.ok]
        total_media = sum(o.media_count for o in converted)

        lines = []
        for o in converted:
            name = o.output.name if o.output else o.source.name
            extra = (
                f" [{STYLE_DIM}](+{o.media_count} media)[/{STYLE_DIM}]"
                if o.media_count
                else ""
            )
            lines.append(f"[{STYLE_DIM}]•[/{STYLE_DIM}] {name}{extra}")
        for o in failed:
            lines.append(
                f"[{STYLE_DIM}]•[/{STYLE_DIM}] {o.source.name} "
                f"[{STYLE_DIM}](failed: {o.detail})[/{STYLE_DIM}]"
            )

        lines.append("")
        lines.append(
            f"[bold]Converted:[/bold] [{STYLE_PRIMARY}]{len(converted)}[/{STYLE_PRIMARY}]"
            + (
                f"   [bold]Failed:[/bold] [{STYLE_ERROR}]{len(failed)}[/{STYLE_ERROR}]"
                if failed
                else ""
            )
            + (
                f"   [bold]Media:[/bold] [{STYLE_PRIMARY}]{total_media}[/{STYLE_PRIMARY}]"
                if total_media
                else ""
            )
        )
        lines.append(f"[bold]Output:[/bold] [{STYLE_PRIMARY}]{out_base}[/{STYLE_PRIMARY}]")

        print_panel("\n".join(lines), title="Conversion Summary")
        console.print()
        if failed and not converted:
            error("No files converted.")
        elif failed:
            warning(f"Completed with {len(failed)} failure(s).")
        else:
            success("Conversion complete.")
