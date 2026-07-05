"""Unit tests for the settings module: file locations, migration, persistence."""

from __future__ import annotations

from pathlib import Path

import pytest

from general_tools.settings import settings as settings_module
from general_tools.settings.settings import (
    reload_settings,
    save_setting,
    settings,
)


@pytest.fixture
def patched_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """Point the module's legacy/default settings paths into tmp_path."""
    legacy = tmp_path / ".config" / "general-tools" / "config.env"
    default = tmp_path / ".general-tools" / "settings.env"
    monkeypatch.setattr(settings_module, "LEGACY_SETTINGS_PATH", legacy)
    monkeypatch.setattr(settings_module, "DEFAULT_SETTINGS_PATH", default)
    return legacy, default


def test_migration_moves_legacy_file(patched_paths: tuple[Path, Path]):
    legacy, default = patched_paths
    legacy.parent.mkdir(parents=True)
    legacy.write_text('GENERAL_TOOLS_RECURSE="false"\n')

    settings_module._migrate_legacy_settings_file()

    assert not legacy.exists()
    assert default.read_text() == 'GENERAL_TOOLS_RECURSE="false"\n'


def test_migration_skipped_when_settings_env_exists(patched_paths: tuple[Path, Path]):
    legacy, default = patched_paths
    legacy.parent.mkdir(parents=True)
    legacy.write_text('GENERAL_TOOLS_RECURSE="false"\n')
    default.parent.mkdir(parents=True)
    default.write_text('GENERAL_TOOLS_RECURSE="true"\n')

    settings_module._migrate_legacy_settings_file()

    # Neither file is touched once settings.env exists.
    assert legacy.exists()
    assert default.read_text() == 'GENERAL_TOOLS_RECURSE="true"\n'


def test_env_file_paths_include_legacy_only_until_settings_env_exists(
    patched_paths: tuple[Path, Path],
):
    legacy, default = patched_paths
    legacy.parent.mkdir(parents=True)
    legacy.write_text("")

    paths = settings_module._get_env_file_paths()
    assert paths[-1] == default
    assert legacy in paths

    # Once settings.env exists, a stale legacy file must not shadow it.
    default.parent.mkdir(parents=True)
    default.write_text("")
    paths = settings_module._get_env_file_paths()
    assert legacy not in paths
    assert paths[-1] == default


def test_save_setting_creates_updates_and_appends(patched_paths: tuple[Path, Path]):
    _, default = patched_paths

    save_setting("GENERAL_TOOLS_RECURSE", "false")
    assert default.read_text() == 'GENERAL_TOOLS_RECURSE="false"\n'

    # Update in place, no duplicate line.
    save_setting("GENERAL_TOOLS_RECURSE", "true")
    content = default.read_text()
    assert content.count("GENERAL_TOOLS_RECURSE") == 1
    assert 'GENERAL_TOOLS_RECURSE="true"' in content

    # Append a second key without disturbing the first.
    save_setting("GENERAL_TOOLS_EXTRACT_MEDIA", "false")
    content = default.read_text()
    assert 'GENERAL_TOOLS_RECURSE="true"' in content
    assert 'GENERAL_TOOLS_EXTRACT_MEDIA="false"' in content


def test_save_setting_preserves_backslashes_on_update(patched_paths: tuple[Path, Path]):
    """Updating an existing key must keep backslashes literal.

    The update path runs the value through re.sub; a plain string replacement
    would parse sequences like ``\\t`` as escapes or group references.
    """
    _, default = patched_paths

    save_setting("GENERAL_TOOLS_EXTRACT_MEDIA", "placeholder")
    save_setting("GENERAL_TOOLS_EXTRACT_MEDIA", "C:\\temp\\1")

    assert 'GENERAL_TOOLS_EXTRACT_MEDIA="C:\\temp\\1"' in default.read_text()


def test_reload_settings_refreshes_singleton(monkeypatch: pytest.MonkeyPatch):
    original = settings.recurse
    monkeypatch.setenv("GENERAL_TOOLS_RECURSE", "false" if original else "true")
    reload_settings()
    try:
        assert settings.recurse is (not original)
    finally:
        monkeypatch.delenv("GENERAL_TOOLS_RECURSE")
        reload_settings()
    assert settings.recurse is original
