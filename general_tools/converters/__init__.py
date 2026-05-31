"""Document converters (docx/pptx/xlsx via stdlib, pdf via pymupdf) to Markdown."""

from .base import (
    SUPPORTED_EXTENSIONS,
    ConversionResult,
    UnsupportedFormatError,
    convert_file,
    is_supported,
    markdown_output_name,
)

__all__ = [
    "SUPPORTED_EXTENSIONS",
    "ConversionResult",
    "UnsupportedFormatError",
    "convert_file",
    "is_supported",
    "markdown_output_name",
]
