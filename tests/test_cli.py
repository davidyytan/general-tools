"""CLI-level tests via Typer's CliRunner, focused on exit codes and routing."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from general_tools.cli import _build_settings_choices, app

runner = CliRunner()


def test_help_lists_commands():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "convert" in result.stdout
    assert "settings" in result.stdout


def test_convert_single_file_exit_zero(docx_file: Path, tmp_path: Path):
    out = tmp_path / "out"
    result = runner.invoke(app, ["convert", str(docx_file), "--out-dir", str(out)])
    assert result.exit_code == 0
    assert (out / "report-docx.md").exists()


def test_bare_path_shortcut_routes_to_convert(xlsx_file: Path, tmp_path: Path):
    out = tmp_path / "out"
    result = runner.invoke(app, [str(xlsx_file), "--out-dir", str(out)])
    assert result.exit_code == 0
    assert (out / "budget-xlsx.md").exists()


def test_convert_missing_path_exit_one(tmp_path: Path):
    result = runner.invoke(app, ["convert", str(tmp_path / "nope.docx")])
    assert result.exit_code == 1


def test_convert_unsupported_file_exit_one(tmp_path: Path):
    bad = tmp_path / "notes.txt"
    bad.write_text("hi")
    result = runner.invoke(app, ["convert", str(bad)])
    assert result.exit_code == 1


def test_convert_no_path_non_interactive_exit_one():
    result = runner.invoke(app, ["convert"])
    assert result.exit_code == 1


def test_settings_requires_interactive_terminal():
    with patch("general_tools.cli.questionary.select") as select_mock:
        result = runner.invoke(app, ["settings"])

    assert result.exit_code == 1
    assert "general-tools settings requires an interactive terminal." in result.output
    select_mock.assert_not_called()


def test_config_command_is_gone(tmp_path: Path):
    # `config` is no longer a command; the bare-path shortcut routes it to
    # `convert`, which fails because no such path exists.
    result = runner.invoke(app, ["config"])

    assert result.exit_code != 0


def test_settings_direct_value_works_without_terminal(tmp_path: Path):
    from general_tools.settings import settings as settings_module

    path = tmp_path / "settings.env"
    with patch.object(settings_module, "DEFAULT_SETTINGS_PATH", path):
        result = runner.invoke(app, ["settings", "extract-media", "false"])

    assert result.exit_code == 0
    assert "Extract media set to" in result.output
    assert 'GENERAL_TOOLS_EXTRACT_MEDIA="false"' in path.read_text()


def test_settings_direct_value_rejects_invalid_bool():
    result = runner.invoke(app, ["settings", "recurse", "maybe"])

    assert result.exit_code == 1
    assert "Invalid value: maybe" in result.output


def test_settings_direct_negative_value_parses_as_value(tmp_path: Path):
    from general_tools.settings import settings as settings_module

    path = tmp_path / "settings.env"
    with patch.object(settings_module, "DEFAULT_SETTINGS_PATH", path):
        result = runner.invoke(app, ["settings", "console-width-offset", "-3"])

    assert result.exit_code == 0
    assert "Console width offset set to" in result.output
    assert 'GENERAL_TOOLS_CONSOLE_WIDTH_OFFSET="-3"' in path.read_text()


def test_settings_direct_value_rejects_invalid_int(tmp_path: Path):
    from general_tools.settings import settings as settings_module

    path = tmp_path / "settings.env"
    with patch.object(settings_module, "DEFAULT_SETTINGS_PATH", path):
        result = runner.invoke(app, ["settings", "console-width-offset", "wide"])

    assert result.exit_code == 1
    assert "Invalid integer value." in result.output
    assert not path.exists()


def test_settings_unknown_name_errors():
    result = runner.invoke(app, ["settings", "bogus"])

    assert result.exit_code == 1
    assert "Unknown setting: bogus" in result.output
    assert "extract-media" in result.output


def test_settings_choices_show_all_settings_then_done():
    state = {
        "extract_media": True,
        "recurse": False,
        "console_width_offset": -2,
    }

    titles = [choice.title for choice in _build_settings_choices(state)]

    assert titles == [
        "Extract media: true",
        "Recurse subfolders: false",
        "Console width offset: -2",
        "Done",
    ]


def test_settings_choices_last_row_uses_done_label():
    state = {
        "extract_media": True,
        "recurse": True,
        "console_width_offset": -2,
    }

    titles = [
        choice.title
        for choice in _build_settings_choices(state, done_label="← Back")
    ]

    assert titles[-1] == "← Back"
