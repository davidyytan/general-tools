"""CLI-level tests via Typer's CliRunner, focused on exit codes and routing."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from general_tools.cli import app

runner = CliRunner()


def test_help_lists_commands():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "convert" in result.stdout
    assert "config" in result.stdout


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
