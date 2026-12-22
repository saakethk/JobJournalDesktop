"""Left master experience tree pane with search and drag-to-reparent."""

from __future__ import annotations

import logging
import re
from typing import Optional

import flet as ft

from ....backend import (
    ExpDoc,
    get_exp_types,
)
from ...ui.components import micro_label as _micro_label
from ...ui.tokens import (
    BG_CARD,
    BORDER,
    BRAND,
    PEACH_BG,
    PEACH_FG,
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


class TreeMixin:
    def _toggle_collapse(self, doc_id: str) -> None:
        if doc_id in self.collapsed_ids:
            self.collapsed_ids.remove(doc_id)
        else:
            self.collapsed_ids.add(doc_id)
        self.refresh()
        self._safe_update()

    def _apply_search_query(self, val: str) -> None:
        self.search_query = val
        self._tree_container.content = self._build_tree_content()
        self._safe_update()

    def _on_search_change(self, e: ft.ControlEvent) -> None:
        val = e.control.value or ""
        self._search_bar.sync(val)
        self._apply_search_query(val)

    def _clear_search(self) -> None:
        self._search_bar.clear()

    def _matches_query(self, doc: ExpDoc, q: str) -> bool:
        if not q:
            return True
        heading, sub = _card_heading(doc)
        return q in heading.lower() or q in sub.lower() or q in doc.metadata.type.lower() or q in doc.content.lower()

    def _build_tree_content(self) -> ft.Control:
        q = self.search_query.strip().lower()
        section_types = _ordered_section_types()
        grouped: dict[str, list[ExpDoc]] = {t: [] for t in section_types}
        for doc in self.state.list_top_level_experiences():
            doc_type = doc.metadata.type
            if doc_type not in grouped:
                grouped[doc_type] = []
                section_types.append(doc_type)
            grouped[doc_type].append(doc)

        list_controls: list[ft.Control] = []
        for sec_type in section_types:
            section_rows: list[ft.Control] = []
            for parent in grouped[sec_type]:
                children = self.state.get_experience_children(parent.id)
                matching_children = [c for c in children if self._matches_query(c, q)]
                parent_matches = self._matches_query(parent, q)
                if q and not parent_matches and not matching_children:
                    continue

                shown_children = children if (not q or parent_matches) else matching_children
                is_expanded = bool(q) or (parent.id not in self.collapsed_ids)

                section_rows.append(self._build_parent_row(parent, len(children), is_expanded))
                if children and is_expanded:
                    section_rows.extend(self._build_child_row(child) for child in shown_children)

            if not section_rows:
                continue

            if list_controls:
                list_controls.append(ft.Container(height=12))

            list_controls.append(
                ft.Container(
                    padding=ft.Padding.only(left=14, right=14, top=6, bottom=4),
                    content=ft.Row(
                        spacing=6,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[_micro_label(sec_type)],
                    ),
                )
            )
            list_controls.extend(section_rows)

        if not list_controls:
            list_controls.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=18, vertical=28),
                    content=ft.Text(
                        "No matching experiences." if q else "No experiences yet. Click '+ Log an experience' to start.",
                        size=12.5,
                        color=TEXT_MUTED,
                        text_align=ft.TextAlign.CENTER,
                    ),
                )
            )

        return ft.Container(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=8, vertical=10),
            content=ft.Column(
                expand=True,
                spacing=2,
                scroll=ft.ScrollMode.AUTO,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=list_controls,
            ),
        )

    def _build_parent_row(self, doc: ExpDoc, child_count: int, is_expanded: bool) -> ft.Control:
        heading, sub = _card_heading(doc)
        is_selected = self.selected_id == doc.id
        is_drop_hover = self._hover_parent_id == doc.id

        leading: ft.Control
        if child_count > 0:
            leading = ft.Container(
                width=22,
                height=22,
                border_radius=4,
                alignment=ft.Alignment(0, 0),
                on_click=lambda _, did=doc.id: self._toggle_collapse(did),
                content=ft.Icon(
                    ft.Icons.EXPAND_MORE if is_expanded else ft.Icons.CHEVRON_RIGHT,
                    size=16,
                    color=PEACH_FG if is_selected else TEXT_MUTED,
                ),
            )
        else:
            leading = ft.Container(width=22, height=22)

        text_col: list[ft.Control] = [
            ft.Text(
                heading,
                size=13,
                weight=ft.FontWeight.W_600,
                color=PEACH_FG if is_selected else TEXT_PRIMARY,
                max_lines=2,
                overflow=ft.TextOverflow.ELLIPSIS,
            )
        ]
        if sub:
            text_col.append(
                ft.Text(
                    sub,
                    size=11.5,
                    color=TEXT_SECONDARY if is_selected else TEXT_MUTED,
                    max_lines=1,
                    overflow=ft.TextOverflow.ELLIPSIS,
                )
            )

        add_btn = ft.Container(
            width=24,
            height=24,
            border_radius=RADIUS_SM,
            alignment=ft.Alignment(0, 0),
            tooltip=f"Add project under {heading}",
            on_click=lambda _, pid=doc.id: self._open_new_drawer(pid),
            content=ft.Icon(ft.Icons.ADD, size=15, color=TEXT_MUTED),
        )

        row_box = ft.Container(
            bgcolor=PEACH_BG if (is_selected or is_drop_hover) else None,
            border=(
                ft.Border.all(1.5, BRAND)
                if is_drop_hover
                else (ft.Border.only(left=ft.BorderSide(3, BRAND)) if is_selected else ft.Border.only(left=ft.BorderSide(3, "transparent")))
            ),
            border_radius=RADIUS_SM,
            padding=ft.Padding.only(left=4, right=6, top=7, bottom=7),
            on_click=lambda _, did=doc.id: self._select_doc(did),
            content=ft.Row(
                spacing=4,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    leading,
                    ft.Column(spacing=1, expand=True, controls=text_col),
                    add_btn,
                ],
            ),
        )

        def _on_will_accept(_, pid: str = doc.id) -> None:
            if self._dragging_id and self._dragging_id != pid and self._hover_parent_id != pid:
                self._hover_parent_id = pid
                row_box.bgcolor = PEACH_BG
                row_box.border = ft.Border.all(1.5, BRAND)
                self._safe_update()

        def _on_leave(_, pid: str = doc.id) -> None:
            if self._hover_parent_id == pid:
                self._hover_parent_id = None
                row_box.bgcolor = PEACH_BG if is_selected else None
                row_box.border = (
                    ft.Border.only(left=ft.BorderSide(3, BRAND))
                    if is_selected
                    else ft.Border.only(left=ft.BorderSide(3, "transparent"))
                )
                self._safe_update()

        def _on_accept(e: ft.DragTargetEvent, pid: str = doc.id) -> None:
            self._hover_parent_id = None
            drag_id = self._dragging_id
            if not drag_id:
                try:
                    drag_id = getattr(self.page.get_control(e.src_id), "data", None)
                except Exception:
                    drag_id = None
            self._dragging_id = None
            if drag_id and drag_id != pid:
                try:
                    self.state.move_experience_parent(drag_id, pid)
                    self.collapsed_ids.discard(pid)
                    if self.selected_id == drag_id:
                        self.ed_parent_id = pid
                    self.refresh()
                    self._safe_update()
                    self._notify_changed()
                    self.show_snack(f"Moved under {heading}.", False)
                except Exception as exc:
                    self.show_snack(f"Could not move: {exc}", True)
            else:
                self.refresh()
                self._safe_update()

        return ft.DragTarget(
            group="exp_item",
            on_will_accept=_on_will_accept,
            on_leave=_on_leave,
            on_accept=_on_accept,
            content=row_box,
        )

    def _build_child_row(self, doc: ExpDoc) -> ft.Control:
        heading, _ = _card_heading(doc)
        is_selected = self.selected_id == doc.id

        row_box = ft.Container(
            bgcolor=PEACH_BG if is_selected else None,
            border=ft.Border.only(left=ft.BorderSide(3, BRAND)) if is_selected else ft.Border.only(left=ft.BorderSide(3, "transparent")),
            border_radius=RADIUS_SM,
            padding=ft.Padding.only(left=10, right=10, top=6, bottom=6),
            on_click=lambda _, did=doc.id: self._select_doc(did),
            content=ft.Text(
                heading,
                size=12.5,
                weight=ft.FontWeight.W_600 if is_selected else ft.FontWeight.NORMAL,
                color=PEACH_FG if is_selected else TEXT_SECONDARY,
                max_lines=2,
                overflow=ft.TextOverflow.ELLIPSIS,
            ),
        )

        indented = ft.Container(
            margin=ft.Margin.only(left=15),
            border=ft.Border.only(left=ft.BorderSide(1, BORDER)),
            padding=ft.Padding.only(left=8),
            content=row_box,
        )

        ghost = ft.Container(
            opacity=0.35,
            margin=ft.Margin.only(left=23),
            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
            bgcolor=SURFACE_SOFT,
            border_radius=RADIUS_SM,
            content=ft.Text(heading, size=12.5, color=TEXT_MUTED),
        )

        feedback = ft.Container(
            width=220,
            bgcolor=BG_CARD,
            border=ft.Border.all(1.5, BRAND),
            border_radius=RADIUS_SM,
            padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            content=ft.Text(
                heading,
                size=12.5,
                weight=ft.FontWeight.W_600,
                color=TEXT_PRIMARY,
                max_lines=1,
                overflow=ft.TextOverflow.ELLIPSIS,
            ),
        )

        def _on_start(_, did: str = doc.id) -> None:
            self._dragging_id = did

        def _on_complete(_) -> None:
            self._dragging_id = None
            if self._hover_parent_id is not None:
                self._hover_parent_id = None
                self.refresh()
                self._safe_update()

        return ft.Draggable(
            group="exp_item",
            data=doc.id,
            content=indented,
            content_when_dragging=ghost,
            content_feedback=feedback,
            on_drag_start=_on_start,
            on_drag_complete=_on_complete,
        )
