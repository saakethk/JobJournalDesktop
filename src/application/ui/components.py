"""Reusable Flet UI primitives, inputs, search bar, and date picker helper."""

from __future__ import annotations

from datetime import date, datetime
from typing import Callable, Optional

import flet as ft

from .tokens import (
    ACCENT,
    ACCENT_DARK,
    BG_CARD,
    BG_SUBTLE,
    BG_TINT,
    BG_TINT_HOVER,
    BORDER,
    BORDER_STRONG,
    BORDER_SUBTLE,
    BRAND,
    BRAND_HOVER,
    DISABLED_BG,
    PEACH_BG,
    PEACH_FG,
    PEACH_HOVER,
    RADIUS_PILL,
    RADIUS_SM,
    SURFACE_SOFT,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)

def micro_label(text: str) -> ft.Text:
    """Uppercase section micro-label used in headers, drawers, and sidebars."""
    return ft.Text(
        text.upper(),
        size=10.5,
        weight=ft.FontWeight.BOLD,
        style=ft.TextStyle(color=TEXT_MUTED, letter_spacing=0.6),
    )


def field_label(text: str) -> ft.Text:
    """Standard form field label positioned above drawer/input controls."""
    return ft.Text(text, size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY)


def format_picker_date(raw: str) -> str:
    """Formats YYYY-MM-DD for display, preserving 'Present' or non-ISO values."""
    text = (raw or "").strip()
    if not text:
        return ""
    if text.lower() == "present":
        return "Present"
    try:
        return datetime.strptime(text[:10], "%Y-%m-%d").strftime("%b %d, %Y")
    except ValueError:
        return text


def brand_button(
    text: str,
    on_click: Optional[Callable] = None,
    *,
    height: int = 40,
    radius: int = RADIUS_SM,
    size: float = 13.5,
    disabled: bool = False,
) -> ft.Button:
    """Primary burnt-orange action button matching Applications & Experiences."""
    return ft.Button(
        content=text,
        height=height,
        disabled=disabled,
        on_click=on_click,
        style=ft.ButtonStyle(
            bgcolor={
                ft.ControlState.DEFAULT: BRAND,
                ft.ControlState.HOVERED: BRAND_HOVER,
                ft.ControlState.DISABLED: DISABLED_BG,
            },
            color={
                ft.ControlState.DEFAULT: "#FFFFFF",
                ft.ControlState.DISABLED: TEXT_MUTED,
            },
            text_style=ft.TextStyle(size=size, weight=ft.FontWeight.W_600),
            shape=ft.RoundedRectangleBorder(radius=radius),
            padding=ft.Padding.symmetric(horizontal=16),
            elevation=0,
        ),
    )


def soft_action_button(
    text: str,
    *,
    icon=None,
    disabled: bool = False,
    height: int = 34,
    on_click: Optional[Callable] = None,
) -> ft.Button:
    """Soft peach secondary button used for Add, Change, Connect, Push, Pull."""
    content: ft.Control | str
    if icon is not None:
        content = ft.Row(
            tight=True,
            spacing=5,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Icon(icon, size=14, color=TEXT_MUTED if disabled else PEACH_FG),
                ft.Text(
                    text,
                    size=12,
                    weight=ft.FontWeight.W_600,
                    color=TEXT_MUTED if disabled else PEACH_FG,
                ),
            ],
        )
    else:
        content = text
    return ft.Button(
        content=content,
        height=height,
        disabled=disabled,
        on_click=on_click,
        style=ft.ButtonStyle(
            bgcolor={
                ft.ControlState.DEFAULT: PEACH_BG,
                ft.ControlState.HOVERED: PEACH_HOVER,
                ft.ControlState.DISABLED: SURFACE_SOFT,
            },
            color={
                ft.ControlState.DEFAULT: PEACH_FG,
                ft.ControlState.DISABLED: TEXT_MUTED,
            },
            text_style=ft.TextStyle(size=12, weight=ft.FontWeight.W_600),
            shape=ft.RoundedRectangleBorder(radius=RADIUS_SM),
            padding=ft.Padding.symmetric(horizontal=12),
            elevation=0,
        ),
    )


def primary_button(
    text: str,
    on_click: Optional[Callable] = None,
    icon: str | None = None,
    disabled: bool = False,
    expand: bool = False,
) -> ft.Button:
    """Accent button used in Document Builder and legacy surfaces."""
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
    on_click: Optional[Callable] = None,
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
    on_click: Optional[Callable] = None,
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


def icon_action(
    icon,
    tooltip: str,
    on_click: Optional[Callable] = None,
    *,
    size: int = 18,
    box_width: int = 34,
    box_height: int = 34,
    color: str = TEXT_MUTED,
    radius: int = RADIUS_SM,
) -> ft.Container:
    """Compact icon-only clickable container without Material IconButton min-size bloat."""
    return ft.Container(
        width=box_width,
        height=box_height,
        border_radius=radius,
        alignment=ft.Alignment(0, 0),
        tooltip=tooltip,
        on_click=on_click,
        content=ft.Icon(icon, size=size, color=color),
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


def bare_input(
    value: str = "",
    *,
    hint_text: str = "",
    on_change=None,
    on_blur=None,
    on_submit=None,
    multiline: bool = False,
    min_lines: int = 1,
    max_lines: int = 1,
    password: bool = False,
    can_reveal_password: bool = False,
    text_size: float = 13.5,
    expand: Optional[int | bool] = True,
) -> ft.TextField:
    """Borderless, inset-free TextField used inside inline key-value rows and soft containers."""
    return ft.TextField(
        value=value,
        hint_text=hint_text,
        expand=expand,
        dense=True,
        password=password,
        can_reveal_password=can_reveal_password,
        multiline=multiline,
        min_lines=min_lines,
        max_lines=max_lines,
        shift_enter=multiline,
        border=ft.InputBorder.NONE,
        filled=False,
        content_padding=0,
        color=TEXT_PRIMARY,
        text_size=text_size,
        text_vertical_align=ft.VerticalAlignment.CENTER if password else None,
        text_style=ft.TextStyle(color=TEXT_PRIMARY, size=text_size, height=1.42 if multiline else None),
        hint_style=ft.TextStyle(color=TEXT_MUTED, size=text_size - 0.5),
        on_change=on_change,
        on_blur=on_blur,
        on_submit=on_submit,
    )


def compact_box(
    value: str = "",
    *,
    hint_text: str = "",
    on_change=None,
    on_blur=None,
    on_submit=None,
    height: int = 38,
    expand: Optional[int | bool] = None,
    width: Optional[int] = None,
) -> ft.Container:
    """Soft cream single-line input box with hairline border."""
    return ft.Container(
        width=width,
        height=height,
        expand=expand,
        bgcolor=SURFACE_SOFT,
        border=ft.Border.all(1, BORDER),
        border_radius=RADIUS_SM,
        padding=ft.Padding.symmetric(horizontal=11),
        alignment=ft.Alignment(-1, 0),
        content=bare_input(
            value=value,
            hint_text=hint_text,
            on_change=on_change,
            on_blur=on_blur,
            on_submit=on_submit,
        ),
    )


def drawer_input(
    value: str,
    on_change,
    *,
    hint_text: str = "",
    multiline: bool = False,
    min_lines: int = 1,
    max_lines: int = 1,
    height: Optional[int] = 42,
) -> ft.Container:
    """Standard soft-surface input container used inside slide-over drawers."""
    return ft.Container(
        height=None if multiline else height,
        bgcolor=SURFACE_SOFT,
        border=ft.Border.all(1, BORDER),
        border_radius=RADIUS_SM,
        padding=ft.Padding.symmetric(horizontal=12, vertical=10 if multiline else 0),
        alignment=None if multiline else ft.Alignment(-1, 0),
        content=bare_input(
            value=value,
            hint_text=hint_text,
            multiline=multiline,
            min_lines=min_lines,
            max_lines=max_lines,
            on_change=on_change,
        ),
    )


def kv_row(
    label: str,
    value_ctrl: ft.Control,
    *,
    trailing: Optional[ft.Control] = None,
    label_width: int = 140,
    align_top: bool = False,
    height: Optional[int] = None,
    show_border: bool = True,
) -> ft.Container:
    """Horizontal key-value settings row with optional bottom hairline."""
    controls: list[ft.Control] = [
        ft.Container(
            width=label_width,
            padding=ft.Padding.only(top=2 if align_top else 0),
            content=ft.Text(
                label,
                size=13,
                weight=ft.FontWeight.W_500,
                color=TEXT_SECONDARY,
                max_lines=1,
                overflow=ft.TextOverflow.ELLIPSIS,
            ),
        ),
        value_ctrl,
    ]
    if trailing is not None:
        controls.append(trailing)
    return ft.Container(
        height=height,
        padding=ft.Padding.symmetric(vertical=0 if height is not None else 9),
        alignment=ft.Alignment(-1, 0) if height is not None else None,
        border=ft.Border.only(bottom=ft.BorderSide(1, BORDER_SUBTLE)) if show_border else None,
        content=ft.Row(
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.START if align_top else ft.CrossAxisAlignment.CENTER,
            controls=controls,
        ),
    )


class SearchBar:
    """Persistent search bar keeping TextField identity intact across keystrokes."""

    def __init__(
        self,
        hint_text: str,
        on_change: Callable[[str], None],
        *,
        width: int = 260,
        height: int = 40,
    ):
        self._on_change_cb = on_change
        self.field = ft.TextField(
            value="",
            hint_text=hint_text,
            expand=True,
            dense=True,
            border=ft.InputBorder.NONE,
            filled=False,
            content_padding=0,
            color=TEXT_PRIMARY,
            text_size=13.5,
            hint_style=ft.TextStyle(color=TEXT_MUTED, size=13),
            on_change=self._handle_change,
        )
        self.clear_btn = ft.Container(
            width=24,
            height=24,
            border_radius=RADIUS_SM,
            alignment=ft.Alignment(0, 0),
            visible=False,
            on_click=lambda _: self.clear(),
            content=ft.Icon(ft.Icons.CLOSE, size=15, color=TEXT_MUTED),
        )
        self.control = ft.Container(
            width=width,
            height=height,
            bgcolor=SURFACE_SOFT,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_SM,
            padding=ft.Padding.only(left=12, right=6),
            content=ft.Row(
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(ft.Icons.SEARCH, size=17, color=TEXT_MUTED),
                    self.field,
                    self.clear_btn,
                ],
            ),
        )

    def _handle_change(self, e: ft.ControlEvent) -> None:
        val = e.control.value or ""
        self.clear_btn.visible = bool(val)
        self._on_change_cb(val)

    def sync(self, value: str) -> None:
        self.field.value = value
        self.clear_btn.visible = bool(value)

    def clear(self) -> None:
        self.field.value = ""
        self.clear_btn.visible = False
        self._on_change_cb("")


def open_date_picker(
    page: ft.Page,
    current_value: str,
    help_text: str,
    on_pick: Callable[[str], None],
    *,
    first_date: date = date(2005, 1, 1),
    last_date: date = date(2035, 12, 31),
) -> None:
    """Opens Flet's native DatePicker dialog and calls on_pick with ISO YYYY-MM-DD."""
    initial: date = date.today()
    text = (current_value or "").strip()
    if text and text.lower() != "present":
        try:
            initial = datetime.strptime(text[:10], "%Y-%m-%d").date()
        except ValueError:
            pass

    def _handle_change(e: ft.ControlEvent) -> None:
        picked = e.control.value
        if picked is None:
            return
        iso = picked.strftime("%Y-%m-%d") if hasattr(picked, "strftime") else str(picked)[:10]
        on_pick(iso)

    picker = ft.DatePicker(
        value=initial,
        first_date=first_date,
        last_date=last_date,
        help_text=help_text,
        on_change=_handle_change,
    )
    page.show_dialog(picker)


def show_ai_required_dialog(page: ft.Page, on_open_settings: Callable[[], None]) -> None:
    """Opens a modal dialog prompting the user to configure an AI endpoint in Settings."""

    def _close(_=None) -> None:
        page.pop_dialog()

    def _go_settings(_=None) -> None:
        page.pop_dialog()
        on_open_settings()

    dlg = ft.AlertDialog(
        modal=True,
        bgcolor=BG_CARD,
        shape=ft.RoundedRectangleBorder(radius=RADIUS_SM),
        title=ft.Text("AI model required", size=17, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
        content=ft.Container(
            width=360,
            content=ft.Text(
                "Connect an OpenAI-compatible AI endpoint in Settings to parse job postings, "
                "generate tailored resumes and cover letters, and use the editing agent.",
                size=13,
                color=TEXT_SECONDARY,
            ),
        ),
        actions=[
            outline_button("Cancel", on_click=_close),
            brand_button("Open Settings", on_click=_go_settings),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )
    page.show_dialog(dlg)


def show_error_dialog(page: ft.Page, title: str, message: str) -> None:
    """Opens a modal error dialog that stays visible until dismissed."""

    def _close(_=None) -> None:
        page.pop_dialog()

    dlg = ft.AlertDialog(
        modal=True,
        bgcolor=BG_CARD,
        shape=ft.RoundedRectangleBorder(radius=RADIUS_SM),
        title=ft.Text(title, size=17, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
        content=ft.Container(
            width=380,
            content=ft.Text(message, size=13, color=TEXT_SECONDARY, selectable=True),
        ),
        actions=[brand_button("OK", on_click=_close)],
        actions_alignment=ft.MainAxisAlignment.END,
    )
    page.show_dialog(dlg)
