"""Fullscreen Notion-style block editor rendering and input handlers."""

from __future__ import annotations

import logging
from pathlib import Path
import re
import threading
from typing import Optional

import flet as ft

from ....backend import (
    ExpDoc,
    get_exp_types,
)
from ...ui.components import (
    brand_button as _brand_button,
    format_picker_date as _format_picker_date,
    micro_label as _micro_label,
    pill_badge,
)
from ...ui.md_blocks import (
    BlockKind,
    DocBlock,
    commit_block_text,
    detect_block_shortcut,
    render_block_spans,
)
from ...ui.tokens import (
    BG_CARD,
    BORDER,
    BRAND,
    PEACH_BG,
    PEACH_FG,
    RADIUS_MD,
    RADIUS_SM,
    SURFACE_SOFT,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)

logger = logging.getLogger(__name__)

_PREFERRED_TYPE_ORDER = [
    "work",
    "extracurricular",
    "education",
    "personal education",
    "project",
    "team",
    "course",
]


def _ordered_section_types() -> list[str]:
    """Derives section order directly from ExpTypes via get_exp_types()."""
    defined = list(get_exp_types())
    ordered = [t for t in _PREFERRED_TYPE_ORDER if t in defined]
    ordered.extend(t for t in defined if t not in ordered)
    return ordered


def _card_heading(doc: ExpDoc) -> tuple[str, str]:
    meta = doc.metadata
    company = getattr(meta, "company", None)
    if company:
        return company, meta.title
    degree = getattr(meta, "degree", None)
    if degree:
        return meta.title, degree
    return meta.title, ""


_LINK_TRIGGER_BRACKET_RE = re.compile(r"\[\[([^\[\]\n]*)$")
_LINK_TRIGGER_MD_RE = re.compile(r"\[([^\[\]\n]+)\]\(([^)\n]*)$")


def _detect_link_trigger(text: str) -> Optional[tuple[int, str, str]]:
    md_m = _LINK_TRIGGER_MD_RE.search(text)
    if md_m:
        return md_m.start(), md_m.group(1), md_m.group(2)
    br_m = _LINK_TRIGGER_BRACKET_RE.search(text)
    if br_m:
        return br_m.start(), "", br_m.group(1)
    return None


from .editor_blocks import EditorBlocksMixin


class EditorMixin(EditorBlocksMixin):
    def _build_editor_pane(self, doc: ExpDoc) -> ft.Control:
        is_editing = self.fullscreen

        self.ed_status_text = ft.Text(
            "Unsaved changes" if self.ed_dirty else "Saved",
            size=12,
            color=PEACH_FG if self.ed_dirty else TEXT_MUTED,
            weight=ft.FontWeight.W_600 if self.ed_dirty else ft.FontWeight.NORMAL,
        )

        left_header_controls: list[ft.Control] = []
        if is_editing:
            left_header_controls.append(
                ft.Container(
                    border_radius=RADIUS_SM,
                    padding=ft.Padding.only(left=4, right=10, top=5, bottom=5),
                    on_click=lambda _: self._toggle_fullscreen(False),
                    content=ft.Row(
                        tight=True,
                        spacing=4,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Icon(ft.Icons.ARROW_BACK, size=16, color=TEXT_SECONDARY),
                            ft.Text("Back", size=13, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                        ],
                    ),
                )
            )
            left_header_controls.append(ft.Container(width=1, height=18, bgcolor=BORDER))
        left_header_controls.append(
            pill_badge(self.ed_type.capitalize(), bgcolor=PEACH_BG, color=PEACH_FG, size=11)
        )
        if is_editing:
            left_header_controls.extend([
                ft.Text("·", size=12, color=BORDER),
                self.ed_status_text,
            ])

        right_header_controls: list[ft.Control] = []
        if is_editing and self.on_pick_image:
            right_header_controls.append(
                ft.Container(
                    height=34,
                    bgcolor=SURFACE_SOFT,
                    border=ft.Border.all(1, BORDER),
                    border_radius=RADIUS_SM,
                    padding=ft.Padding.symmetric(horizontal=11),
                    tooltip="Add image to this experience",
                    on_click=lambda _: self.on_pick_image(),
                    content=ft.Row(
                        tight=True,
                        spacing=6,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Icon(ft.Icons.ADD_PHOTO_ALTERNATE_OUTLINED, size=16, color=TEXT_SECONDARY),
                            ft.Text("Add image", size=12.5, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                        ],
                    ),
                )
            )
        right_header_controls.append(
            ft.Container(
                width=34,
                height=34,
                border_radius=RADIUS_SM,
                alignment=ft.Alignment(0, 0),
                tooltip="Delete experience",
                on_click=lambda _: self._delete_current_exp(doc.id),
                content=ft.Icon(ft.Icons.DELETE_OUTLINE, size=18, color=TEXT_MUTED),
            )
        )
        if not is_editing:
            right_header_controls.append(
                _brand_button("Edit", height=36, on_click=lambda _: self._toggle_fullscreen(True))
            )

        editor_top = ft.Container(
            padding=ft.Padding.symmetric(horizontal=36, vertical=12),
            border=ft.Border.only(bottom=ft.BorderSide(1, BORDER)),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=left_header_controls,
                    ),
                    ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=right_header_controls,
                    ),
                ],
            ),
        )

        primary_title_val = self.ed_company if self.ed_type in ("work", "extracurricular") else self.ed_title
        title_ctrl: ft.Control = (
            ft.TextField(
                value=primary_title_val,
                border=ft.InputBorder.NONE,
                filled=False,
                dense=True,
                text_style=ft.TextStyle(size=26, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY, height=1.18),
                content_padding=0,
                on_change=lambda e: self._on_ed_primary_title_change(e.control.value or ""),
            )
            if is_editing
            else ft.Text(
                primary_title_val,
                size=26,
                weight=ft.FontWeight.BOLD,
                color=TEXT_PRIMARY,
                style=ft.TextStyle(height=1.18),
            )
        )
        sub_ctrl: Optional[ft.Control] = None
        if self.ed_type in ("work", "extracurricular", "education"):
            sub_val = self.ed_title if self.ed_type in ("work", "extracurricular") else self.ed_degree
            if is_editing:
                sub_ctrl = ft.TextField(
                    value=sub_val,
                    hint_text="Role" if self.ed_type in ("work", "extracurricular") else "Degree",
                    border=ft.InputBorder.NONE,
                    filled=False,
                    dense=True,
                    text_style=ft.TextStyle(size=14.5, color=TEXT_SECONDARY),
                    hint_style=ft.TextStyle(size=14.5, color=TEXT_MUTED),
                    content_padding=0,
                    on_change=lambda e: self._on_ed_subtitle_change(e.control.value or ""),
                )
            elif sub_val:
                sub_ctrl = ft.Text(sub_val, size=14.5, color=TEXT_SECONDARY)

        def _meta_col(label: str, field_ctrl: ft.Control, *, expand: Optional[int] = None) -> ft.Column:
            return ft.Column(
                expand=expand,
                spacing=3,
                horizontal_alignment=ft.CrossAxisAlignment.START,
                controls=[
                    _micro_label(label),
                    ft.Container(height=26, alignment=ft.Alignment(-1, 0), content=field_ctrl),
                ],
            )

        if is_editing:
            meta_controls: list[ft.Control] = [
                _meta_col(
                    "Start",
                    self._build_inline_date_field(
                        self.ed_start,
                        "Add date",
                        "Select start date",
                        lambda v: self._set_editor_date("ed_start", v),
                    ),
                ),
                _meta_col(
                    "End",
                    self._build_inline_date_field(
                        self.ed_end,
                        "Present",
                        "Select end date",
                        lambda v: self._set_editor_date("ed_end", v or "Present"),
                        clear_to="Present",
                        clear_tooltip="Set to Present",
                    ),
                ),
                _meta_col("Belongs to", self._build_parent_picker(doc)),
            ]
            if self.ed_type in ("work", "extracurricular"):
                meta_controls.append(
                    _meta_col(
                        "Location",
                        ft.TextField(
                            value=self.ed_location,
                            hint_text="Add location",
                            border=ft.InputBorder.NONE,
                            filled=False,
                            dense=True,
                            text_style=ft.TextStyle(size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                            hint_style=ft.TextStyle(size=13, color=TEXT_MUTED),
                            content_padding=0,
                            on_change=lambda e: self._mark_dirty("ed_location", e.control.value or ""),
                        ),
                        expand=1,
                    )
                )
            elif self.ed_type == "project":
                meta_controls.append(
                    _meta_col(
                        "Link",
                        ft.TextField(
                            value=self.ed_link,
                            hint_text="Add link",
                            border=ft.InputBorder.NONE,
                            filled=False,
                            dense=True,
                            text_style=ft.TextStyle(size=13, color=TEXT_PRIMARY),
                            hint_style=ft.TextStyle(size=13, color=TEXT_MUTED),
                            content_padding=0,
                            on_change=lambda e: self._mark_dirty("ed_link", e.control.value or ""),
                        ),
                        expand=1,
                    )
                )
        else:
            parent_doc = self.state.get_experience_parent(doc.id)
            parent_name = _card_heading(parent_doc)[0] if parent_doc else "Top level"
            meta_controls = [
                _meta_col("Start", ft.Text(_format_picker_date(self.ed_start) or "—", size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY)),
                _meta_col("End", ft.Text(_format_picker_date(self.ed_end) or "Present", size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY)),
                _meta_col("Belongs to", ft.Text(parent_name, size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY)),
            ]
            if self.ed_type in ("work", "extracurricular") and self.ed_location:
                meta_controls.append(
                    _meta_col("Location", ft.Text(self.ed_location, size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY), expand=1)
                )
            elif self.ed_type == "project" and self.ed_link:
                meta_controls.append(
                    _meta_col("Link", ft.Text(self.ed_link, size=13, color=BRAND, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), expand=1)
                )

        meta_toggle = ft.Container(
            padding=ft.Padding.only(top=2, bottom=2),
            on_click=lambda _: self._toggle_metadata(),
            content=ft.Row(
                tight=True,
                spacing=4,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(
                        ft.Icons.KEYBOARD_ARROW_DOWN if self.show_metadata else ft.Icons.KEYBOARD_ARROW_RIGHT,
                        size=15,
                        color=TEXT_MUTED,
                    ),
                    ft.Text(
                        "Hide details" if self.show_metadata else "Show details",
                        size=12,
                        weight=ft.FontWeight.W_500,
                        color=TEXT_MUTED,
                    ),
                ],
            ),
        )

        meta_bar: Optional[ft.Control] = None
        if self.show_metadata:
            meta_bar = ft.Container(
                border=ft.Border.only(top=ft.BorderSide(1, BORDER), bottom=ft.BorderSide(1, BORDER)),
                padding=ft.Padding.symmetric(vertical=12),
                content=ft.Row(
                    spacing=26,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                    controls=meta_controls,
                ),
            )

        block_controls = self._build_blocks_list(doc, editable=is_editing)
        if is_editing and self.editing_block_idx is None:
            block_controls.append(self._build_quick_compose_line())
            block_controls.append(self._link_suggest_container)

        body_controls: list[ft.Control] = [title_ctrl]
        if sub_ctrl is not None:
            body_controls.append(sub_ctrl)
        body_controls.append(meta_toggle)
        if meta_bar is not None:
            body_controls.append(meta_bar)
        else:
            body_controls.append(ft.Divider(height=1, color=BORDER))
        body_controls.append(ft.Container(height=4))
        body_controls.append(
            ft.Column(
                spacing=0,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=block_controls,
            )
        )
        body_controls.append(ft.Container(height=28))

        editor_body = ft.Column(
            expand=True,
            spacing=10,
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=body_controls,
        )
        inner_pad: ft.Control = (
            ft.Container(
                expand=True,
                alignment=ft.Alignment(0, -1),
                padding=ft.Padding.symmetric(horizontal=36, vertical=28),
                content=ft.Container(width=760, expand=True, content=editor_body),
            )
            if self.fullscreen
            else ft.Container(
                expand=True,
                padding=ft.Padding.symmetric(horizontal=36, vertical=24),
                content=editor_body,
            )
        )

        return ft.Container(
            expand=True,
            bgcolor=BG_CARD,
            content=ft.Column(
                expand=True,
                spacing=0,
                controls=[editor_top, inner_pad],
            ),
        )

