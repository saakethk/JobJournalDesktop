"""Shared typography, colors, and margin configuration for DOCX and PDF exports."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field, field_validator

DOC_FONT_NAME = "Arial"
DOC_FONT_SIZE_PT = 9.0
DOC_ACCENT_HEX = "1F3A5F"
DOC_MUTED_HEX = "555555"
DOC_BODY_HEX = "222222"
DOC_LINK_HEX = "0563C1"
RESUME_MARGIN_INCHES = 0.5
COVER_LETTER_MARGIN_INCHES = 0.75

AVAILABLE_FONTS: tuple[str, ...] = (
    "Arial",
    "Calibri",
    "Helvetica",
    "Georgia",
    "Times New Roman",
    "Garamond",
    "Verdana",
)

_HEX_COLOR_RE = re.compile(r"^#?[0-9A-Fa-f]{6}$")


def _normalize_hex(val: str, field_label: str) -> str:
    clean = str(val or "").strip()
    if not _HEX_COLOR_RE.match(clean):
        raise ValueError(f"{field_label} must be a 6-digit hex color (e.g. #1F3A5F).")
    return f"#{clean.lstrip('#').upper()}"


class ExportStyle(BaseModel):
    """User-configurable styling applied to both DOCX and PDF exports."""

    font_name: str = DOC_FONT_NAME
    font_size_pt: float = Field(default=DOC_FONT_SIZE_PT, ge=6.0, le=14.0)
    margin_inches: float = Field(default=RESUME_MARGIN_INCHES, ge=0.25, le=1.5)
    accent_color: str = f"#{DOC_ACCENT_HEX}"
    body_color: str = f"#{DOC_BODY_HEX}"

    @field_validator("font_name")
    @classmethod
    def _clean_font(cls, v: str) -> str:
        clean = str(v or "").strip()
        return clean or DOC_FONT_NAME

    @field_validator("accent_color")
    @classmethod
    def _clean_accent(cls, v: str) -> str:
        return _normalize_hex(v, "Accent color")

    @field_validator("body_color")
    @classmethod
    def _clean_body(cls, v: str) -> str:
        return _normalize_hex(v, "Primary color")
