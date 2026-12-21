"""Experiences Tree (Page 3) and Journal Editor (Page 7) integrated with src.memory.Memory."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable, Optional

import flet as ft

from ...memory.models import ExpDoc, get_exp_types
from ..state import AppState, fmt_display_date
from ..theme import (
    ACCENT,
    ACCENT_DARK,
    BG_CANVAS,
    BG_CARD,
    BG_SUBTLE,
    BG_TINT,
    BORDER,
    CARD_SHADOW,
    DANGER,
    RADIUS_MD,
    RADIUS_PILL,
    RADIUS_SM,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    outline_button,
    pill_badge,
    primary_button,
    soft_button,
    styled_textfield,
)

PARENT_CARD_W = 220
CHILD_CARD_W = 190  # even number for exact half-bar connector math
CHILD_GAP = 14
CONNECTOR_STROKE = 2
MAX_TREE_BRANCHES = 4

CATEGORY_TABS = [
    ("All", "all"),
    ("Work", "work"),
    ("Extracurriculars", "extracurricular"),
    ("Education", "education"),
    ("Projects", "project"),
]


def _word_count(text: str) -> int:
    return len((text or "").split())


def _card_heading(doc: ExpDoc) -> tuple[str, str]:
    meta = doc.metadata
    company = getattr(meta, "company", None)
    if company:
        return company, meta.title
    degree = getattr(meta, "degree", None)
    if degree:
        return meta.title, degree
    return meta.title, meta.type.capitalize()


def _child_noun(children: list[ExpDoc]) -> str:
    if not children:
        return "project"
    types = {c.metadata.type for c in children}
    if types == {"course"}:
        return "course" if len(children) == 1 else "courses"
    if types == {"team"}:
        return "team" if len(children) == 1 else "teams"
    return "item" if len(children) == 1 else "items"


def _section_key_for_doc(doc: ExpDoc) -> str:
    t = doc.metadata.type
    if t == "work":
        return "work"
    if t in ("extracurricular", "team"):
        return "extracurricular"
    if t in ("education", "personal education", "course"):
        return "education"
    return "project"


class ExperiencesView:
    """Renders the Experiences tree view grouped by category and full-page Journal Editor."""

    def __init__(
        self,
        page: ft.Page,
        state: AppState,
        show_snack: Callable[..., None],
        on_memory_changed: Optional[Callable[[], None]] = None,
    ):
        self.page = page
        self.state = state
        self.show_snack = show_snack
        self.on_memory_changed = on_memory_changed

        self.filter_key: str = "all"
        self.editing_id: Optional[str] = None
        self.editor_preview: bool = False
        self.show_new_drawer: bool = False
        self.new_parent_id: Optional[str] = None

        # Editor state
        self.ed_title: str = ""
        self.ed_company: str = ""
        self.ed_location: str = ""
        self.ed_degree: str = ""
        self.ed_link: str = ""
        self.ed_type: str = "work"
        self.ed_start: str = ""
        self.ed_end: str = ""
        self.ed_parent_id: str = "__top__"
        self.ed_content: str = ""
        self.ed_dirty: bool = False
        self.ed_status_text: Optional[ft.Text] = None
        self.ed_wc_text: Optional[ft.Text] = None
        self.ed_content_field: Optional[ft.TextField] = None

        # New experience draft state
        self.new_type: str = "project"
        self.new_title: str = ""
        self.new_company: str = ""
        self.new_location: str = ""
        self.new_degree: str = ""
        self.new_link: str = ""
        self.new_start: str = datetime.today().strftime("%Y-%m-%d")
        self.new_end: str = "Present"
        self.new_content: str = ""

        self.root = ft.Container(expand=True, bgcolor=BG_CANVAS)
        self.refresh()

    def build(self) -> ft.Control:
        self.refresh()
        return self.root

    def _safe_update(self) -> None:
        try:
            self.page.update()
        except Exception:
            pass

    def _notify_changed(self) -> None:
        if self.on_memory_changed:
            self.on_memory_changed()

    def refresh(self) -> None:
        if self.editing_id is not None and self.editing_id in self.state.mem.docs:
            self.root.content = self._build_editor(self.state.mem.docs[self.editing_id])
            return

        self.editing_id = None
        top_docs = self.state.top_level_docs()
        total_docs = len(self.state.mem.docs)

        header = ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Column(
                    spacing=2,
                    controls=[
                        ft.Text("Experiences", size=28, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                        ft.Text(
                            f"{len(top_docs)} top-level · {total_docs} total entries",
                            size=13.5,
                            color=TEXT_MUTED,
                        ),
                    ],
                ),
                primary_button("+ Log an experience", on_click=lambda _: self._open_new_drawer(None)),
            ],
        )

        # Category filter chips
        filter_row = ft.Row(
            spacing=8,
            controls=[
                ft.Container(
                    bgcolor=TEXT_PRIMARY if self.filter_key == key else BG_CARD,
                    border=ft.Border.all(1, TEXT_PRIMARY if self.filter_key == key else BORDER),
                    border_radius=RADIUS_PILL,
                    padding=ft.Padding.symmetric(horizontal=14, vertical=6),
                    on_click=lambda _, k=key: self._set_filter(k),
                    content=ft.Text(
                        label,
                        size=12.5,
                        weight=ft.FontWeight.W_600,
                        color="#FFFFFF" if self.filter_key == key else TEXT_SECONDARY,
                    ),
                )
                for label, key in CATEGORY_TABS
            ],
        )

        grouped: dict[str, list[ExpDoc]] = {
            "work": [],
            "extracurricular": [],
            "education": [],
            "project": [],
        }
        for doc in top_docs:
            grouped[_section_key_for_doc(doc)].append(doc)

        section_defs = [
            ("Work & Research", "work"),
            ("Extracurriculars", "extracurricular"),
            ("Education", "education"),
            ("Projects & Hackathons", "project"),
        ]

        sections: list[ft.Control] = []
        for title, key in section_defs:
            if self.filter_key not in ("all", key):
                continue
            docs = grouped[key]
            if not docs:
                continue
            sections.append(self._build_category_section(title, docs, key == "project"))

        if not sections:
            sections.append(
                ft.Container(
                    padding=ft.Padding.symmetric(vertical=40),
                    content=ft.Text(
                        "No experiences in this section yet. Click '+ Log an experience' to add one.",
                        color=TEXT_MUTED,
                        size=13.5,
                    ),
                )
            )

        main_content = ft.Container(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=32, vertical=26),
            content=ft.Column(
                expand=True,
                spacing=20,
                scroll=ft.ScrollMode.AUTO,
                controls=[
                    header,
                    filter_row,
                    *sections,
                    ft.Container(
                        padding=ft.Padding.only(top=8, bottom=16),
                        content=ft.Text(
                            "Select any card to open it and write about it in your own words.",
                            size=13,
                            color=TEXT_MUTED,
                        ),
                    ),
                ],
            ),
        )

        self.root.content = main_content

    def get_overlays(self) -> list[ft.Control]:
        """Returns full-window overlays (new experience drawer) to render above the sidebar."""
        if self.editing_id is None and self.show_new_drawer:
            return [self._wrap_new_drawer()]
        return []

    def _set_filter(self, key: str) -> None:
        self.filter_key = key
        self.refresh()
        self._safe_update()

    def _build_category_section(self, title: str, docs: list[ExpDoc], is_grid: bool) -> ft.Control:
        heading = ft.Row(
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Text(title, size=15, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                pill_badge(str(len(docs)), bgcolor=BG_SUBTLE, color=TEXT_SECONDARY, size=11),
            ],
        )

        # Standalone cards (no children) pack cleanly side-by-side; trees stack left-aligned for crisp connectors
        if is_grid:
            body: ft.Control = ft.Row(
                wrap=True,
                spacing=16,
                run_spacing=16,
                vertical_alignment=ft.CrossAxisAlignment.START,
                controls=[self._build_tree_group(doc) for doc in docs],
            )
        else:
            with_kids = [d for d in docs if self.state.mem.get_children(d.id)]
            without_kids = [d for d in docs if not self.state.mem.get_children(d.id)]
            items: list[ft.Control] = [self._build_tree_group(d) for d in with_kids]
            if without_kids:
                items.append(
                    ft.Row(
                        wrap=True,
                        spacing=16,
                        run_spacing=16,
                        controls=[self._build_exp_card(d, children=[], is_parent=True) for d in without_kids],
                    )
                )
            body = ft.Column(
                spacing=24,
                horizontal_alignment=ft.CrossAxisAlignment.START,
                controls=items,
            )

        return ft.Column(
            spacing=12,
            horizontal_alignment=ft.CrossAxisAlignment.START,
            controls=[
                heading,
                ft.Container(height=1, bgcolor=BORDER),
                body,
                ft.Container(height=6),
            ],
        )

    def _build_tree_group(self, parent: ExpDoc) -> ft.Control:
        children = self.state.mem.get_children(parent.id)
        parent_card = self._build_exp_card(parent, children=children, is_parent=True)

        if not children:
            return parent_card

        visible = children[:MAX_TREE_BRANCHES]
        overflow = children[MAX_TREE_BRANCHES:]
        n = len(visible)

        if n == 1:
            tree: ft.Control = ft.Column(
                spacing=0,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    parent_card,
                    ft.Container(width=CONNECTOR_STROKE, height=28, bgcolor=ACCENT),
                    self._build_exp_card(visible[0], children=[], is_parent=False),
                ],
            )
        else:
            half_w = (CHILD_CARD_W - CONNECTOR_STROKE) // 2
            row_controls: list[ft.Control] = []

            for i, child in enumerate(visible):
                if i > 0:
                    row_controls.append(
                        ft.Column(
                            spacing=0,
                            controls=[ft.Container(width=CHILD_GAP, height=CONNECTOR_STROKE, bgcolor=ACCENT)],
                        )
                    )

                top_bar = ft.Row(
                    spacing=0,
                    width=CHILD_CARD_W,
                    controls=[
                        ft.Container(width=half_w, height=CONNECTOR_STROKE, bgcolor=ACCENT if i > 0 else "transparent"),
                        ft.Container(width=CONNECTOR_STROKE, height=CONNECTOR_STROKE, bgcolor=ACCENT),
                        ft.Container(width=half_w, height=CONNECTOR_STROKE, bgcolor=ACCENT if i < n - 1 else "transparent"),
                    ],
                )

                row_controls.append(
                    ft.Column(
                        spacing=0,
                        width=CHILD_CARD_W,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            top_bar,
                            ft.Container(width=CONNECTOR_STROKE, height=14, bgcolor=ACCENT),
                            self._build_exp_card(child, children=[], is_parent=False),
                        ],
                    )
                )

            tree = ft.Column(
                spacing=0,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    parent_card,
                    ft.Container(width=CONNECTOR_STROKE, height=16, bgcolor=ACCENT),
                    ft.Row(
                        spacing=0,
                        tight=True,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                        controls=row_controls,
                    ),
                ],
            )

        if not overflow:
            return tree

        # Render any additional children (e.g., 5 more UF courses) as clickable pill cards right underneath
        extra_row = ft.Container(
            width=n * CHILD_CARD_W + (n - 1) * CHILD_GAP,
            padding=ft.Padding.only(top=10),
            content=ft.Row(
                wrap=True,
                spacing=8,
                run_spacing=8,
                alignment=ft.MainAxisAlignment.CENTER,
                controls=[
                    ft.Container(
                        bgcolor=BG_CARD,
                        border=ft.Border.all(1, BORDER),
                        border_radius=RADIUS_PILL,
                        padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                        on_click=lambda _, cid=c.id: self._open_editor(cid),
                        content=ft.Text(
                            c.metadata.title,
                            size=12,
                            color=TEXT_SECONDARY,
                            weight=ft.FontWeight.W_500,
                        ),
                    )
                    for c in overflow
                ],
            ),
        )

        return ft.Column(
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[tree, extra_row],
        )

    def _build_exp_card(self, doc: ExpDoc, children: list[ExpDoc], is_parent: bool) -> ft.Container:
        heading, sub = _card_heading(doc)
        date_str = f"{fmt_display_date(doc.metadata.start_date)} – {fmt_display_date(doc.metadata.end_date or 'Present')}"
        words = _word_count(doc.content)
        count = len(children)
        badge_text = (
            f"{words} words · {count} {_child_noun(children)}"
            if is_parent and count > 0
            else f"{words} words"
        )

        controls: list[ft.Control] = [
            ft.Text(
                heading,
                size=14.5,
                weight=ft.FontWeight.BOLD,
                color=TEXT_PRIMARY,
                max_lines=2,
                overflow=ft.TextOverflow.ELLIPSIS,
            ),
            ft.Text(
                sub,
                size=12.5,
                color=TEXT_SECONDARY,
                max_lines=1,
                overflow=ft.TextOverflow.ELLIPSIS,
            ),
            ft.Text(date_str, size=11.5, color=TEXT_MUTED),
            ft.Container(height=2),
            pill_badge(badge_text, size=11),
        ]

        if is_parent:
            controls.append(
                ft.Container(
                    padding=ft.Padding.only(top=4),
                    on_click=lambda _, pid=doc.id: self._open_new_drawer(pid),
                    content=ft.Text("+ Add project", size=12, weight=ft.FontWeight.W_600, color=ACCENT_DARK),
                )
            )

        return ft.Container(
            width=PARENT_CARD_W if is_parent else CHILD_CARD_W,
            bgcolor=BG_CARD,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_MD,
            padding=15,
            shadow=CARD_SHADOW,
            on_click=lambda _, did=doc.id: self._open_editor(did),
            content=ft.Column(spacing=4, controls=controls),
        )

    # ---- Experience Editor (Page 7) ----

    def _open_editor(self, doc_id: str) -> None:
        doc = self.state.mem.docs.get(doc_id)
        if not doc:
            return
        self.editing_id = doc_id
        self.editor_preview = False
        self.show_new_drawer = False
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
        self.ed_content = doc.content
        self.ed_dirty = False
        self.refresh()
        self._safe_update()

    def _build_editor(self, doc: ExpDoc) -> ft.Control:
        children = self.state.mem.get_children(doc.id)

        self.ed_status_text = ft.Text(
            "Unsaved changes" if self.ed_dirty else "Saved",
            size=12.5,
            color=ACCENT_DARK if self.ed_dirty else TEXT_MUTED,
            weight=ft.FontWeight.W_500 if self.ed_dirty else ft.FontWeight.NORMAL,
        )
        self.ed_wc_text = ft.Text(f"{_word_count(self.ed_content)} words", size=12, color=TEXT_MUTED)

        top_bar = ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Row(
                    spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.TextButton(
                            "← Experiences",
                            style=ft.ButtonStyle(color=ACCENT_DARK),
                            on_click=lambda _: self._close_editor(),
                        ),
                        self.ed_status_text,
                        ft.Text("·", size=12, color=BORDER),
                        self.ed_wc_text,
                    ],
                ),
                ft.Row(
                    spacing=10,
                    controls=[
                        outline_button(
                            "Write" if self.editor_preview else "Preview",
                            icon=ft.Icons.EDIT_OUTLINED if self.editor_preview else ft.Icons.VISIBILITY_OUTLINED,
                            on_click=lambda _: self._toggle_editor_preview(),
                        ),
                        ft.TextButton(
                            "Delete",
                            style=ft.ButtonStyle(color=DANGER),
                            on_click=lambda _: self._delete_current_exp(doc.id),
                        ),
                        primary_button("Save changes", on_click=lambda _: self._save_editor(doc)),
                    ],
                ),
            ],
        )

        # Build parent dropdown options (exclude self and descendants)
        descendants: set[str] = {doc.id}
        stack = [doc.id]
        while stack:
            cur = stack.pop()
            for ch in self.state.mem.get_children(cur):
                if ch.id not in descendants:
                    descendants.add(ch.id)
                    stack.append(ch.id)

        parent_options = [ft.dropdown.Option("__top__", "Nothing (top level)")]
        for d in sorted(self.state.mem.docs.values(), key=lambda x: _card_heading(x)[0].lower()):
            if d.id not in descendants:
                parent_options.append(ft.dropdown.Option(d.id, _card_heading(d)[0]))

        parent_dd = ft.Dropdown(
            value=self.ed_parent_id,
            options=parent_options,
            width=230,
            text_size=13,
            bgcolor=BG_CARD,
            border_color=BORDER,
            focused_border_color=ACCENT,
            border_radius=RADIUS_SM,
            content_padding=ft.Padding.symmetric(horizontal=10, vertical=6),
            on_select=lambda e: self._mark_dirty("ed_parent_id", e.control.value or "__top__"),
        )

        heading, sub = _card_heading(doc)
        title_input = ft.TextField(
            value=self.ed_company if self.ed_type in ("work", "extracurricular") else self.ed_title,
            border=ft.InputBorder.NONE,
            text_style=ft.TextStyle(size=30, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
            content_padding=0,
            on_change=lambda e: self._on_ed_primary_title_change(e.control.value or ""),
        )
        sub_input = ft.TextField(
            value=self.ed_title if self.ed_type in ("work", "extracurricular") else (self.ed_degree if self.ed_type == "education" else sub),
            border=ft.InputBorder.NONE,
            text_style=ft.TextStyle(size=15, color=TEXT_MUTED),
            content_padding=0,
            on_change=lambda e: self._on_ed_subtitle_change(e.control.value or ""),
        )

        extra_meta: list[ft.Control] = []
        if self.ed_type in ("work", "extracurricular"):
            extra_meta.append(
                ft.Column(
                    spacing=2,
                    controls=[
                        ft.Text("Location", size=11.5, color=TEXT_MUTED),
                        ft.TextField(
                            value=self.ed_location,
                            width=150,
                            border=ft.InputBorder.NONE,
                            text_style=ft.TextStyle(size=13.5, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                            content_padding=0,
                            on_change=lambda e: self._mark_dirty("ed_location", e.control.value or ""),
                        ),
                    ],
                )
            )
        elif self.ed_type == "project":
            extra_meta.append(
                ft.Column(
                    spacing=2,
                    controls=[
                        ft.Text("Link", size=11.5, color=TEXT_MUTED),
                        ft.TextField(
                            value=self.ed_link,
                            width=180,
                            hint_text="https://...",
                            border=ft.InputBorder.NONE,
                            text_style=ft.TextStyle(size=13, color=TEXT_PRIMARY),
                            content_padding=0,
                            on_change=lambda e: self._mark_dirty("ed_link", e.control.value or ""),
                        ),
                    ],
                )
            )

        meta_bar = ft.Container(
            border=ft.Border.only(top=ft.BorderSide(1, BORDER), bottom=ft.BorderSide(1, BORDER)),
            padding=ft.Padding.symmetric(vertical=12),
            content=ft.Row(
                wrap=True,
                spacing=28,
                run_spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Column(
                        spacing=2,
                        controls=[
                            ft.Text("Start", size=11.5, color=TEXT_MUTED),
                            ft.TextField(
                                value=self.ed_start,
                                width=115,
                                border=ft.InputBorder.NONE,
                                text_style=ft.TextStyle(size=13.5, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                                content_padding=0,
                                on_change=lambda e: self._mark_dirty("ed_start", e.control.value or ""),
                            ),
                        ],
                    ),
                    ft.Column(
                        spacing=2,
                        controls=[
                            ft.Text("End", size=11.5, color=TEXT_MUTED),
                            ft.TextField(
                                value=self.ed_end,
                                width=115,
                                border=ft.InputBorder.NONE,
                                text_style=ft.TextStyle(size=13.5, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                                content_padding=0,
                                on_change=lambda e: self._mark_dirty("ed_end", e.control.value or ""),
                            ),
                        ],
                    ),
                    ft.Column(
                        spacing=2,
                        controls=[
                            ft.Text("Belongs to", size=11.5, color=TEXT_MUTED),
                            parent_dd,
                        ],
                    ),
                    *extra_meta,
                ],
            ),
        )

        def _fmt_btn(label: str, snippet: str, tooltip: str) -> ft.Container:
            return ft.Container(
                width=36,
                height=36,
                bgcolor=BG_CARD,
                border=ft.Border.all(1, BORDER),
                border_radius=RADIUS_SM,
                alignment=ft.Alignment(0, 0),
                tooltip=tooltip,
                on_click=lambda _, s=snippet: self._insert_markdown(s),
                content=ft.Text(label, size=13, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
            )

        toolbar = ft.Row(
            spacing=8,
            controls=[
                _fmt_btn("H", "\n## ", "Heading"),
                _fmt_btn("B", "**bold text**", "Bold"),
                _fmt_btn("I", "*italic text*", "Italic"),
                _fmt_btn("“", "\n> ", "Blockquote"),
                _fmt_btn("•", "\n- ", "Bullet item"),
            ],
        )

        if self.editor_preview:
            editor_area: ft.Control = ft.Container(
                bgcolor=BG_CARD,
                border=ft.Border.all(1, BORDER),
                border_radius=RADIUS_MD,
                padding=24,
                content=ft.Markdown(
                    value=self.ed_content or "*Nothing written yet.*",
                    selectable=True,
                    extension_set=ft.MarkdownExtensionSet.GITHUB_WEB,
                ),
            )
        else:
            self.ed_content_field = ft.TextField(
                value=self.ed_content,
                multiline=True,
                min_lines=14,
                max_lines=28,
                hint_text="Write about what you built, what was hard, and what mattered...",
                border=ft.InputBorder.NONE,
                bgcolor="transparent",
                text_style=ft.TextStyle(size=15, color=TEXT_PRIMARY, height=1.58),
                on_change=lambda e: self._mark_dirty("ed_content", e.control.value or ""),
            )
            editor_area = self.ed_content_field

        left_editor = ft.Column(
            expand=True,
            spacing=14,
            scroll=ft.ScrollMode.AUTO,
            controls=[
                pill_badge(self.ed_type.capitalize(), size=11),
                title_input,
                sub_input,
                meta_bar,
                toolbar if not self.editor_preview else ft.Container(),
                editor_area,
            ],
        )

        child_items = [
            ft.Container(
                bgcolor=BG_CANVAS,
                border=ft.Border.all(1, BORDER),
                border_radius=RADIUS_SM,
                padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                on_click=lambda _, cid=c.id: self._open_editor(cid),
                content=ft.Column(
                    spacing=2,
                    controls=[
                        ft.Text(c.metadata.title, size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                        ft.Text(f"{_word_count(c.content)} words", size=11, color=TEXT_MUTED),
                    ],
                ),
            )
            for c in children
        ]
        if not child_items:
            child_items.append(ft.Text("No nested projects yet.", size=12.5, color=TEXT_MUTED))

        right_panel = ft.Container(
            width=265,
            bgcolor=BG_CARD,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_MD,
            padding=16,
            shadow=CARD_SHADOW,
            content=ft.Column(
                spacing=10,
                tight=True,
                controls=[
                    ft.Text("Projects in this role", size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    *child_items,
                    soft_button("+ Add project", expand=True, on_click=lambda _: self._open_new_drawer(doc.id)),
                ],
            ),
        )

        return ft.Container(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=40, vertical=24),
            content=ft.Column(
                expand=True,
                spacing=18,
                controls=[
                    top_bar,
                    ft.Row(
                        expand=True,
                        spacing=36,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                        controls=[left_editor, right_panel],
                    ),
                ],
            ),
        )

    def _toggle_editor_preview(self) -> None:
        self.editor_preview = not self.editor_preview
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

    def _set_dirty_ui(self) -> None:
        self.ed_dirty = True
        if self.ed_status_text is not None:
            self.ed_status_text.value = "Unsaved changes"
            self.ed_status_text.color = ACCENT_DARK
            self.ed_status_text.weight = ft.FontWeight.W_500
        if self.ed_wc_text is not None:
            self.ed_wc_text.value = f"{_word_count(self.ed_content)} words"
        self._safe_update()

    def _insert_markdown(self, snippet: str) -> None:
        self.ed_content = (self.ed_content or "") + snippet
        if self.ed_content_field is not None:
            self.ed_content_field.value = self.ed_content
        self._set_dirty_ui()

    def _save_editor(self, doc: ExpDoc) -> None:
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

        try:
            self.state.mem.upsert_exp(doc.id, meta, self.ed_content)
            desired_parent = None if self.ed_parent_id == "__top__" else self.ed_parent_id
            current_parent = self.state.mem.get_parent(doc.id)
            if (current_parent.id if current_parent else None) != desired_parent:
                self.state.move_exp_parent(doc.id, desired_parent)
            self.ed_dirty = False
            self.refresh()
            self._safe_update()
            self._notify_changed()
            self.show_snack("Experience saved.", False)
        except Exception as exc:
            self.show_snack(f"Save failed: {exc}", True)

    def _delete_current_exp(self, doc_id: str) -> None:
        if self.state.mem.delete_exp(doc_id):
            self.editing_id = None
            self.refresh()
            self._safe_update()
            self._notify_changed()
            self.show_snack("Experience deleted.", False)

    def _close_editor(self) -> None:
        self.editing_id = None
        self.refresh()
        self._safe_update()

    # ---- New Experience Drawer ----

    def _open_new_drawer(self, parent_id: Optional[str]) -> None:
        self.editing_id = None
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
        self.new_content = ""
        self._notify_changed()

    def _wrap_new_drawer(self) -> ft.Control:
        type_dd = ft.Dropdown(
            value=self.new_type,
            options=[ft.dropdown.Option(t) for t in get_exp_types()],
            bgcolor=BG_CARD,
            border_color=BORDER,
            focused_border_color=ACCENT,
            border_radius=RADIUS_SM,
            on_select=lambda e: self._set_new_type(e.control.value or "project"),
        )

        extra_fields: list[ft.Control] = []
        if self.new_type in ("work", "extracurricular"):
            extra_fields.extend([
                styled_textfield(label="Company / Organization", value=self.new_company, on_change=lambda e: setattr(self, "new_company", e.control.value or "")),
                styled_textfield(label="Location", value=self.new_location, on_change=lambda e: setattr(self, "new_location", e.control.value or "")),
            ])
        elif self.new_type == "education":
            extra_fields.append(
                styled_textfield(label="Degree", value=self.new_degree, on_change=lambda e: setattr(self, "new_degree", e.control.value or ""))
            )
        elif self.new_type == "project":
            extra_fields.append(
                styled_textfield(label="Link (optional)", value=self.new_link, hint_text="https://...", on_change=lambda e: setattr(self, "new_link", e.control.value or ""))
            )

        parent_label = (
            f"Adding under: {_card_heading(self.state.mem.docs[self.new_parent_id])[0]}"
            if (self.new_parent_id and self.new_parent_id in self.state.mem.docs)
            else "Top-level experience"
        )

        panel = ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            spacing=12,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    controls=[
                        ft.Text("Log an experience", size=20, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                        outline_button("Close", on_click=lambda _: self._close_new_drawer()),
                    ],
                ),
                ft.Text(parent_label, size=12, color=TEXT_MUTED),
                type_dd,
                styled_textfield(label="Title / Role", value=self.new_title, on_change=lambda e: setattr(self, "new_title", e.control.value or "")),
                *extra_fields,
                ft.Row(
                    spacing=10,
                    controls=[
                        styled_textfield(label="Start date (YYYY-MM-DD)", value=self.new_start, expand=True, on_change=lambda e: setattr(self, "new_start", e.control.value or "")),
                        styled_textfield(label="End date", value=self.new_end, expand=True, on_change=lambda e: setattr(self, "new_end", e.control.value or "")),
                    ],
                ),
                styled_textfield(
                    label="Write about it in your own words (Markdown)",
                    value=self.new_content,
                    multiline=True,
                    min_lines=6,
                    max_lines=10,
                    on_change=lambda e: setattr(self, "new_content", e.control.value or ""),
                ),
                ft.Row(controls=[primary_button("Save experience", expand=True, on_click=lambda _: self._save_new_exp())]),
            ],
        )

        return ft.Row(
            expand=True,
            spacing=0,
            controls=[
                ft.Container(expand=True, bgcolor="#55211A14", on_click=lambda _: self._close_new_drawer()),
                ft.Container(
                    width=450,
                    bgcolor=BG_CARD,
                    border=ft.Border.only(left=ft.BorderSide(1, BORDER)),
                    padding=26,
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
            self.state.mem.upsert_exp(
                exp_id=exp_id,
                metadata=meta,
                content=self.new_content.strip() or f"# {title}\n",
                category_path=None if self.new_parent_id else folder_map.get(self.new_type, self.new_type),
                parent_id=self.new_parent_id,
            )
            self.show_new_drawer = False
            self.refresh()
            self._safe_update()
            self._notify_changed()
            self.show_snack(f"Added {title}.", False)
        except Exception as exc:
            self.show_snack(f"Could not save experience: {exc}", True)
