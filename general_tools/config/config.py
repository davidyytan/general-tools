"""Configuration module for general-tools.

Provides Pydantic-based application settings loaded from environment files,
plus helpers for persisting user-level settings. Settings have sensible
defaults and can be overridden via environment variables with the
``GENERAL_TOOLS_`` prefix or via ``general-tools config``.
"""

import re
from pathlib import Path
from typing import Any

from pydantic import Field, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Default config file location (XDG standard)
DEFAULT_CONFIG_PATH = Path.home() / ".config" / "general-tools" / "config.env"


def _get_env_file_paths() -> list[Path]:
    """Get environment file search paths.

    Search order (last found wins in pydantic-settings):
    1. {cwd}/general-tools.env (local override, lowest priority)
    2. ~/.config/general-tools/config.env (XDG standard, highest priority)

    Environment variables always take precedence.
    """
    return [
        Path.cwd() / "general-tools.env",
        Path.home() / ".config" / "general-tools" / "config.env",
    ]


def save_setting(key: str, value: str) -> bool:
    """Save a setting to the user config file.

    Args:
        key: Environment variable name (e.g., 'GENERAL_TOOLS_EXTRACT_MEDIA')
        value: Value to save

    Returns:
        True if saved successfully.
    """
    DEFAULT_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)

    if DEFAULT_CONFIG_PATH.exists():
        content = DEFAULT_CONFIG_PATH.read_text()
        pattern = re.compile(rf"^{key}\s*=.*$", re.MULTILINE)
        if pattern.search(content):
            content = pattern.sub(f'{key}="{value}"', content)
        else:
            content = content.rstrip() + f'\n{key}="{value}"\n'
    else:
        content = f'{key}="{value}"\n'

    DEFAULT_CONFIG_PATH.write_text(content)
    return True


class OfficeToolsSettings(BaseSettings):
    """Application-wide settings.

    All settings have sensible defaults and can be overridden via environment
    variables with the ``GENERAL_TOOLS_`` prefix. Empty strings are treated as
    unset.

    Attributes:
        extract_media: Extract embedded images into a per-file ``.media`` folder.
        recurse: Recurse into subfolders when converting a folder.
        console_width_offset: Offset for console width to prevent border wrapping.
    """

    extract_media: bool = Field(default=True)
    recurse: bool = Field(default=True)
    console_width_offset: int = Field(default=-2)

    @field_validator("console_width_offset", mode="before")
    @classmethod
    def empty_str_to_default_int(cls, v: Any, info: ValidationInfo) -> Any:
        if v == "" or v is None:
            return -2
        return v

    @field_validator("extract_media", "recurse", mode="before")
    @classmethod
    def empty_str_to_default_bool(cls, v: Any, info: ValidationInfo) -> Any:
        if v == "" or v is None:
            return True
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
settings = OfficeToolsSettings()
