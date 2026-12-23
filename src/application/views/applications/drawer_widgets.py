"""Reusable widget helpers for the Applications detail and wizard drawers."""

from __future__ import annotations

from datetime import date, datetime
from typing import Callable, Optional

import flet as ft

from ....backend import STAGES, ApplicationRecord, StageType
from ...ui.components import format_picker_date
from ...ui.tokens import (
    BG_CARD,
    BORDER,
    BRAND,
    RADIUS_PILL,
    RADIUS_SM,
    TEXT_MUTED,
    TEXT_PRIMARY,
)


def wrap_drawer(
    panel: ft.Control,
    on_dismiss: Callable[[], None],
    *,
    dismiss_enabled: bool = True,
    bgcolor: str = BG_CARD,
    padding: int = 26,
) -> ft.Control:
    return ft.Row(
        expand=True,
        spacing=0,
        controls=[
            ft.Container(
                expand=True,
                bgcolor="#55211A14",
                on_click=(lambda _: on_dismiss()) if dismiss_enabled else None,
            ),
            ft.Container(
                width=480,
                bgcolor=bgcolor,
                border=ft.Border.only(left=ft.BorderSide(1, BORDER)),
                padding=padding,
                content=panel,
            ),
        ],
    )


def deadline_countdown_text(deadline_str: str) -> Optional[str]:
    text = (deadline_str or "").strip()
    if not text:
        return None
    try:
        due = datetime.strptime(text[:10], "%Y-%m-%d").date()
    except ValueError:
        return f"Deadline: {text}"
    delta = (due - date.today()).days
    if delta > 1:
        return f"{delta} days until the deadline"
    if delta == 1:
        return "1 day until the deadline"
    if delta == 0:
        return "Deadline is today"
    days_past = abs(delta)
    return f"Deadline passed {days_past} day{'s' if days_past != 1 else ''} ago"


def build_stage_stepper(
    app: ApplicationRecord,
    on_move_stage: Callable[[str, StageType], None],
) -> ft.Control:
    step_accent = BRAND
    line_inactive = "#DDD3C8"
    circle_border = "#D5C9BC"
    active_idx = STAGES.index(app.stage) if app.stage in STAGES else -1

    circle_row_controls: list[ft.Control] = []
    label_row_controls: list[ft.Control] = []

    for i, stage in enumerate(STAGES):
        done_or_active = i <= active_idx
        is_current = i == active_idx

        if i > 0:
            seg_done = i <= active_idx
            circle_row_controls.append(
                ft.Container(
                    expand=1,
                    height=1.5,
                    bgcolor=step_accent if seg_done else line_inactive,
                    margin=ft.Margin.symmetric(horizontal=6),
                )
            )
            label_row_controls.append(ft.Container(expand=1))

        circle_row_controls.append(
            ft.Container(
                width=28,
                height=28,
                border_radius=RADIUS_PILL,
                bgcolor=step_accent if done_or_active else BG_CARD,
                border=None if done_or_active else ft.Border.all(1.5, circle_border),
                alignment=ft.Alignment(0, 0),
                tooltip=f"Move to {stage}",
                on_click=lambda _, st=stage: on_move_stage(app.id, st),
                content=ft.Icon(ft.Icons.CHECK, size=15, color="#FFFFFF") if done_or_active else None,
            )
        )

        lbl_align = (
            ft.Alignment(-1, 0)
            if i == 0
            else (ft.Alignment(1, 0) if i == len(STAGES) - 1 else ft.Alignment(0, 0))
        )
        lbl_w = 56 if i in (0, len(STAGES) - 1) else 84
        label_row_controls.append(
            ft.Container(
                width=lbl_w,
                alignment=lbl_align,
                on_click=lambda _, st=stage: on_move_stage(app.id, st),
                content=ft.Text(
                    stage,
                    size=12,
                    weight=ft.FontWeight.BOLD if is_current else ft.FontWeight.W_500,
                    color=TEXT_PRIMARY if is_current else TEXT_MUTED,
                    max_lines=1,
                ),
            )
        )

    return ft.Column(
        spacing=6,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        controls=[
            ft.Row(spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER, controls=circle_row_controls),
            ft.Row(spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER, controls=label_row_controls),
        ],
    )


def build_date_field(
    value: str,
    placeholder: str,
    on_open_picker: Callable[[], None],
    on_clear: Callable[[], None],
    *,
    bgcolor: str = BG_CARD,
    height: int = 44,
) -> ft.Container:
    formatted = format_picker_date(value)
    has_val = bool(formatted)
    return ft.Container(
        height=height,
        bgcolor=bgcolor,
        border=ft.Border.all(1, BORDER),
        border_radius=RADIUS_SM,
        padding=ft.Padding.symmetric(horizontal=12),
        on_click=lambda _: on_open_picker(),
        content=ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Text(
                    formatted if has_val else placeholder,
                    size=13.5,
                    color=TEXT_PRIMARY if has_val else TEXT_MUTED,
                    max_lines=1,
                    overflow=ft.TextOverflow.ELLIPSIS,
                    expand=True,
                ),
                ft.IconButton(
                    icon=ft.Icons.CLOSE,
                    icon_size=14,
                    icon_color=TEXT_MUTED,
                    tooltip="Clear date",
                    padding=0,
                    width=20,
                    height=20,
                    on_click=lambda _: on_clear(),
                )
                if has_val
                else ft.Icon(ft.Icons.CALENDAR_TODAY_OUTLINED, size=15, color=TEXT_MUTED),
            ],
        ),
    )
