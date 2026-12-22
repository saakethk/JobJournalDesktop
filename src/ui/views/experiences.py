"""Master-Detail Experiences Tree and WYSIWYG Block Editor integrated with src.memory.Memory."""

from __future__ import annotations

from datetime import date, datetime
import os
from pathlib import Path
import re
import shutil
import threading
from typing import Any, Callable, Optional
import webbrowser

import flet as ft

from ...memory.models import ExpDoc, get_exp_types
from ..md_blocks import (
    BlockKind,
    DocBlock,
    commit_block_text,
    detect_block_shortcut,
    parse_md_blocks,
    plain_text_to_md,
    render_block_spans,
    serialize_md_blocks,
)
from ..state import AppState
from ..theme import (
    BG_CARD,
    BORDER,
    RADIUS_MD,
    RADIUS_SM,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    outline_button,
    pill_badge,
)

# Shared visual tokens matching Applications page and drawers
BRAND = "#B85314"
BRAND_HOVER = "#9E450F"
SURFACE_SOFT = "#FBF8F3"
PEACH_BG = "#FCECD9"
PEACH_FG = "#9A4510"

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


def _format_picker_date(raw: str) -> str:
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


_LINK_TRIGGER_BRACKET_RE = re.compile(r"\[\[([^\[\]\n]*)$")
_LINK_TRIGGER_MD_RE = re.compile(r"\[([^\[\]\n]+)\]\(([^)\n]*)$")


def _detect_link_trigger(text: str) -> Optional[tuple[int, str, str]]:
    """Detects trailing '[[' or '[label](' link triggers.

    Returns (start_index, custom_label_or_empty, query) or None.
    """
    md_m = _LINK_TRIGGER_MD_RE.search(text)
    if md_m:
        return md_m.start(), md_m.group(1), md_m.group(2)
    br_m = _LINK_TRIGGER_BRACKET_RE.search(text)
    if br_m:
        return br_m.start(), "", br_m.group(1)
    return None


def _micro_label(text: str) -> ft.Text:
    return ft.Text(
        text.upper(),
        size=10.5,
        weight=ft.FontWeight.BOLD,
        style=ft.TextStyle(color=TEXT_MUTED, letter_spacing=0.6),
    )


def _brand_button(text: str, on_click=None, height: int = 40, radius: int = RADIUS_SM, size: float = 13.5) -> ft.Button:
    return ft.Button(
        content=text,
        height=height,
        on_click=on_click,
        style=ft.ButtonStyle(
            bgcolor={
                ft.ControlState.DEFAULT: BRAND,
                ft.ControlState.HOVERED: BRAND_HOVER,
            },
            color="#FFFFFF",
            text_style=ft.TextStyle(size=size, weight=ft.FontWeight.W_600),
            shape=ft.RoundedRectangleBorder(radius=radius),
            padding=ft.Padding.symmetric(horizontal=16),
            elevation=0,
        ),
    )


def _drawer_input(
    value: str,
    on_change,
    *,
    hint_text: str = "",
    multiline: bool = False,
    min_lines: int = 1,
    max_lines: int = 1,
    height: Optional[int] = 42,
) -> ft.Container:
    return ft.Container(
        height=None if multiline else height,
        bgcolor=SURFACE_SOFT,
        border=ft.Border.all(1, BORDER),
        border_radius=RADIUS_SM,
        padding=ft.Padding.symmetric(horizontal=12, vertical=10 if multiline else 0),
        alignment=None if multiline else ft.Alignment(-1, 0),
        content=ft.TextField(
            value=value,
            hint_text=hint_text,
            multiline=multiline,
            dense=True,
            min_lines=min_lines,
            max_lines=max_lines,
            border=ft.InputBorder.NONE,
            filled=False,
            content_padding=0,
            color=TEXT_PRIMARY,
            hint_style=ft.TextStyle(color=TEXT_MUTED, size=13),
            text_style=ft.TextStyle(color=TEXT_PRIMARY, size=13.5, height=1.45 if multiline else None),
            on_change=on_change,
        ),
    )


class ExperiencesView:
    """Master-Detail Experiences Tree: searchable grouped tree on the left, clean block editor on the right."""

    def __init__(
        self,
        page: ft.Page,
        state: AppState,
        show_snack: Callable[..., None],
        on_memory_changed: Optional[Callable[[], None]] = None,
        on_choose_dir: Optional[Callable[[], None]] = None,
        on_pick_image: Optional[Callable[[], None]] = None,
    ):
        self.page = page
        self.state = state
        self.show_snack = show_snack
        self.on_memory_changed = on_memory_changed
        self.on_choose_dir = on_choose_dir
        self.on_pick_image = on_pick_image

        self.search_query: str = ""
        self._search_field = ft.TextField(
            value="",
            hint_text="Search experiences",
            expand=True,
            dense=True,
            border=ft.InputBorder.NONE,
            filled=False,
            content_padding=0,
            color=TEXT_PRIMARY,
            text_size=13.5,
            hint_style=ft.TextStyle(color=TEXT_MUTED, size=13),
            on_change=self._on_search_change,
        )
        self._search_clear_btn = ft.Container(
            width=24,
            height=24,
            border_radius=RADIUS_SM,
            alignment=ft.Alignment(0, 0),
            visible=False,
            on_click=lambda _: self._clear_search(),
            content=ft.Icon(ft.Icons.CLOSE, size=15, color=TEXT_MUTED),
        )
        self._search_box = ft.Container(
            width=260,
            height=40,
            bgcolor=SURFACE_SOFT,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_SM,
            padding=ft.Padding.only(left=12, right=6),
            content=ft.Row(
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(ft.Icons.SEARCH, size=17, color=TEXT_MUTED),
                    self._search_field,
                    self._search_clear_btn,
                ],
            ),
        )
        self._tree_container = ft.Container(width=330, bgcolor="#FCFBF9")
        self.collapsed_ids: set[str] = {"university_of_florida"}  # keep dense course list tidy by default
        self.selected_id: Optional[str] = None
        self.fullscreen: bool = False
        self.show_metadata: bool = False
        self.show_new_drawer: bool = False
        self.new_parent_id: Optional[str] = None

        # Editor draft state
        self.ed_title: str = ""
        self.ed_company: str = ""
        self.ed_location: str = ""
        self.ed_degree: str = ""
        self.ed_link: str = ""
        self.ed_type: str = "work"
        self.ed_start: str = ""
        self.ed_end: str = ""
        self.ed_parent_id: str = "__top__"
        self.ed_raw_content: str = ""
        self.ed_h1_line: Optional[str] = None
        self.ed_blocks: list[DocBlock] = []
        self.ed_blocks_modified: bool = False
        self.editing_block_idx: Optional[int] = None
        self._quick_draft: str = ""
        self._quick_kind: BlockKind = "paragraph"
        self._focus_quick: bool = False
        self._link_suggest_container = ft.Container(visible=False)
        self._link_ctx: Optional[tuple[str, int, int, str]] = None  # (mode, block_idx, start_pos, custom_label)
        self._blur_timer: Optional[threading.Timer] = None
        self.ed_dirty: bool = False
        self.ed_status_text: Optional[ft.Text] = None
        self._autosave_timer: Optional[threading.Timer] = None
        self._save_lock = threading.Lock()
        self._autosave_delay_sec: float = 0.8

        # Drag-to-reparent state
        self._dragging_id: Optional[str] = None
        self._hover_parent_id: Optional[str] = None

        # New experience draft state
        self.new_type: str = "project"
        self.new_title: str = ""
        self.new_company: str = ""
        self.new_location: str = ""
        self.new_degree: str = ""
        self.new_link: str = ""
        self.new_start: str = datetime.today().strftime("%Y-%m-%d")
        self.new_end: str = "Present"

        initial_doc = self._default_selection()
        if initial_doc is not None:
            self._load_editor_state(initial_doc.id)

        self.root = ft.Container(expand=True, bgcolor=BG_CARD)
        self.refresh()

    def build(self) -> ft.Control:
        self.refresh()
        return self.root

    def on_memory_dir_changed(self) -> None:
        """Resets selection and draft state after switching the active experiences directory."""
        self._cancel_autosave()
        self.search_query = ""
        self.selected_id = None
        self.fullscreen = False
        self.show_metadata = False
        self.editing_block_idx = None
        self._quick_draft = ""
        self._quick_kind = "paragraph"
        self._focus_quick = False
        self._hide_link_suggestions()
        self.ed_dirty = False
        self.ed_blocks_modified = False
        self.show_new_drawer = False
        self._dragging_id = None
        self._hover_parent_id = None
        default_doc = self._default_selection()
        if default_doc is not None:
            self._load_editor_state(default_doc.id)
        self.refresh()

    def _safe_update(self) -> None:
        try:
            self.page.update()
        except Exception:
            pass

    def _notify_changed(self) -> None:
        if self.on_memory_changed:
            self.on_memory_changed()

    def _default_selection(self) -> Optional[ExpDoc]:
        tops = self.state.top_level_docs()
        if not tops:
            return None
        work = [d for d in tops if d.metadata.type == "work"]
        return work[0] if work else tops[0]

    def _load_editor_state(self, doc_id: str) -> None:
        doc = self.state.mem.docs.get(doc_id)
        if not doc:
            return
        self.selected_id = doc_id
        parent = self.state.mem.get_parent(doc_id)
        self.ed_parent_id = parent.id if parent else "__top__"
        self.ed_type = doc.metadata.type
        self.ed_title = doc.metadata.title
        self.ed_company = getattr(doc.metadata, "company", "") or ""
        self.ed_location = getattr(doc.metadata, "location", "") or ""
        self.ed_degree = getattr(doc.metadata, "degree", "") or ""
        self.ed_link = getattr(doc.metadata, "link", "") or ""
        self.ed_start = doc.metadata.start_date
        self.ed_end = doc.metadata.end_date or "Present"
        self.ed_raw_content = doc.content
        self.ed_h1_line, self.ed_blocks = parse_md_blocks(doc.content)
        self.ed_blocks_modified = False
        self.editing_block_idx = None
        self._quick_draft = ""
        self._quick_kind = "paragraph"
        self._focus_quick = False
        self._hide_link_suggestions()
        self.ed_dirty = False

    def _select_doc(self, doc_id: str) -> None:
        if doc_id == self.selected_id:
            return
        self._flush_autosave()
        self._load_editor_state(doc_id)
        self.refresh()
        self._safe_update()

    def _toggle_collapse(self, doc_id: str) -> None:
        if doc_id in self.collapsed_ids:
            self.collapsed_ids.remove(doc_id)
        else:
            self.collapsed_ids.add(doc_id)
        self.refresh()
        self._safe_update()

    def _on_search_change(self, e: ft.ControlEvent) -> None:
        self.search_query = e.control.value or ""
        self._search_clear_btn.visible = bool(self.search_query)
        self._tree_container.content = self._build_tree_content()
        self._safe_update()

    def _clear_search(self) -> None:
        self.search_query = ""
        self._search_field.value = ""
        self._search_clear_btn.visible = False
        self._tree_container.content = self._build_tree_content()
        self._safe_update()

    def _matches_query(self, doc: ExpDoc, q: str) -> bool:
        if not q:
            return True
        heading, sub = _card_heading(doc)
        return q in heading.lower() or q in sub.lower() or q in doc.metadata.type.lower() or q in doc.content.lower()

    # ---- Top-Level Render ----

    def refresh(self) -> None:
        if self.selected_id is None or self.selected_id not in self.state.mem.docs:
            default_doc = self._default_selection()
            if default_doc is not None:
                self._load_editor_state(default_doc.id)
            else:
                self.selected_id = None

        if self.fullscreen and self.selected_id and self.selected_id in self.state.mem.docs:
            self.root.content = self._build_editor_pane(self.state.mem.docs[self.selected_id])
            return

        self._search_field.value = self.search_query
        self._search_clear_btn.visible = bool(self.search_query)

        header = ft.Container(
            bgcolor=BG_CARD,
            padding=ft.Padding.symmetric(horizontal=22, vertical=20),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text("Experiences", size=26, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ft.Row(
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            self._search_box,
                            _brand_button("+ Log an experience", on_click=lambda _: self._open_new_drawer(None)),
                        ],
                    ),
                ],
            ),
        )

        self._tree_container.content = self._build_tree_content()
        editor_pane = (
            self._build_editor_pane(self.state.mem.docs[self.selected_id])
            if self.selected_id and self.selected_id in self.state.mem.docs
            else self._build_empty_editor()
        )

        self.root.content = ft.Container(
            expand=True,
            bgcolor=BG_CARD,
            content=ft.Column(
                spacing=0,
                expand=True,
                controls=[
                    header,
                    ft.Divider(height=1, color=BORDER),
                    ft.Row(
                        expand=True,
                        spacing=0,
                        vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=[
                            self._tree_container,
                            ft.Container(width=1, bgcolor=BORDER),
                            editor_pane,
                        ],
                    ),
                ],
            ),
        )

    def get_overlays(self) -> list[ft.Control]:
        """Returns full-window overlays (new experience drawer) to render above the sidebar."""
        if self.show_new_drawer:
            return [self._wrap_new_drawer()]
        return []

    # ---- Left Master Tree Pane ----

    def _build_tree_content(self) -> ft.Control:
        q = self.search_query.strip().lower()
        section_types = _ordered_section_types()
        grouped: dict[str, list[ExpDoc]] = {t: [] for t in section_types}
        for doc in self.state.top_level_docs():
            doc_type = doc.metadata.type
            if doc_type not in grouped:
                grouped[doc_type] = []
                section_types.append(doc_type)
            grouped[doc_type].append(doc)

        list_controls: list[ft.Control] = []
        for sec_type in section_types:
            section_rows: list[ft.Control] = []
            for parent in grouped[sec_type]:
                children = self.state.mem.get_children(parent.id)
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
                    self.state.move_exp_parent(drag_id, pid)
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

    # ---- Right Detail Editor Pane (WYSIWYG Blocks — No Raw Markdown) ----

    def _build_empty_editor(self) -> ft.Control:
        if not self.state.mem.docs:
            _, display_path = self.state.experiences_dir_display()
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
        doc_path = self.state.mem.doc_paths.get(doc.id)
        if doc_path is not None:
            target = (doc_path.parent / clean).resolve()
            for candidate_id, candidate_path in self.state.mem.doc_paths.items():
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
            for ch in self.state.mem.get_children(cur):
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
        for d in sorted(self.state.mem.docs.values(), key=lambda x: _card_heading(x)[0].lower()):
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
            first_date=date(2005, 1, 1),
            last_date=date(2035, 12, 31),
            help_text=help_text,
            on_change=_handle_change,
        )
        self.page.show_dialog(picker)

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
            parent_doc = self.state.mem.get_parent(doc.id)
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

    def _build_blocks_list(self, doc: ExpDoc, *, editable: bool = True) -> list[ft.Control]:
        if not self.ed_blocks and not editable:
            return [
                ft.Container(
                    padding=ft.Padding.symmetric(vertical=12),
                    content=ft.Text(
                        "Nothing written yet. Click 'Edit' to start writing.",
                        size=14,
                        color=TEXT_MUTED,
                    ),
                )
            ]
        out: list[ft.Control] = []
        num_seq = 0
        for idx, blk in enumerate(self.ed_blocks):
            prev_kind = self.ed_blocks[idx - 1].kind if idx > 0 else None
            if blk.kind == "numbered":
                num_seq = num_seq + 1 if prev_kind == "numbered" else 1
            else:
                num_seq = 0

            if blk.kind in ("h2", "h3"):
                top_pad = 16 if idx > 0 else 2
                bottom_pad = 5
            elif blk.kind in ("bullet", "numbered"):
                top_pad = 3 if prev_kind == blk.kind else 5
                bottom_pad = 3
            elif blk.kind == "image":
                top_pad = 12
                bottom_pad = 8
            else:
                top_pad = 10 if (idx > 0 and prev_kind not in ("h2", "h3")) else 2
                bottom_pad = 4

            if editable and idx == self.editing_block_idx and blk.kind != "image":
                ctrl = self._build_editing_block(idx, blk, num_seq)
                out.append(ft.Container(padding=ft.Padding.only(top=top_pad, bottom=bottom_pad), content=ctrl))
                out.append(self._link_suggest_container)
                continue
            else:
                ctrl = self._build_display_block(doc, idx, blk, num_seq, editable=editable)

            out.append(ft.Container(padding=ft.Padding.only(top=top_pad, bottom=bottom_pad), content=ctrl))
        return out

    def _make_rich_text(
        self,
        doc: ExpDoc,
        blk: DocBlock,
        *,
        size: float,
        color: str,
        weight: ft.FontWeight = ft.FontWeight.NORMAL,
        italic: bool = False,
        height: float = 1.55,
    ) -> ft.Text:
        spans: list[ft.TextSpan] = []
        for sp in render_block_spans(blk):
            if sp.url:
                spans.append(
                    ft.TextSpan(
                        text=sp.text,
                        style=ft.TextStyle(
                            color=BRAND,
                            weight=ft.FontWeight.W_500,
                            decoration=ft.TextDecoration.UNDERLINE,
                            decoration_color="#E8B692",
                        ),
                        on_click=lambda _, u=sp.url: self._resolve_and_open_link(doc, u),
                    )
                )
            else:
                spans.append(
                    ft.TextSpan(
                        text=sp.text,
                        style=ft.TextStyle(
                            color=color,
                            weight=ft.FontWeight.BOLD if sp.bold else weight,
                            italic=sp.italic or italic,
                        ),
                    )
                )
        return ft.Text(
            spans=spans,
            size=size,
            color=color,
            style=ft.TextStyle(height=height),
        )

    def _build_display_block(self, doc: ExpDoc, idx: int, blk: DocBlock, num_seq: int, *, editable: bool = True) -> ft.Control:
        if blk.kind == "image":
            doc_path = self.state.mem.doc_paths.get(doc.id)
            img_path: Optional[Path] = None
            if doc_path is not None and blk.src:
                candidate = (doc_path.parent / blk.src).resolve()
                if candidate.exists():
                    img_path = candidate

            img_children: list[ft.Control] = []
            if img_path is not None:
                img_children.append(
                    ft.Container(
                        border=ft.Border.all(1, BORDER),
                        border_radius=RADIUS_MD,
                        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                        content=ft.Image(src=str(img_path), height=280, fit=ft.BoxFit.CONTAIN),
                    )
                )
            caption_controls: list[ft.Control] = [
                ft.Text(
                    blk.text or Path(blk.src).name,
                    size=12,
                    color=TEXT_MUTED,
                    expand=True,
                )
            ]
            if editable:
                caption_controls.append(
                    ft.Container(
                        width=24,
                        height=24,
                        border_radius=4,
                        alignment=ft.Alignment(0, 0),
                        tooltip="Remove image",
                        on_click=lambda _, i=idx: self._delete_block(i),
                        content=ft.Icon(ft.Icons.CLOSE, size=14, color=TEXT_MUTED),
                    )
                )
            img_children.append(
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=caption_controls,
                )
            )
            return ft.Column(spacing=6, horizontal_alignment=ft.CrossAxisAlignment.START, controls=img_children)

        if blk.kind == "h2":
            inner: ft.Control = self._make_rich_text(
                doc, blk, size=17, color=TEXT_PRIMARY, weight=ft.FontWeight.BOLD, height=1.3
            )
        elif blk.kind == "h3":
            inner = self._make_rich_text(
                doc, blk, size=14.5, color=TEXT_PRIMARY, weight=ft.FontWeight.BOLD, height=1.35
            )
        elif blk.kind == "bullet":
            inner = ft.Row(
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.START,
                controls=[
                    ft.Container(
                        width=10,
                        padding=ft.Padding.only(top=7),
                        content=ft.Container(width=5, height=5, border_radius=3, bgcolor=BRAND),
                    ),
                    ft.Container(
                        expand=True,
                        content=self._make_rich_text(doc, blk, size=14, color=TEXT_PRIMARY, height=1.52),
                    ),
                ],
            )
        elif blk.kind == "numbered":
            inner = ft.Row(
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.START,
                controls=[
                    ft.Container(
                        width=20,
                        padding=ft.Padding.only(top=1),
                        content=ft.Text(f"{num_seq}.", size=14, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                    ),
                    ft.Container(
                        expand=True,
                        content=self._make_rich_text(doc, blk, size=14, color=TEXT_PRIMARY, height=1.52),
                    ),
                ],
            )
        elif blk.kind == "quote":
            inner = ft.Container(
                border=ft.Border.only(left=ft.BorderSide(3, BORDER)),
                padding=ft.Padding.only(left=14, top=2, bottom=2),
                content=self._make_rich_text(doc, blk, size=14, color=TEXT_SECONDARY, italic=True, height=1.55),
            )
        else:
            inner = self._make_rich_text(doc, blk, size=14, color=TEXT_PRIMARY, height=1.58)

        return ft.Container(
            border_radius=RADIUS_SM,
            padding=ft.Padding.symmetric(horizontal=6, vertical=2),
            margin=ft.Margin.only(left=-6, right=-6),
            on_click=(lambda _, i=idx: self._start_editing_block(i)) if editable else None,
            content=inner,
        )

    def _build_quick_compose_line(self) -> ft.Control:
        """Always-ready Notion-style input line: type Markdown shortcuts to convert live."""
        if self._quick_kind == "h2":
            ts = ft.TextStyle(size=17, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY, height=1.3)
            hint = "Heading"
        elif self._quick_kind == "h3":
            ts = ft.TextStyle(size=14.5, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY, height=1.35)
            hint = "Subheading"
        elif self._quick_kind == "quote":
            ts = ft.TextStyle(size=14, color=TEXT_SECONDARY, italic=True, height=1.55)
            hint = "Quote..."
        elif self._quick_kind == "bullet":
            ts = ft.TextStyle(size=14, color=TEXT_PRIMARY, height=1.55)
            hint = "List item"
        elif self._quick_kind == "numbered":
            ts = ft.TextStyle(size=14, color=TEXT_PRIMARY, height=1.55)
            hint = "List item"
        else:
            ts = ft.TextStyle(size=14, color=TEXT_PRIMARY, height=1.55)
            hint = (
                "Write, or type '# ', '- ', '> ', '[[' to link..."
                if not self.ed_blocks
                else "Continue writing, or type '# ', '- ', '[[' to link..."
            )

        prefix: list[ft.Control] = []
        if self._quick_kind == "bullet":
            prefix.append(
                ft.Container(
                    width=10,
                    padding=ft.Padding.only(top=7),
                    content=ft.Container(width=5, height=5, border_radius=3, bgcolor=BRAND),
                )
            )
        elif self._quick_kind == "numbered":
            num_val = 1
            if self.ed_blocks and self.ed_blocks[-1].kind == "numbered":
                k = len(self.ed_blocks) - 1
                while k >= 0 and self.ed_blocks[k].kind == "numbered":
                    num_val += 1
                    k -= 1
            prefix.append(
                ft.Container(
                    width=20,
                    padding=ft.Padding.only(top=1),
                    content=ft.Text(f"{num_val}.", size=14, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                )
            )

        should_focus = self._focus_quick
        self._focus_quick = False
        tf = ft.TextField(
            value=self._quick_draft,
            hint_text=hint,
            autofocus=should_focus,
            multiline=True,
            shift_enter=True,
            min_lines=1,
            max_lines=10,
            dense=True,
            border=ft.InputBorder.NONE,
            filled=False,
            content_padding=0,
            text_style=ts,
            hint_style=ft.TextStyle(color=TEXT_MUTED, size=14),
            expand=True,
            on_change=lambda e: self._on_quick_change(e.control.value or ""),
            on_submit=lambda e: self._submit_quick(e.control.value or ""),
        )

        inner: ft.Control = ft.Row(
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.START,
            controls=[*prefix, tf],
        )
        if self._quick_kind == "quote":
            inner = ft.Container(
                border=ft.Border.only(left=ft.BorderSide(3, BORDER)),
                padding=ft.Padding.only(left=14, top=2, bottom=2),
                content=inner,
            )

        return ft.Container(
            padding=ft.Padding.only(top=10, bottom=6),
            content=inner,
        )

    def _relative_md_link(self, target_doc_id: str) -> str:
        """Computes a repo-style relative Markdown path from the active doc to target_doc_id."""
        if not self.selected_id:
            return f"./{target_doc_id}/main.md"
        from_path = self.state.mem.doc_paths.get(self.selected_id)
        to_path = self.state.mem.doc_paths.get(target_doc_id)
        if from_path is None or to_path is None:
            return f"./{target_doc_id}/main.md"
        rel = os.path.relpath(to_path.resolve(), from_path.parent.resolve()).replace(os.sep, "/")
        if not rel.startswith("."):
            rel = "./" + rel
        return rel

    def _matching_link_docs(self, query: str, limit: int = 6) -> list[ExpDoc]:
        q = query.strip().lower()
        candidates: list[tuple[int, str, ExpDoc]] = []
        for d in self.state.mem.docs.values():
            if d.id == self.selected_id:
                continue
            heading, sub = _card_heading(d)
            parent = self.state.mem.get_parent(d.id)
            parent_name = _card_heading(parent)[0] if parent else ""
            hay_h = heading.lower()
            hay_all = f"{heading} {sub} {parent_name} {d.metadata.type}".lower()
            if q and q not in hay_all:
                continue
            if not q:
                rank = 1
            elif hay_h.startswith(q):
                rank = 0
            elif q in hay_h:
                rank = 1
            else:
                rank = 2
            candidates.append((rank, hay_h, d))
        candidates.sort(key=lambda item: (item[0], item[1]))
        return [d for _, _, d in candidates[:limit]]

    def _hide_link_suggestions(self) -> None:
        self._link_ctx = None
        self._link_suggest_container.visible = False
        self._link_suggest_container.content = None

    def _update_link_suggestions(self, mode: str, block_idx: int, text: str) -> None:
        trigger = _detect_link_trigger(text)
        if trigger is None:
            if self._link_suggest_container.visible:
                self._hide_link_suggestions()
                self._safe_update()
            return

        start_pos, custom_label, query = trigger
        matches = self._matching_link_docs(query)
        self._link_ctx = (mode, block_idx, start_pos, custom_label)

        rows: list[ft.Control] = [
            ft.Container(
                padding=ft.Padding.only(left=12, right=12, top=8, bottom=4),
                content=_micro_label("Link to experience"),
            )
        ]
        if not matches:
            rows.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                    content=ft.Text(
                        f"No pages matching '{query}'." if query else "No other experiences to link.",
                        size=12.5,
                        color=TEXT_MUTED,
                    ),
                )
            )
        else:
            for d in matches:
                heading, sub = _card_heading(d)
                parent = self.state.mem.get_parent(d.id)
                meta_text = sub or (f"Under {_card_heading(parent)[0]}" if parent else d.metadata.type.capitalize())
                rows.append(
                    ft.Container(
                        border_radius=RADIUS_SM,
                        padding=ft.Padding.symmetric(horizontal=10, vertical=7),
                        margin=ft.Margin.symmetric(horizontal=4),
                        on_click=lambda _, tid=d.id, lbl=heading: self._insert_link_suggestion(tid, lbl),
                        content=ft.Row(
                            spacing=9,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Icon(ft.Icons.DESCRIPTION_OUTLINED, size=15, color=PEACH_FG),
                                ft.Column(
                                    spacing=1,
                                    expand=True,
                                    controls=[
                                        ft.Text(
                                            heading,
                                            size=13,
                                            weight=ft.FontWeight.W_600,
                                            color=TEXT_PRIMARY,
                                            max_lines=1,
                                            overflow=ft.TextOverflow.ELLIPSIS,
                                        ),
                                        ft.Text(
                                            meta_text,
                                            size=11.5,
                                            color=TEXT_MUTED,
                                            max_lines=1,
                                            overflow=ft.TextOverflow.ELLIPSIS,
                                        ),
                                    ],
                                ),
                                ft.Text(d.metadata.type.capitalize(), size=10.5, color=TEXT_MUTED),
                            ],
                        ),
                    )
                )

        self._link_suggest_container.content = ft.Container(
            width=420,
            margin=ft.Margin.only(top=4, bottom=6),
            padding=ft.Padding.only(bottom=6),
            bgcolor=BG_CARD,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_MD,
            content=ft.Column(tight=True, spacing=1, controls=rows),
        )
        self._link_suggest_container.visible = True
        self._safe_update()

    def _insert_link_suggestion(self, target_doc_id: str, target_heading: str) -> None:
        if self._blur_timer is not None:
            self._blur_timer.cancel()
            self._blur_timer = None
        ctx = self._link_ctx
        if ctx is None:
            return
        mode, block_idx, start_pos, custom_label = ctx
        rel_path = self._relative_md_link(target_doc_id)
        label = custom_label.strip() or target_heading
        inserted = f"[{label}]({rel_path}) "

        self._hide_link_suggestions()
        if mode == "quick":
            prefix = self._quick_draft[:start_pos]
            self._quick_draft = prefix + inserted
            self._focus_quick = True
            self.ed_dirty = True
            self._set_dirty_ui()
            self.refresh()
            self._safe_update()
        elif mode == "block" and 0 <= block_idx < len(self.ed_blocks):
            blk = self.ed_blocks[block_idx]
            prefix = blk.text[:start_pos]
            blk.text = prefix + inserted
            blk.dirty = True
            self.ed_blocks_modified = True
            self.editing_block_idx = block_idx
            self._set_dirty_ui()
            self.refresh()
            self._safe_update()

    def _on_quick_change(self, val: str) -> None:
        # Handle pasted multi-line Markdown immediately into rendered blocks
        if "\n" in val:
            self._hide_link_suggestions()
            lines = val.split("\n")
            completed, tail = lines[:-1], lines[-1]
            for ln in completed:
                self._commit_quick_line(ln)
            self._quick_draft = tail
            shortcut = detect_block_shortcut(self._quick_draft)
            if shortcut is not None:
                self._quick_kind, self._quick_draft = shortcut
            self._focus_quick = True
            self.refresh()
            self._safe_update()
            return

        shortcut = detect_block_shortcut(val)
        if shortcut is not None:
            self._hide_link_suggestions()
            new_kind, remainder = shortcut
            self._quick_kind = new_kind
            self._quick_draft = remainder
            self._focus_quick = True
            self.refresh()
            self._safe_update()
            return

        self._quick_draft = val
        if val.strip():
            self._set_dirty_ui()
        self._update_link_suggestions("quick", -1, val)

    def _commit_quick_line(self, line: str) -> None:
        text = line.strip()
        if not text:
            self._quick_kind = "paragraph"
            return
        kind = self._quick_kind
        shortcut = detect_block_shortcut(text)
        if shortcut is not None:
            kind, text = shortcut
            text = text.strip()
        if not text:
            self._quick_kind = "paragraph"
            return
        blk = DocBlock(kind=kind, text="", dirty=True)
        commit_block_text(blk, text)
        self.ed_blocks.append(blk)
        self.ed_blocks_modified = True
        self.ed_dirty = True
        self._quick_kind = kind if kind in ("bullet", "numbered") else "paragraph"

    def _submit_quick(self, val: str) -> None:
        if not val.strip():
            if self._quick_kind in ("bullet", "numbered", "quote"):
                self._quick_kind = "paragraph"
                self._quick_draft = ""
                self._focus_quick = True
                self.refresh()
                self._safe_update()
            return
        self._hide_link_suggestions()
        self._commit_quick_line(val)
        self._quick_draft = ""
        self._focus_quick = True
        self._persist_current_doc(silent=True)
        self.refresh()
        self._safe_update()

    def _build_editing_block(self, idx: int, blk: DocBlock, num_seq: int) -> ft.Control:
        if blk.kind == "h2":
            ts = ft.TextStyle(size=17, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY, height=1.3)
            hint = "Heading"
        elif blk.kind == "h3":
            ts = ft.TextStyle(size=14.5, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY, height=1.35)
            hint = "Subheading"
        elif blk.kind == "quote":
            ts = ft.TextStyle(size=14, color=TEXT_SECONDARY, italic=True, height=1.55)
            hint = "Quote..."
        else:
            ts = ft.TextStyle(size=14, color=TEXT_PRIMARY, height=1.55)
            hint = "List item..." if blk.kind in ("bullet", "numbered") else "Write, or type '# ', '- ', '> '..."

        tf = ft.TextField(
            value=blk.text,
            hint_text=hint,
            autofocus=True,
            multiline=True,
            shift_enter=True,
            min_lines=1,
            max_lines=12,
            dense=True,
            border=ft.InputBorder.NONE,
            filled=False,
            content_padding=0,
            text_style=ts,
            hint_style=ft.TextStyle(color=TEXT_MUTED, size=ts.size or 14),
            expand=True,
            on_change=lambda e, i=idx: self._on_block_text_change(i, e.control.value or ""),
            on_submit=lambda e, i=idx: self._submit_editing_block(i, e.control.value or ""),
            on_blur=lambda _, i=idx: self._finish_editing_block(i),
        )

        prefix: list[ft.Control] = []
        if blk.kind == "bullet":
            prefix.append(
                ft.Container(
                    width=10,
                    padding=ft.Padding.only(top=7),
                    content=ft.Container(width=5, height=5, border_radius=3, bgcolor=BRAND),
                )
            )
        elif blk.kind == "numbered":
            prefix.append(
                ft.Container(
                    width=20,
                    padding=ft.Padding.only(top=1),
                    content=ft.Text(f"{num_seq}.", size=14, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                )
            )

        remove_btn = ft.Container(
            width=24,
            height=24,
            border_radius=4,
            alignment=ft.Alignment(0, 0),
            tooltip="Delete block",
            on_click=lambda _, i=idx: self._delete_block(i),
            content=ft.Icon(ft.Icons.CLOSE, size=14, color=TEXT_MUTED),
        )

        return ft.Container(
            bgcolor=SURFACE_SOFT,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_SM,
            padding=ft.Padding.symmetric(horizontal=8, vertical=6),
            margin=ft.Margin.only(left=-8, right=-8),
            content=ft.Row(
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.START,
                controls=[*prefix, tf, remove_btn],
            ),
        )

    def _start_editing_block(self, idx: int) -> None:
        if 0 <= idx < len(self.ed_blocks):
            self.editing_block_idx = idx
            self.refresh()
            self._safe_update()

    def _on_block_text_change(self, idx: int, val: str) -> None:
        if not (0 <= idx < len(self.ed_blocks)):
            return
        # Split pasted multi-line input into separate rendered blocks
        if "\n" in val:
            lines = val.split("\n")
            cur_blk = self.ed_blocks[idx]
            first_shortcut = detect_block_shortcut(lines[0])
            if first_shortcut is not None:
                cur_blk.kind, first_text = first_shortcut
            else:
                first_text = lines[0]
            commit_block_text(cur_blk, first_text)
            insert_at = idx + 1
            for extra_ln in lines[1:-1]:
                if not extra_ln.strip():
                    continue
                sh = detect_block_shortcut(extra_ln)
                ek, et = sh if sh is not None else ("paragraph", extra_ln)
                nb = DocBlock(kind=ek, text="", dirty=True)
                commit_block_text(nb, et.strip())
                self.ed_blocks.insert(insert_at, nb)
                insert_at += 1
            tail = lines[-1]
            t_sh = detect_block_shortcut(tail)
            tk, tt = t_sh if t_sh is not None else (cur_blk.kind if cur_blk.kind in ("bullet", "numbered") else "paragraph", tail)
            tail_blk = DocBlock(kind=tk, text=tt, dirty=True)
            self.ed_blocks.insert(insert_at, tail_blk)
            self.editing_block_idx = insert_at
            self.ed_blocks_modified = True
            self.ed_dirty = True
            self.refresh()
            self._safe_update()
            return

        # Live Notion shortcut conversion (e.g. typing '# ', '## ', '- ', '1. ', '> ')
        shortcut = detect_block_shortcut(val)
        if shortcut is not None:
            new_kind, remainder = shortcut
            self.ed_blocks[idx].kind = new_kind
            self.ed_blocks[idx].text = remainder
            self.ed_blocks[idx].dirty = True
            self.ed_blocks_modified = True
            self.ed_dirty = True
            self.refresh()
            self._safe_update()
            return

        self.ed_blocks[idx].text = val
        self.ed_blocks[idx].dirty = True
        self.ed_blocks_modified = True
        self._set_dirty_ui()
        self._update_link_suggestions("block", idx, val)

    def _submit_editing_block(self, idx: int, val: str) -> None:
        if not (0 <= idx < len(self.ed_blocks)):
            return
        self._hide_link_suggestions()
        blk = self.ed_blocks[idx]
        if not val.strip():
            if blk.kind in ("bullet", "numbered", "quote"):
                blk.kind = "paragraph"
                blk.text = ""
                blk.dirty = True
                self.ed_blocks_modified = True
                self.refresh()
                self._safe_update()
                return
            self.ed_blocks.pop(idx)
            self.editing_block_idx = None
            self.ed_blocks_modified = True
            self.refresh()
            self._safe_update()
            return

        shortcut = detect_block_shortcut(val)
        if shortcut is not None:
            blk.kind, val = shortcut
        commit_block_text(blk, val)
        self.ed_blocks_modified = True
        self.ed_dirty = True

        # Auto-insert a matching next block (Notion-style list continuation!)
        next_kind: BlockKind = blk.kind if blk.kind in ("bullet", "numbered") else "paragraph"
        new_blk = DocBlock(kind=next_kind, text="", dirty=True)
        self.ed_blocks.insert(idx + 1, new_blk)
        self.editing_block_idx = idx + 1
        self._persist_current_doc(silent=True)
        self.refresh()
        self._safe_update()

    def _finish_editing_block(self, idx: int) -> None:
        if self.editing_block_idx != idx:
            return
        # If link suggestions are open, defer collapse briefly so clicking a suggestion lands first
        if self._link_suggest_container.visible:
            if self._blur_timer is not None:
                self._blur_timer.cancel()
            t = threading.Timer(0.18, lambda i=idx: self._finalize_blur(i))
            t.daemon = True
            self._blur_timer = t
            t.start()
            return
        self._finalize_blur(idx)

    def _finalize_blur(self, idx: int) -> None:
        self._blur_timer = None
        if self.editing_block_idx != idx:
            return
        self._hide_link_suggestions()
        self.editing_block_idx = None
        if 0 <= idx < len(self.ed_blocks):
            blk = self.ed_blocks[idx]
            if not blk.text.strip():
                if blk.kind != "image":
                    self.ed_blocks.pop(idx)
                    self.ed_blocks_modified = True
            elif blk.dirty:
                shortcut = detect_block_shortcut(blk.text)
                if shortcut is not None:
                    blk.kind, blk.text = shortcut
                commit_block_text(blk, blk.text)
                self.ed_blocks_modified = True
        if self.ed_blocks_modified or self.ed_dirty:
            self._persist_current_doc(silent=True)
        self.refresh()
        self._safe_update()

    def _add_block(self, kind: BlockKind) -> None:
        blk = DocBlock(kind=kind, text="", dirty=True)
        self.ed_blocks.append(blk)
        self.ed_blocks_modified = True
        self.ed_dirty = True
        self.editing_block_idx = len(self.ed_blocks) - 1
        self.refresh()
        self._safe_update()

    def add_images_from_paths(self, file_paths: list[str]) -> int:
        """Copies selected image file(s) into the active experience's assets/ folder and appends blocks."""
        if not self.selected_id:
            return 0
        doc_path = self.state.mem.doc_paths.get(self.selected_id)
        if doc_path is None:
            self.show_snack("Save the experience first before adding images.", True)
            return 0

        # Flush any active quick-compose draft so images appear after text written above
        if self._quick_draft.strip():
            self._commit_quick_line(self._quick_draft)
            self._quick_draft = ""
        if self.editing_block_idx is not None and 0 <= self.editing_block_idx < len(self.ed_blocks):
            active = self.ed_blocks[self.editing_block_idx]
            if active.dirty and active.text.strip():
                commit_block_text(active, active.text)
                self.ed_blocks_modified = True
            self.editing_block_idx = None

        assets_dir = doc_path.parent / "assets"
        assets_dir.mkdir(parents=True, exist_ok=True)
        added = 0
        for raw_path in file_paths:
            src = Path(raw_path)
            if not src.exists() or not src.is_file():
                continue
            stem_clean = re.sub(r"[^a-zA-Z0-9_-]+", "_", src.stem).strip("_") or "image"
            ext = src.suffix.lower() or ".png"
            dest = assets_dir / f"{stem_clean}{ext}"
            counter = 2
            while dest.exists():
                dest = assets_dir / f"{stem_clean}_{counter}{ext}"
                counter += 1
            try:
                shutil.copy2(str(src), str(dest))
            except Exception as exc:
                self.show_snack(f"Could not copy {src.name}: {exc}", True)
                continue

            caption = stem_clean.replace("_", " ").capitalize()
            rel_src = f"./assets/{dest.name}"
            self.ed_blocks.append(
                DocBlock(
                    kind="image",
                    text=caption,
                    src=rel_src,
                    raw_md=f"![{caption}]({rel_src})",
                    dirty=True,
                )
            )
            self.ed_blocks_modified = True
            self.ed_dirty = True
            added += 1

        if added:
            self._persist_current_doc(silent=True)
            self.refresh()
            self._safe_update()
            self.show_snack(f"Added {added} image{'s' if added != 1 else ''}.", False)
        return added

    def _delete_block(self, idx: int) -> None:
        if 0 <= idx < len(self.ed_blocks):
            self.ed_blocks.pop(idx)
            self.ed_blocks_modified = True
            self.ed_dirty = True
            if self.editing_block_idx == idx:
                self.editing_block_idx = None
            elif self.editing_block_idx is not None and self.editing_block_idx > idx:
                self.editing_block_idx -= 1
            self._persist_current_doc(silent=True)
            self.refresh()
            self._safe_update()

    def _on_ed_primary_title_change(self, val: str) -> None:
        if self.ed_type in ("work", "extracurricular"):
            self.ed_company = val
        else:
            self.ed_title = val
        self._set_dirty_ui()

    def _on_ed_subtitle_change(self, val: str) -> None:
        if self.ed_type in ("work", "extracurricular"):
            self.ed_title = val
        elif self.ed_type == "education":
            self.ed_degree = val
        self._set_dirty_ui()

    def _mark_dirty(self, attr: str, val: str) -> None:
        setattr(self, attr, val)
        self._set_dirty_ui()

    def _cancel_autosave(self) -> None:
        timer = self._autosave_timer
        self._autosave_timer = None
        if timer is not None:
            timer.cancel()

    def _schedule_autosave(self) -> None:
        self._cancel_autosave()
        timer = threading.Timer(self._autosave_delay_sec, self._autosave_tick)
        timer.daemon = True
        self._autosave_timer = timer
        timer.start()

    def _autosave_tick(self) -> None:
        self._autosave_timer = None
        if self.ed_dirty or self._quick_draft.strip():
            self._persist_current_doc(silent=True)

    def _flush_autosave(self) -> None:
        self._cancel_autosave()
        if self.ed_dirty or self._quick_draft.strip():
            # Flush any pending quick-compose line into real blocks before leaving
            if self._quick_draft.strip():
                self._commit_quick_line(self._quick_draft)
                self._quick_draft = ""
            if self.editing_block_idx is not None and 0 <= self.editing_block_idx < len(self.ed_blocks):
                active = self.ed_blocks[self.editing_block_idx]
                if active.dirty and active.text.strip():
                    commit_block_text(active, active.text)
                    self.ed_blocks_modified = True
            self._persist_current_doc(silent=True)

    def _set_status_label(self, text: str, *, active: bool = False) -> None:
        if self.ed_status_text is not None:
            self.ed_status_text.value = text
            self.ed_status_text.color = PEACH_FG if active else TEXT_MUTED
            self.ed_status_text.weight = ft.FontWeight.W_600 if active else ft.FontWeight.NORMAL

    def _set_dirty_ui(self) -> None:
        self.ed_dirty = True
        self._set_status_label("Saving...", active=True)
        self._schedule_autosave()
        self._safe_update()

    def _build_snapshot_markdown(self, doc_title: str) -> str:
        """Builds Markdown including any in-progress quick-compose draft without disturbing focus."""
        has_quick = bool(self._quick_draft.strip())
        if not self.ed_blocks_modified and not has_quick:
            return self.ed_raw_content
        blocks_copy = list(self.ed_blocks)
        if has_quick:
            draft_text = self._quick_draft.strip()
            kind = self._quick_kind
            shortcut = detect_block_shortcut(draft_text)
            if shortcut is not None:
                kind, draft_text = shortcut
                draft_text = draft_text.strip()
            if draft_text:
                draft_blk = DocBlock(kind=kind, text="", dirty=True)
                commit_block_text(draft_blk, draft_text)
                blocks_copy.append(draft_blk)
        return serialize_md_blocks(self.ed_h1_line, blocks_copy, fallback_title=doc_title)

    def _persist_current_doc(self, *, silent: bool = True) -> bool:
        """Writes the current editor draft to disk without rebuilding the view or stealing focus."""
        self._cancel_autosave()
        doc_id = self.selected_id
        if not doc_id:
            return False
        with self._save_lock:
            doc = self.state.mem.docs.get(doc_id)
            if doc is None:
                return False
            meta: dict[str, Any] = {
                "type": self.ed_type,
                "title": self.ed_title.strip() or doc.metadata.title,
                "start_date": self.ed_start.strip() or doc.metadata.start_date,
                "end_date": self.ed_end.strip() or "Present",
            }
            if self.ed_type in ("work", "extracurricular"):
                meta["company"] = self.ed_company.strip() or getattr(doc.metadata, "company", "")
                meta["location"] = self.ed_location.strip() or getattr(doc.metadata, "location", "")
            elif self.ed_type == "education":
                meta["degree"] = self.ed_degree.strip() or getattr(doc.metadata, "degree", "")
            elif self.ed_type == "project" and self.ed_link.strip():
                meta["link"] = self.ed_link.strip()

            content_md = self._build_snapshot_markdown(meta["title"])
            try:
                self.state.mem.upsert_exp(doc_id, meta, content_md)
                desired_parent = None if self.ed_parent_id == "__top__" else self.ed_parent_id
                current_parent = self.state.mem.get_parent(doc_id)
                if (current_parent.id if current_parent else None) != desired_parent:
                    self.state.move_exp_parent(doc_id, desired_parent)
                if self.selected_id == doc_id:
                    self.ed_raw_content = content_md
                    self.ed_dirty = False
                    self._set_status_label("Saved", active=False)
                self._safe_update()
                if not silent:
                    self.show_snack("Experience saved.", False)
                return True
            except Exception as exc:
                if self.selected_id == doc_id:
                    self._set_status_label("Save failed", active=True)
                    self._safe_update()
                self.show_snack(f"Save failed: {exc}", True)
                return False

    def _save_editor(self, doc: ExpDoc) -> None:
        self._flush_autosave()
        self._load_editor_state(doc.id)
        self.refresh()
        self._safe_update()
        self._notify_changed()

    def _toggle_fullscreen(self, enabled: bool) -> None:
        if not enabled:
            self._flush_autosave()
            if self.selected_id and self.selected_id in self.state.mem.docs:
                self._load_editor_state(self.selected_id)
        self.fullscreen = enabled
        self.refresh()
        self._safe_update()
        self._notify_changed()

    def _delete_current_exp(self, doc_id: str) -> None:
        self._cancel_autosave()
        if self.state.mem.delete_exp(doc_id):
            self.selected_id = None
            self.fullscreen = False
            self.refresh()
            self._safe_update()
            self._notify_changed()
            self.show_snack("Experience deleted.", False)

    # ---- New Experience Drawer (matches Applications drawers) ----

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

        parent_label = (
            f"Adding under: {_card_heading(self.state.mem.docs[self.new_parent_id])[0]}"
            if (self.new_parent_id and self.new_parent_id in self.state.mem.docs)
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
                ft.Container(expand=True, bgcolor="#55211A14", on_click=lambda _: self._close_new_drawer()),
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

        exp_id = self.state.unique_exp_id(self.new_company.strip() or title)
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

        folder_map = {
            "work": "work",
            "education": "education",
            "personal education": "education",
            "extracurricular": "extracurriculars",
            "project": "personal",
            "course": "education",
            "team": "extracurriculars",
        }

        try:
            content_md = plain_text_to_md(title, "")
            self.state.mem.upsert_exp(
                exp_id=exp_id,
                metadata=meta,
                content=content_md,
                category_path=None if self.new_parent_id else folder_map.get(self.new_type, self.new_type),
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
