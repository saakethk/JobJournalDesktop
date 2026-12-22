"""Read-only experience preview helpers, metadata controls, and empty state."""

from __future__ import annotations

import logging
import re
from typing import (
    Callable,
    Optional,
)
import webbrowser

import flet as ft

from ....backend import (
    ExpDoc,
    get_exp_types,
)
from ...ui.components import (
    brand_button as _brand_button,
    format_picker_date as _format_picker_date,
    open_date_picker,
    outline_button,
)
from ...ui.tokens import (
    BG_CARD,
    BORDER,
    PEACH_FG,
    RADIUS_SM,
    SURFACE_SOFT,
    TEXT_MUTED,
    TEXT_PRIMARY,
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


class PreviewMixin:
    def _build_empty_editor(self) -> ft.Control:
        if not self.state.list_experiences():
            _, display_path = self.state.get_experiences_dir_display()
            actions: list[ft.Control] = [
                _brand_button("+ Log an experience", on_click=lambda _: self._open_new_drawer(None)),
            ]
            if self.on_choose_dir:
                actions.append(
                    outline_button("Choose folder...", icon=ft.Icons.FOLDER_OPEN_OUTLINED, on_click=lambda _: self.on_choose_dir())
                )
            return ft.Container(
                expand=True,
                bgcolor=BG_CARD,
                alignment=ft.Alignment(0, 0),
                padding=32,
                content=ft.Column(
                    tight=True,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=12,
                    controls=[
                        ft.Icon(ft.Icons.FOLDER_OPEN_OUTLINED, size=36, color=TEXT_MUTED),
                        ft.Text("No experiences found in this folder", size=16, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                        ft.Text(display_path, size=12.5, color=TEXT_MUTED, text_align=ft.TextAlign.CENTER),
                        ft.Container(height=4),
                        ft.Row(tight=True, spacing=10, controls=actions),
                    ],
                ),
            )
        return ft.Container(
            expand=True,
            bgcolor=BG_CARD,
            alignment=ft.Alignment(0, 0),
            content=ft.Text(
                "Select an experience on the left to read or edit it.",
                size=14,
                color=TEXT_MUTED,
            ),
        )

    def _resolve_and_open_link(self, doc: ExpDoc, url: str) -> None:
        clean = (url or "").strip()
        if not clean:
            return
        if clean.startswith(("http://", "https://", "mailto:")):
            webbrowser.open(clean)
            return
        # Resolve relative .md links inside the experiences directory
        doc_path = self.state.get_experience_path(doc.id)
        if doc_path is not None:
            target = (doc_path.parent / clean).resolve()
            for candidate_id, candidate_path in self.state.get_all_experience_paths().items():
                if candidate_path.resolve() == target:
                    self._select_doc(candidate_id)
                    return
        self.show_snack(f"Could not open link: {clean}", True)

    def _build_parent_picker(self, doc: ExpDoc) -> ft.Control:
        """Custom crisp parent selector replacing the washed-out Material Dropdown."""
        descendants: set[str] = {doc.id}
        stack = [doc.id]
        while stack:
            cur = stack.pop()
            for ch in self.state.get_experience_children(cur):
                if ch.id not in descendants:
                    descendants.add(ch.id)
                    stack.append(ch.id)

        label_map: dict[str, str] = {"__top__": "Top level"}
        menu_items: list[ft.PopupMenuItem] = [
            ft.PopupMenuItem(
                content=ft.Text(
                    "Top level",
                    size=13,
                    weight=ft.FontWeight.W_600 if self.ed_parent_id == "__top__" else ft.FontWeight.NORMAL,
                    color=PEACH_FG if self.ed_parent_id == "__top__" else TEXT_PRIMARY,
                ),
                on_click=lambda _: self._select_parent("__top__"),
            )
        ]
        for d in sorted(self.state.list_experiences().values(), key=lambda x: _card_heading(x)[0].lower()):
            if d.id not in descendants:
                name = _card_heading(d)[0]
                label_map[d.id] = name
                is_cur = self.ed_parent_id == d.id
                menu_items.append(
                    ft.PopupMenuItem(
                        content=ft.Text(
                            name,
                            size=13,
                            weight=ft.FontWeight.W_600 if is_cur else ft.FontWeight.NORMAL,
                            color=PEACH_FG if is_cur else TEXT_PRIMARY,
                        ),
                        on_click=lambda _, pid=d.id: self._select_parent(pid),
                    )
                )

        current_label = label_map.get(self.ed_parent_id, "Top level")
        return ft.PopupMenuButton(
            tooltip="Change parent experience",
            padding=0,
            menu_position=ft.PopupMenuPosition.UNDER,
            bgcolor=BG_CARD,
            items=menu_items,
            content=ft.Container(
                height=26,
                padding=ft.Padding.only(right=4),
                alignment=ft.Alignment(-1, 0),
                content=ft.Row(
                    tight=True,
                    spacing=4,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Text(
                            current_label,
                            size=13,
                            weight=ft.FontWeight.W_600,
                            color=TEXT_PRIMARY,
                            max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        ),
                        ft.Icon(ft.Icons.KEYBOARD_ARROW_DOWN, size=16, color=TEXT_MUTED),
                    ],
                ),
            ),
        )

    def _open_date_picker(
        self,
        current_value: str,
        help_text: str,
        on_pick: Callable[[str], None],
    ) -> None:
        open_date_picker(self.page, current_value, help_text, on_pick)

    def _build_drawer_date_field(
        self,
        value: str,
        placeholder: str,
        help_text: str,
        on_pick: Callable[[str], None],
        *,
        clear_to: str = "",
        clear_tooltip: str = "Clear date",
        height: int = 42,
    ) -> ft.Container:
        formatted = _format_picker_date(value)
        is_present = formatted.lower() == "present"
        has_specific_date = bool(formatted) and not is_present
        display_text = formatted if formatted else placeholder
        return ft.Container(
            height=height,
            bgcolor=SURFACE_SOFT,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_SM,
            padding=ft.Padding.symmetric(horizontal=12),
            on_click=lambda _: self._open_date_picker(value, help_text, on_pick),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text(
                        display_text,
                        size=13.5,
                        color=TEXT_PRIMARY if formatted else TEXT_MUTED,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                        expand=True,
                    ),
                    ft.Container(
                        width=22,
                        height=22,
                        border_radius=4,
                        alignment=ft.Alignment(0, 0),
                        tooltip=clear_tooltip,
                        on_click=lambda _: on_pick(clear_to),
                        content=ft.Icon(ft.Icons.CLOSE, size=14, color=TEXT_MUTED),
                    )
                    if has_specific_date
                    else ft.Icon(ft.Icons.CALENDAR_TODAY_OUTLINED, size=15, color=TEXT_MUTED),
                ],
            ),
        )

    def _build_inline_date_field(
        self,
        value: str,
        placeholder: str,
        help_text: str,
        on_pick: Callable[[str], None],
        *,
        clear_to: str = "",
        clear_tooltip: str = "Clear date",
    ) -> ft.Container:
        formatted = _format_picker_date(value)
        is_present = formatted.lower() == "present"
        has_specific_date = bool(formatted) and not is_present
        return ft.Container(
            height=26,
            alignment=ft.Alignment(-1, 0),
            on_click=lambda _: self._open_date_picker(value, help_text, on_pick),
            content=ft.Row(
                tight=True,
                spacing=5,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text(
                        formatted if formatted else placeholder,
                        size=13,
                        weight=ft.FontWeight.W_600,
                        color=TEXT_PRIMARY if formatted else TEXT_MUTED,
                    ),
                    ft.Container(
                        width=18,
                        height=18,
                        border_radius=4,
                        alignment=ft.Alignment(0, 0),
                        tooltip=clear_tooltip,
                        on_click=lambda _: on_pick(clear_to),
                        content=ft.Icon(ft.Icons.CLOSE, size=13, color=TEXT_MUTED),
                    )
                    if (has_specific_date and clear_to)
                    else ft.Icon(ft.Icons.CALENDAR_TODAY_OUTLINED, size=13, color=TEXT_MUTED),
                ],
            ),
        )

    def _set_editor_date(self, attr: str, val: str) -> None:
        setattr(self, attr, val)
        self.ed_dirty = True
        self._persist_current_doc(silent=True)
        self.refresh()
        self._safe_update()

    def _set_new_date(self, attr: str, val: str) -> None:
        setattr(self, attr, val)
        self._notify_changed()

    def _select_parent(self, parent_id: str) -> None:
        self.ed_parent_id = parent_id
        self.ed_dirty = True
        self._persist_current_doc(silent=True)
        self.refresh()
        self._safe_update()

    def _toggle_metadata(self) -> None:
        self.show_metadata = not self.show_metadata
        self.refresh()
        self._safe_update()
