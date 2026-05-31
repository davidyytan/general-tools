"""General Tools CLI - Typer-based command line interface.

Currently exposes a ``convert`` subcommand that turns Word (.docx),
PowerPoint (.pptx), Excel (.xlsx), and PDF (.pdf) into LLM-friendly Markdown.
Run ``general-tools`` with no arguments for an interactive menu,
``general-tools convert <path>`` for direct use, or simply
``general-tools <path>`` as a shortcut for ``convert``.
"""

import logging
import sys
from typing import Annotated, List, Optional

import click
import questionary
import typer
import typer.rich_utils
from questionary import Choice
from rich.console import Console
from typer.core import TyperGroup

from general_tools.config.config import settings
from general_tools.converters.base import TYPER_STYLE, console, error, warning

# Override Typer's console with configurable width offset for terminal border wrapping
_typer_width = Console(force_terminal=True).width
_width_offset = settings.console_width_offset
typer.rich_utils.MAX_WIDTH = _typer_width + _width_offset if _typer_width else 80

# ============================================================================
# CLI Application
# ============================================================================


try:
    # Typer >= 0.20 vendors its own copy of click under ``typer._click``;
    # its UsageError class is distinct from the user-facing ``click.UsageError``.
    from typer._click.exceptions import UsageError as _TyperUsageError
except ImportError:
    _TyperUsageError = click.UsageError

_USAGE_ERRORS: tuple = (click.UsageError, _TyperUsageError)


class DefaultCommandGroup(TyperGroup):
    """Typer group that treats an unknown first argument as a path for ``convert``.

    This lets ``general-tools report.xlsx`` work as a shortcut for
    ``general-tools convert report.xlsx`` while keeping the ``convert`` and
    ``config`` subcommands available.
    """

    def resolve_command(self, ctx: click.Context, args: List[str]):
        try:
            return super().resolve_command(ctx, args)
        except _USAGE_ERRORS:
            # First token is not a known command and not an option -> assume it
            # (and the rest) are arguments for the default `convert` command.
            if args and not args[0].startswith("-"):
                return super().resolve_command(ctx, ["convert", *args])
            raise


app = typer.Typer(
    cls=DefaultCommandGroup,
    help="A general-purpose CLI toolkit. Currently: convert Word/PowerPoint/Excel/PDF documents to LLM-friendly Markdown.",
    invoke_without_command=True,
    no_args_is_help=False,
    context_settings={"help_option_names": ["-h", "--help"]},
)


def _setup_logging(level: int = logging.INFO) -> None:
    """Configure logging for the application."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def _has_interactive_terminal() -> bool:
    """Return True when stdin and stdout are interactive terminals."""
    return sys.stdin.isatty() and sys.stdout.isatty()


# ============================================================================
# Main Callback
# ============================================================================


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context) -> None:
    """Show interactive menu when no subcommand is provided."""
    _setup_logging()

    if ctx.invoked_subcommand is None:
        if not _has_interactive_terminal():
            typer.echo(ctx.get_help())
            raise typer.Exit(0)

        try:
            choice = questionary.select(
                "Select command:",
                choices=[
                    Choice("convert", value="convert"),
                    Choice("config", value="config"),
                    Choice("exit", value="exit"),
                ],
                style=TYPER_STYLE,
                qmark="❯",
                pointer="›",
                instruction="",
            ).ask()
        except KeyboardInterrupt:
            warning("Operation cancelled by user.")
            raise typer.Exit(0)

        if choice is None or choice == "exit":
            raise typer.Exit(0)

        if choice == "config":
            ctx.invoke(config)
        else:
            ctx.invoke(convert, interactive=True)


# ============================================================================
# Convert Command
# ============================================================================


@app.command()
def convert(
    path: Annotated[
        Optional[str],
        typer.Argument(help="File or folder to convert (.docx, .pptx, .xlsx)"),
    ] = None,
    out_dir: Annotated[
        Optional[str],
        typer.Option("--out-dir", "-o", help="Output directory (overrides the default location)"),
    ] = None,
    media: Annotated[
        Optional[bool],
        typer.Option("--media/--no-media", help="Extract embedded images into a per-file .media folder"),
    ] = None,
    recurse: Annotated[
        Optional[bool],
        typer.Option("--recurse/--no-recurse", help="Recurse into subfolders when converting a folder"),
    ] = None,
    interactive: Annotated[
        bool,
        typer.Option("--interactive", "-i", hidden=True, help="Run in interactive mode"),
    ] = False,
) -> None:
    """Convert a document (or folder of documents) to Markdown.

    A single file is written to ./general-md-<uuid>/<name>-<ext>.md.
    A folder is converted into <folder>-general-md/ beside it, mirroring the tree.

    Examples:
        general-tools convert report.docx
        general-tools convert ./decks --no-media
        general-tools convert ./docs -o ./out
    """
    from general_tools.converters.runner import ConversionError, ConversionRunner

    try:
        runner = ConversionRunner(
            interactive=interactive,
            extract_media=media,
            recurse=recurse,
        )
        runner.run(path, out_dir)
    except KeyboardInterrupt:
        warning("Operation cancelled by user.")
        raise typer.Exit(0)
    except ConversionError as e:
        error(str(e))
        raise typer.Exit(1)
    except Exception as e:
        logging.error(f"Unexpected error: {e}", exc_info=True)
        error("An unexpected error occurred. Please check the logs.")
        raise typer.Exit(1)


# ============================================================================
# Config Command
# ============================================================================


@app.command()
def config() -> None:
    """Configure general-tools settings interactively.

    Settings are saved to ~/.config/general-tools/config.env
    """
    from general_tools.config.config import save_setting
    from general_tools.converters.base import success

    if not _has_interactive_terminal():
        error("general-tools config requires an interactive terminal.")
        raise typer.Exit(1)

    DEFAULTS = {
        "extract_media": True,
        "recurse": True,
        "console_width_offset": -2,
    }

    current = {
        "extract_media": settings.extract_media,
        "recurse": settings.recurse,
        "console_width_offset": settings.console_width_offset,
    }

    def fmt_bool(v: bool) -> str:
        return "true" if v else "false"

    def build_choices():
        return [
            Choice(f"Extract media: {fmt_bool(current['extract_media'])}", value="extract_media"),
            Choice(f"Recurse subfolders: {fmt_bool(current['recurse'])}", value="recurse"),
            Choice(f"Console width offset: {current['console_width_offset']}", value="console_width_offset"),
            Choice("Done", value="done"),
        ]

    try:
        while True:
            choice = questionary.select(
                "Select setting to edit:",
                choices=build_choices(),
                style=TYPER_STYLE,
                qmark="❯",
                pointer="›",
                instruction="",
            ).ask()

            if choice is None or choice == "done":
                break

            if choice in ("extract_media", "recurse"):
                label = "Extract media" if choice == "extract_media" else "Recurse subfolders"
                # Order choices so the current value is first (cursor starts there).
                ordered = ["Yes", "No"] if current[choice] else ["No", "Yes"]
                value_choice = questionary.select(
                    f"{label}:",
                    choices=ordered,
                    style=TYPER_STYLE,
                    qmark="❯",
                    pointer="›",
                    instruction="",
                ).ask()
                if value_choice:
                    new_val = value_choice == "Yes"
                    env_key = f"GENERAL_TOOLS_{choice.upper()}"
                    save_setting(env_key, "true" if new_val else "false")
                    current[choice] = new_val
                    console.print()
                    success(f"{label} set to {fmt_bool(new_val)}")

            elif choice == "console_width_offset":
                offset_input = questionary.text(
                    f"Console width offset (current: {current['console_width_offset']}, default: {DEFAULTS['console_width_offset']}):",
                    default=str(current["console_width_offset"]),
                    style=TYPER_STYLE,
                    qmark="❯",
                    instruction="",
                ).ask()
                if offset_input is not None and offset_input.strip():
                    try:
                        offset = int(offset_input)
                        save_setting("GENERAL_TOOLS_CONSOLE_WIDTH_OFFSET", str(offset))
                        current["console_width_offset"] = offset
                        console.print()
                        success(f"Console width offset set to {offset}")
                    except ValueError:
                        console.print()
                        warning("Invalid integer value.")

            console.print()
    except KeyboardInterrupt:
        warning("Operation cancelled by user.")
        raise typer.Exit(0)


if __name__ == "__main__":
    app()
