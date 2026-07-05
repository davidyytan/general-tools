"""Settings module for general-tools.

Provides Pydantic-based application settings loaded from environment files,
plus helpers for persisting user-level settings. Settings have sensible
defaults and can be overridden via environment variables with the
``GENERAL_TOOLS_`` prefix or via ``general-tools settings``.
"""

import re
from pathlib import Path
from typing import Any

from pydantic import Field, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Default settings file location. A single self-contained ~/.general-tools/
# folder so a full reset is just `rm -rf ~/.general-tools`.
DEFAULT_SETTINGS_PATH = Path.home() / ".general-tools" / "settings.env"

# Pre-rename location: settings used to live in the XDG config folder. The
# file is moved to ~/.general-tools/settings.env once on import; the legacy
# path stays in the search list only as a fallback in case that move fails
# (e.g. permissions).
LEGACY_SETTINGS_PATH = Path.home() / ".config" / "general-tools" / "config.env"


def _migrate_legacy_settings_file() -> None:
    """One-time move of ~/.config/general-tools/config.env to ~/.general-tools/settings.env."""
    if LEGACY_SETTINGS_PATH.exists() and not DEFAULT_SETTINGS_PATH.exists():
        try:
            DEFAULT_SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
            LEGACY_SETTINGS_PATH.replace(DEFAULT_SETTINGS_PATH)
        except OSError:
            pass


_migrate_legacy_settings_file()


def _get_env_file_paths() -> list[Path]:
    """Get environment file search paths.

    Search order (last found wins in pydantic-settings):
    1. {cwd}/general-tools.env (local override, lowest priority)
    2. ~/.config/general-tools/config.env (legacy, consulted only until settings.env exists)
    3. ~/.general-tools/settings.env (user-global, highest priority)

    The legacy file is dropped from the list as soon as settings.env exists, so
    a stale config.env left behind by a failed migration can never shadow
    settings.env.

    Environment variables (e.g., GENERAL_TOOLS_RECURSE) always take precedence.

    Returns:
        List of Path objects to search for env file
    """
    paths = [Path.cwd() / "general-tools.env"]
    if LEGACY_SETTINGS_PATH.exists() and not DEFAULT_SETTINGS_PATH.exists():
        paths.append(LEGACY_SETTINGS_PATH)
    paths.append(DEFAULT_SETTINGS_PATH)
    return paths


def save_setting(key: str, value: str) -> bool:
    """Save a setting to the settings file.

    Args:
        key: Environment variable name (e.g., 'GENERAL_TOOLS_EXTRACT_MEDIA')
        value: Value to save

    Returns:
        True if saved successfully, False otherwise
    """
    # Ensure settings directory exists
    DEFAULT_SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)

    # Read existing content or start fresh
    if DEFAULT_SETTINGS_PATH.exists():
        content = DEFAULT_SETTINGS_PATH.read_text()
        pattern = re.compile(rf"^{key}\s*=.*$", re.MULTILINE)
        if pattern.search(content):
            # Update existing key. A callable replacement keeps backslashes in
            # the value literal; a string replacement would parse them as
            # regex group references.
            content = pattern.sub(lambda _match: f'{key}="{value}"', content)
        else:
            # Append new key
            content = content.rstrip() + f'\n{key}="{value}"\n'
    else:
        content = f'{key}="{value}"\n'

    DEFAULT_SETTINGS_PATH.write_text(content)
    return True


class GeneralToolsSettings(BaseSettings):
    """Application-wide settings loaded from environment variables.

    All settings have sensible defaults and can be overridden via environment
    variables with the ``GENERAL_TOOLS_`` prefix. Empty strings are treated as
    unset.

    Attributes:
        extract_media: Extract embedded images into a per-file media folder.
        recurse: Recurse into subfolders when converting a folder.
        console_width_offset: Offset for console width to prevent border wrapping.
    """

    extract_media: bool = Field(default=True)
    recurse: bool = Field(default=True)
    console_width_offset: int = Field(default=-2)

    @field_validator("console_width_offset", mode="before")
    @classmethod
    def empty_str_to_default_int(cls, v: Any, info: ValidationInfo) -> Any:
        """Convert empty strings to the field default for int fields."""
        if v == "" or v is None:
            return cls.model_fields[info.field_name].default
        return v

    @field_validator("extract_media", "recurse", mode="before")
    @classmethod
    def empty_str_to_default_bool(cls, v: Any, info: ValidationInfo) -> Any:
        """Convert empty strings to the field default for bool fields."""
        if v == "" or v is None:
            return cls.model_fields[info.field_name].default
        if isinstance(v, str):
            return v.strip().lower() in ("1", "true", "yes", "on")
        return v

    model_config = SettingsConfigDict(
        env_prefix="GENERAL_TOOLS_",
        env_file=[str(p) for p in _get_env_file_paths()],
        env_file_encoding="utf-8",
        extra="ignore",
    )


# Singleton instance for application-wide access
settings = GeneralToolsSettings()


def reload_settings() -> None:
    """Re-read the settings files into the module-level singleton.

    The interactive menu can edit settings and then run a content command in
    the same process; converters read this singleton, so it must be refreshed
    in place after the settings detour.
    """
    settings.__dict__.update(GeneralToolsSettings().__dict__)
