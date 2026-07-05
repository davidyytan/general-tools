"""General Tools CLI - Typer-based command line interface.

Currently exposes a ``convert`` subcommand that turns Word (.docx),
PowerPoint (.pptx), Excel (.xlsx), and PDF (.pdf) into LLM-friendly Markdown.
Run ``general-tools`` with no arguments for an interactive menu,
``general-tools convert <path>`` for direct use, or simply
``general-tools <path>`` as a shortcut for ``convert``.
"""

import logging
import sys
from typing import Annotated, Any, Callable, List, Optional

import click
import questionary
import typer
import typer.rich_utils
from prompt_toolkit.key_binding import KeyBindings, merge_key_bindings
from questionary import Choice
from rich.console import Console
from typer.core import TyperGroup

from general_tools.settings.settings import (
    GeneralToolsSettings,
    reload_settings,
    settings,
)
from general_tools.converters.base import TYPER_STYLE, console, success, warning, error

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
    ``settings`` subcommands available.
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


# Sentinel Choice value meaning "go up one menu level" in settings menus.
_BACK = "__general_tools_back__"


def _back_choice() -> Choice:
    return Choice("← Back", value=_BACK)


def _ask_with_back(question: questionary.Question) -> Any:
    """Ask ``question`` with Esc bound to go back one level.

    Esc makes the prompt return None, which callers treat like "← Back".
    Ctrl+C still raises KeyboardInterrupt and exits the whole command.
    """
    esc_bindings = KeyBindings()

    @esc_bindings.add("escape", eager=True)
    def _cancel(event: Any) -> None:
        event.app.exit(result=None)

    application = question.application
    existing = application.key_bindings
    application.key_bindings = (
        merge_key_bindings([existing, esc_bindings]) if existing else esc_bindings
    )
    return question.unsafe_ask()


# ============================================================================
# Main Callback
# ============================================================================


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context) -> None:
    """Show interactive menu when no subcommand is provided."""
    _setup_logging()

    if ctx.invoked_subcommand is not None:
        return
    if not _has_interactive_terminal():
        typer.echo(ctx.get_help())
        raise typer.Exit(0)

    while True:
        try:
            choice = questionary.select(
                "Select command:",
                choices=[
                    Choice("convert", value="convert"),
                    Choice("settings", value="settings"),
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

        # Settings is a detour, not a destination: leaving it lands back here.
        if choice == "settings":
            try:
                _run_settings_menu(done_label="← Back")
            except (KeyboardInterrupt, EOFError):
                warning("Operation cancelled by user.")
                raise typer.Exit(0)
            # Converters read the settings singleton; pick up any edits.
            reload_settings()
            continue

        ctx.invoke(convert, interactive=True)
        return


# ============================================================================
# Convert Command
# ============================================================================


@app.command()
def convert(
    path: Annotated[
        Optional[str],
        typer.Argument(help="File or folder to convert (.docx, .pptx, .xlsx, .pdf)"),
    ] = None,
    out_dir: Annotated[
        Optional[str],
        typer.Option("--out-dir", "-o", help="Output directory (overrides the default location)"),
    ] = None,
    media: Annotated[
        Optional[bool],
        typer.Option("--media/--no-media", help="Extract embedded images into a per-file media folder"),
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

    A single file is written to ./<name>-md-<uuid>/<name>-<ext>.md.
    A folder is converted into <folder>-md-<uuid>/ beside it, mirroring the tree.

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
# Settings Command
# ============================================================================

# Defaults shown alongside settings prompts, sourced from the pydantic field
# defaults so they cannot drift from what an unset value actually resolves to.
_SETTING_DEFAULTS = {
    "extract_media": GeneralToolsSettings.model_fields["extract_media"].default,
    "recurse": GeneralToolsSettings.model_fields["recurse"].default,
    "console_width_offset": GeneralToolsSettings.model_fields["console_width_offset"].default,
}

_TRUE_VALUES = ("1", "true", "yes", "on")
_FALSE_VALUES = ("0", "false", "no", "off")


def _fmt_bool(value: bool) -> str:
    return "true" if value else "false"


def _load_settings_state() -> dict[str, Any]:
    """Re-read persisted settings; the import-time singleton would be stale
    when the menu is re-entered after edits in the same session."""
    fresh = GeneralToolsSettings()
    return {
        "extract_media": fresh.extract_media,
        "recurse": fresh.recurse,
        "console_width_offset": fresh.console_width_offset,
    }


def _build_settings_choices(
    state: dict[str, Any],
    *,
    done_label: str = "Done",
) -> list[Choice]:
    """Build the top-level settings menu."""
    return [
        Choice(f"Extract media: {_fmt_bool(state['extract_media'])}", value="extract-media"),
        Choice(f"Recurse subfolders: {_fmt_bool(state['recurse'])}", value="recurse"),
        Choice(f"Console width offset: {state['console_width_offset']}", value="console-width-offset"),
        Choice(done_label, value="done"),
    ]


def _edit_bool(
    state: dict[str, Any],
    *,
    state_key: str,
    env_var: str,
    label: str,
    value: Optional[str] = None,
) -> None:
    from general_tools.settings.settings import save_setting

    direct = value is not None
    if not direct:
        current = state[state_key]
        # Order choices so the current value is first (cursor starts there).
        ordered = ["Yes", "No"] if current else ["No", "Yes"]
        selection = _ask_with_back(
            questionary.select(
                f"{label} (current: {_fmt_bool(current)}, default: {_fmt_bool(_SETTING_DEFAULTS[state_key])}):",
                choices=[*ordered, _back_choice()],
                style=TYPER_STYLE,
                qmark="❯",
                pointer="›",
                instruction="",
            )
        )
        if selection is None or selection == _BACK:
            return
        new_value = selection == "Yes"
    else:
        normalized = value.strip().lower()
        if normalized in _TRUE_VALUES:
            new_value = True
        elif normalized in _FALSE_VALUES:
            new_value = False
        else:
            error(f"Invalid value: {value}. Use true or false.")
            raise typer.Exit(1)

    save_setting(env_var, _fmt_bool(new_value))
    state[state_key] = new_value
    console.print()
    success(f"{label} set to {_fmt_bool(new_value)}")


def _edit_extract_media(state: dict[str, Any], value: Optional[str] = None) -> None:
    _edit_bool(
        state,
        state_key="extract_media",
        env_var="GENERAL_TOOLS_EXTRACT_MEDIA",
        label="Extract media",
        value=value,
    )


def _edit_recurse(state: dict[str, Any], value: Optional[str] = None) -> None:
    _edit_bool(
        state,
        state_key="recurse",
        env_var="GENERAL_TOOLS_RECURSE",
        label="Recurse subfolders",
        value=value,
    )


def _edit_console_width_offset(state: dict[str, Any], value: Optional[str] = None) -> None:
    from general_tools.settings.settings import save_setting

    direct = value is not None
    if not direct:
        value = _ask_with_back(
            questionary.text(
                f"Console width offset (current: {state['console_width_offset']}, default: {_SETTING_DEFAULTS['console_width_offset']}):",
                default=str(state["console_width_offset"]),
                style=TYPER_STYLE,
                qmark="❯",
                instruction="",
            )
        )
        if value is None or not value.strip():
            return

    try:
        offset = int(value)
    except ValueError:
        if direct:
            error("Invalid integer value.")
            raise typer.Exit(1)
        console.print()
        warning("Invalid integer value.")
        return

    save_setting("GENERAL_TOOLS_CONSOLE_WIDTH_OFFSET", str(offset))
    state["console_width_offset"] = offset
    console.print()
    success(f"Console width offset set to {offset}")


# Menu order, and the names accepted by `general-tools settings <name> [value]`.
_SETTINGS_EDITORS: dict[str, Callable[..., None]] = {
    "extract-media": _edit_extract_media,
    "recurse": _edit_recurse,
    "console-width-offset": _edit_console_width_offset,
}


def _run_settings_menu(*, done_label: str = "Done") -> None:
    """Interactive settings menu; Esc or the last row leaves it."""
    state = _load_settings_state()
    while True:
        choice = _ask_with_back(
            questionary.select(
                "Select setting to edit:",
                choices=_build_settings_choices(state, done_label=done_label),
                style=TYPER_STYLE,
                qmark="❯",
                pointer="›",
                instruction="",
            )
        )
        if choice is None or choice == "done":
            return
        _SETTINGS_EDITORS[choice](state)
        console.print()


# ignore_unknown_options lets negative values parse as the positional value
# (e.g. `general-tools settings console-width-offset -3`), which Click would
# otherwise reject as an unknown option. Known options like --help still work.
@app.command(name="settings", context_settings={"ignore_unknown_options": True})
def settings_command(
    name: Annotated[
        Optional[str],
        typer.Argument(
            help="Setting to edit: " + " · ".join(_SETTINGS_EDITORS),
            show_default=False,
        ),
    ] = None,
    value: Annotated[
        Optional[str],
        typer.Argument(help="New value; omit to edit interactively", show_default=False),
    ] = None,
) -> None:
    """Edit general-tools settings.

    Bare ``general-tools settings`` opens an interactive picker;
    ``general-tools settings <name> [value]`` goes straight to one setting.
    Values are saved to ~/.general-tools/settings.env.
    """
    try:
        if name is not None:
            key = name.strip().lower().replace("_", "-")
            editor = _SETTINGS_EDITORS.get(key)
            if editor is None:
                error(f"Unknown setting: {name}. One of: {' · '.join(_SETTINGS_EDITORS)}")
                raise typer.Exit(1)
            if value is None and not _has_interactive_terminal():
                error("general-tools settings requires an interactive terminal (or pass a value).")
                raise typer.Exit(1)
            editor(_load_settings_state(), value)
            return

        if not _has_interactive_terminal():
            error("general-tools settings requires an interactive terminal.")
            raise typer.Exit(1)
        _run_settings_menu()
    except (KeyboardInterrupt, EOFError):
        warning("Operation cancelled by user.")
        raise typer.Exit(0)


if __name__ == "__main__":
    app()
