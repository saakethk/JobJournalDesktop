"""Metadata-only drawer for logging a new experience."""

from __future__ import annotations

from datetime import datetime
import logging
import re
from typing import (
    Any,
    Optional,
)

import flet as ft

from ....backend import (
    CATEGORY_FOLDER_MAP,
    ExpDoc,
    get_exp_types,
)
from ...ui.components import (
    brand_button as _brand_button,
    drawer_input as _drawer_input,
)
from ...ui.md_blocks import (
    DocBlock,
    plain_text_to_md,
)
from ...ui.tokens import (
    BG_CARD,
    BORDER,
    OVERLAY_SCRIM,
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


class NewDrawerMixin:
    def _open_new_drawer(self, parent_id: Optional[str]) -> None:
        self.show_new_drawer = True
        self.new_parent_id = parent_id
        self.new_type = "project" if parent_id else "work"
        self.new_title = ""
        self.new_company = ""
        self.new_location = ""
        self.new_degree = ""
        self.new_link = ""
        self.new_start = datetime.today().strftime("%Y-%m-%d")
        self.new_end = "Present"
        self._notify_changed()

    def _wrap_new_drawer(self) -> ft.Control:
        type_picker = ft.PopupMenuButton(
            tooltip="Select experience type",
            padding=0,
            menu_position=ft.PopupMenuPosition.UNDER,
            bgcolor=BG_CARD,
            items=[
                ft.PopupMenuItem(
                    content=ft.Text(
                        t.capitalize(),
                        size=13.5,
                        weight=ft.FontWeight.W_600 if self.new_type == t else ft.FontWeight.NORMAL,
                        color=PEACH_FG if self.new_type == t else TEXT_PRIMARY,
                    ),
                    on_click=lambda _, val=t: self._set_new_type(val),
                )
                for t in get_exp_types()
            ],
            content=ft.Container(
                height=42,
                bgcolor=SURFACE_SOFT,
                border=ft.Border.all(1, BORDER),
                border_radius=RADIUS_SM,
                padding=ft.Padding.symmetric(horizontal=12),
                content=ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Text(
                            self.new_type.capitalize(),
                            size=13.5,
                            weight=ft.FontWeight.W_500,
                            color=TEXT_PRIMARY,
                        ),
                        ft.Icon(ft.Icons.KEYBOARD_ARROW_DOWN, size=18, color=TEXT_MUTED),
                    ],
                ),
            ),
        )

        extra_fields: list[ft.Control] = []
        if self.new_type in ("work", "extracurricular"):
            extra_fields.extend([
                ft.Column(
                    spacing=5,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[
                        ft.Text("Company / Organization", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                        _drawer_input(self.new_company, lambda e: setattr(self, "new_company", e.control.value or "")),
                    ],
                ),
                ft.Column(
                    spacing=5,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[
                        ft.Text("Location", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                        _drawer_input(self.new_location, lambda e: setattr(self, "new_location", e.control.value or "")),
                    ],
                ),
            ])
        elif self.new_type == "education":
            extra_fields.append(
                ft.Column(
                    spacing=5,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[
                        ft.Text("Degree", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                        _drawer_input(self.new_degree, lambda e: setattr(self, "new_degree", e.control.value or "")),
                    ],
                )
            )
        elif self.new_type == "project":
            extra_fields.append(
                ft.Column(
                    spacing=5,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[
                        ft.Text("Link (optional)", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                        _drawer_input(self.new_link, lambda e: setattr(self, "new_link", e.control.value or ""), hint_text="https://..."),
                    ],
                )
            )

        parent_doc = self.state.get_experience(self.new_parent_id) if self.new_parent_id else None
        parent_label = (
            f"Adding under: {_card_heading(parent_doc)[0]}"
            if parent_doc is not None
            else "Top-level experience"
        )

        header = ft.Container(
            padding=ft.Padding.only(left=28, right=24, top=24, bottom=18),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.START,
                controls=[
                    ft.Column(
                        spacing=4,
                        expand=True,
                        controls=[
                            ft.Text("Log an experience", size=26, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                            ft.Text(parent_label, size=13.5, color=TEXT_SECONDARY),
                        ],
                    ),
                    ft.Container(
                        width=32,
                        height=32,
                        border_radius=RADIUS_SM,
                        alignment=ft.Alignment(0, 0),
                        tooltip="Close",
                        on_click=lambda _: self._close_new_drawer(),
                        content=ft.Icon(ft.Icons.CLOSE, size=20, color=TEXT_SECONDARY),
                    ),
                ],
            ),
        )

        scroll_body = ft.Container(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=28, vertical=18),
            content=ft.Column(
                expand=True,
                scroll=ft.ScrollMode.AUTO,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                spacing=14,
                controls=[
                    ft.Column(
                        spacing=5,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=[
                            ft.Text("Type", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                            type_picker,
                        ],
                    ),
                    ft.Column(
                        spacing=5,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=[
                            ft.Text("Title / Role", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                            _drawer_input(self.new_title, lambda e: setattr(self, "new_title", e.control.value or "")),
                        ],
                    ),
                    *extra_fields,
                    ft.Row(
                        spacing=12,
                        controls=[
                            ft.Column(
                                expand=1,
                                spacing=5,
                                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                                controls=[
                                    ft.Text("Start date", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                                    self._build_drawer_date_field(
                                        self.new_start,
                                        "Select date",
                                        "Select start date",
                                        lambda v: self._set_new_date("new_start", v),
                                        clear_to="",
                                        clear_tooltip="Clear start date",
                                    ),
                                ],
                            ),
                            ft.Column(
                                expand=1,
                                spacing=5,
                                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                                controls=[
                                    ft.Text("End date", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                                    self._build_drawer_date_field(
                                        self.new_end,
                                        "Present",
                                        "Select end date",
                                        lambda v: self._set_new_date("new_end", v or "Present"),
                                        clear_to="Present",
                                        clear_tooltip="Set to Present",
                                    ),
                                ],
                            ),
                        ],
                    ),
                ],
            ),
        )

        footer = ft.Container(
            padding=ft.Padding.only(left=28, right=28, top=16, bottom=22),
            content=ft.Column(
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    _brand_button("Continue to editor", height=48, radius=RADIUS_MD, size=14.5, on_click=lambda _: self._save_new_exp()),
                    ft.Container(
                        alignment=ft.Alignment(0, 0),
                        padding=ft.Padding.symmetric(vertical=4),
                        on_click=lambda _: self._close_new_drawer(),
                        content=ft.Text("Close", size=13, weight=ft.FontWeight.W_500, color=TEXT_SECONDARY),
                    ),
                ],
            ),
        )

        panel = ft.Column(
            expand=True,
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                header,
                ft.Divider(height=1, color=BORDER),
                scroll_body,
                ft.Divider(height=1, color=BORDER),
                footer,
            ],
        )

        return ft.Row(
            expand=True,
            spacing=0,
            controls=[
                ft.Container(expand=True, bgcolor=OVERLAY_SCRIM, on_click=lambda _: self._close_new_drawer()),
                ft.Container(
                    width=480,
                    bgcolor=BG_CARD,
                    border=ft.Border.only(left=ft.BorderSide(1, BORDER)),
                    padding=0,
                    content=panel,
                ),
            ],
        )

    def _set_new_type(self, val: str) -> None:
        self.new_type = val
        self._notify_changed()

    def _close_new_drawer(self) -> None:
        self.show_new_drawer = False
        self._notify_changed()

    def _save_new_exp(self) -> None:
        title = self.new_title.strip()
        if not title:
            self.show_snack("Please enter a title or role.", True)
            return

        exp_id = self.state.create_experience_id(self.new_company.strip() or title)
        meta: dict[str, Any] = {
            "type": self.new_type,
            "title": title,
            "start_date": self.new_start.strip() or datetime.today().strftime("%Y-%m-%d"),
            "end_date": self.new_end.strip() or "Present",
        }
        if self.new_type in ("work", "extracurricular"):
            meta["company"] = self.new_company.strip() or title
            meta["location"] = self.new_location.strip() or "Remote"
        elif self.new_type == "education":
            meta["degree"] = self.new_degree.strip() or "B.S."
        elif self.new_type == "project" and self.new_link.strip():
            meta["link"] = self.new_link.strip()

        try:
            content_md = plain_text_to_md(title, "")
            self.state.save_experience(
                exp_id=exp_id,
                metadata=meta,
                content=content_md,
                category_path=None if self.new_parent_id else CATEGORY_FOLDER_MAP.get(self.new_type, self.new_type),
                parent_id=self.new_parent_id,
            )
            self.show_new_drawer = False
            if self.new_parent_id:
                self.collapsed_ids.discard(self.new_parent_id)
            self._load_editor_state(exp_id)
            self.ed_blocks = [DocBlock(kind="paragraph", text="", dirty=True)]
            self.editing_block_idx = 0
            self.fullscreen = True
            self.refresh()
            self._safe_update()
            self._notify_changed()
        except Exception as exc:
            self.show_snack(f"Could not save experience: {exc}", True)
