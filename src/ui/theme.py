"""Design tokens and reusable styled components matching Job Journal — Refined UX."""

import flet as ft

# Color Palette
BG_CANVAS = "#FDFBF7"
BG_SIDEBAR = "#F5EFE8"
BG_COLUMN = "#F5EFE8"
BG_CARD = "#FFFFFF"
BG_TINT = "#FFF0DB"
BG_TINT_HOVER = "#FFE4C2"
BG_CHAT_BOT = "#F5EFE8"
BG_SUBTLE = "#EFEAE2"

ACCENT = "#FF8A00"
ACCENT_DARK = "#E07500"
ACCENT_SOFT = "#FCECD9"

TEXT_PRIMARY = "#211A14"
TEXT_SECONDARY = "#5C5249"
TEXT_MUTED = "#786D64"

BORDER = "#EAE1D6"
BORDER_STRONG = "#D8CCC0"
DANGER = "#C94A4A"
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


def primary_button(
    text: str,
    on_click=None,
    icon: str | None = None,
    disabled: bool = False,
    expand: bool = False,
) -> ft.Button:
    return ft.Button(
        content=text,
        icon=icon,
        on_click=on_click,
        disabled=disabled,
        expand=True if expand else None,
        style=ft.ButtonStyle(
            bgcolor={
                ft.ControlState.DEFAULT: ACCENT,
                ft.ControlState.HOVERED: ACCENT_DARK,
                ft.ControlState.DISABLED: BORDER_STRONG,
            },
            color={
                ft.ControlState.DEFAULT: "#FFFFFF",
                ft.ControlState.DISABLED: "#FFFFFF",
            },
            shape=ft.RoundedRectangleBorder(radius=RADIUS_SM),
            padding=ft.Padding.symmetric(horizontal=16, vertical=11),
            elevation=0,
        ),
    )


def soft_button(
    text: str,
    on_click=None,
    icon: str | None = None,
    disabled: bool = False,
    expand: bool = False,
) -> ft.Button:
    return ft.Button(
        content=text,
        icon=icon,
        on_click=on_click,
        disabled=disabled,
        expand=True if expand else None,
        style=ft.ButtonStyle(
            bgcolor={
                ft.ControlState.DEFAULT: BG_TINT,
                ft.ControlState.HOVERED: BG_TINT_HOVER,
                ft.ControlState.DISABLED: BG_SUBTLE,
            },
            color={
                ft.ControlState.DEFAULT: TEXT_PRIMARY,
                ft.ControlState.DISABLED: TEXT_MUTED,
            },
            shape=ft.RoundedRectangleBorder(radius=RADIUS_SM),
            padding=ft.Padding.symmetric(horizontal=14, vertical=10),
            elevation=0,
        ),
    )


def outline_button(
    text: str,
    on_click=None,
    icon: str | None = None,
    disabled: bool = False,
) -> ft.OutlinedButton:
    return ft.OutlinedButton(
        content=text,
        icon=icon,
        on_click=on_click,
        disabled=disabled,
        style=ft.ButtonStyle(
            bgcolor={
                ft.ControlState.DEFAULT: BG_CARD,
                ft.ControlState.HOVERED: BG_SUBTLE,
            },
            color=TEXT_PRIMARY,
            side=ft.BorderSide(1, BORDER),
            shape=ft.RoundedRectangleBorder(radius=RADIUS_SM),
            padding=ft.Padding.symmetric(horizontal=14, vertical=10),
        ),
    )


def styled_textfield(
    label: str | None = None,
    value: str = "",
    hint_text: str = "",
    multiline: bool = False,
    min_lines: int = 1,
    max_lines: int = 1,
    on_change=None,
    on_submit=None,
    on_blur=None,
    shift_enter: bool = False,
    expand: bool = False,
    width: int | None = None,
    focused_border_color: str = ACCENT,
    border_color: str = BORDER,
    text_size: float = 13.5,
) -> ft.TextField:
    return ft.TextField(
        label=label,
        value=value,
        hint_text=hint_text,
        multiline=multiline,
        min_lines=min_lines,
        max_lines=max_lines,
        on_change=on_change,
        on_submit=on_submit,
        on_blur=on_blur,
        shift_enter=shift_enter,
        expand=expand,
        width=width,
        bgcolor=BG_CARD,
        color=TEXT_PRIMARY,
        hint_style=ft.TextStyle(color=TEXT_MUTED, size=12.5),
        text_style=ft.TextStyle(color=TEXT_PRIMARY, size=text_size),
        border_color=border_color,
        focused_border_color=focused_border_color,
        border_radius=RADIUS_SM,
        content_padding=ft.Padding.symmetric(horizontal=12, vertical=10),
    )


def pill_badge(
    text: str,
    bgcolor: str = BG_TINT,
    color: str = ACCENT_DARK,
    size: float = 11.5,
) -> ft.Container:
    return ft.Container(
        content=ft.Text(text, size=size, weight=ft.FontWeight.W_600, color=color),
        bgcolor=bgcolor,
        border_radius=RADIUS_PILL,
        padding=ft.Padding.symmetric(horizontal=10, vertical=3),
    )


def avatar_badge(text: str, size: int = 30) -> ft.Container:
    letter = (text.strip()[:1] or "?").upper()
    return ft.Container(
        width=size,
        height=size,
        border_radius=RADIUS_SM,
        bgcolor=ACCENT_SOFT,
        alignment=ft.Alignment(0, 0),
        content=ft.Text(letter, size=13, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
    )


def status_dot(active: bool) -> ft.Container:
    return ft.Container(
        width=8,
        height=8,
        border_radius=RADIUS_PILL,
        bgcolor=SUCCESS if active else "#B8ACA0",
    )
