"""Design tokens (colors, radii, elevation) shared across Job Journal views."""

from __future__ import annotations

import flet as ft

BG_CANVAS = "#FDFBF7"
BG_SIDEBAR = "#F5EFE8"
BG_COLUMN = "#F5EFE8"
BG_CARD = "#FFFFFF"
BG_TINT = "#FFF0DB"
BG_TINT_HOVER = "#FFE4C2"
BG_CHAT_BOT = "#F5EFE8"
BG_SUBTLE = "#EFEAE2"

BRAND = "#B85314"
BRAND_HOVER = "#9E450F"
SURFACE_SOFT = "#FBF8F3"
SURFACE_TREE = "#FCFBF9"
PEACH_BG = "#FCECD9"
PEACH_FG = "#9A4510"
PEACH_HOVER = "#F5DEC3"
DISABLED_BG = "#E6DDD3"
OVERLAY_SCRIM = "#55211A14"

ACCENT = "#FF8A00"
ACCENT_DARK = "#E07500"
ACCENT_SOFT = "#FCECD9"

TEXT_PRIMARY = "#211A14"
TEXT_SECONDARY = "#5C5249"
TEXT_MUTED = "#786D64"

BORDER = "#EAE1D6"
BORDER_SUBTLE = "#F1EAE0"
BORDER_STRONG = "#D8CCC0"
DANGER = "#C94A4A"
DANGER_TEXT = "#C0392B"
SUCCESS = "#2E7D5B"
SUCCESS_BG = "#E6F4EC"

RADIUS_SM = 8
RADIUS_MD = 12
RADIUS_LG = 16
RADIUS_PILL = 999

CARD_SHADOW = ft.BoxShadow(
    spread_radius=0,
    blur_radius=12,
    color="#12211A14",
    offset=ft.Offset(0, 3),
)

PAPER_SHADOW = ft.BoxShadow(
    spread_radius=0,
    blur_radius=20,
    color="#14211A14",
    offset=ft.Offset(0, 6),
)
