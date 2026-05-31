"""End-to-end tests for ConversionRunner: output layout, media, folder mode."""

from __future__ import annotations

from pathlib import Path

import pytest

from general_tools.converters.base import MEDIA_TOKEN
from general_tools.converters.runner import ConversionError, ConversionRunner


def test_single_file_writes_markdown_and_media(docx_file: Path, tmp_path: Path):
    out = tmp_path / "out"
    ConversionRunner().run(str(docx_file), str(out))

    md_path = out / "report-docx.md"
    assert md_path.exists()
    text = md_path.read_text()
    # The MEDIA_TOKEN placeholder is rewritten to the real per-file media dir.
    assert MEDIA_TOKEN not in text
    assert "report-docx-media/image1.png" in text
    assert (out / "report-docx-media" / "image1.png").exists()


def test_no_media_flag_skips_extraction(docx_file: Path, tmp_path: Path):
    out = tmp_path / "out"
    ConversionRunner(extract_media=False).run(str(docx_file), str(out))
    assert (out / "report-docx.md").exists()
    assert not (out / "report-docx-media").exists()


def test_folder_conversion_mirrors_all_supported_files(sample_dir: Path, tmp_path: Path):
    out = tmp_path / "out"
    ConversionRunner().run(str(sample_dir), str(out))
    assert (out / "report-docx.md").exists()
    assert (out / "deck-pptx.md").exists()
    assert (out / "budget-xlsx.md").exists()
    assert (out / "report-pdf.md").exists()


def test_missing_path_raises(tmp_path: Path):
    with pytest.raises(ConversionError):
        ConversionRunner().run(str(tmp_path / "does-not-exist"))


def test_empty_folder_raises(tmp_path: Path):
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(ConversionError):
        ConversionRunner().run(str(empty))


def test_none_path_non_interactive_raises():
    with pytest.raises(ConversionError):
        ConversionRunner(interactive=False).run(None)
