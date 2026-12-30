"""Master-Detail Experiences Tree and Notion-style block editor."""

from __future__ import annotations

from datetime import datetime
import logging
import re
import threading
from typing import (
    Callable,
    Optional,
)

import flet as ft

from ....backend import (
    ExpDoc,
    JobJournalAPI,
    get_exp_types,
)
from ...ui.components import (
    SearchBar,
    brand_button as _brand_button,
)
from ...ui.md_blocks import (
    BlockKind,
    DocBlock,
    parse_md_blocks,
)
from ...ui.tokens import (
    BG_CARD,
    BORDER,
    SURFACE_TREE,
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

from .autosave import AutosaveMixin
from .editor import EditorMixin
from .images import ImagesMixin
from .link_suggestions import LinkSuggestionsMixin
from .new_drawer import NewDrawerMixin
from .preview import PreviewMixin
from .tree import TreeMixin


class ExperiencesView(TreeMixin, PreviewMixin, EditorMixin, LinkSuggestionsMixin, ImagesMixin, AutosaveMixin, NewDrawerMixin):
    """Master-Detail Experiences Tree: searchable grouped tree on the left, clean block editor on the right."""

    def __init__(
        self,
        page: ft.Page,
        state: JobJournalAPI,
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
        self._search_bar = SearchBar("Search experiences", on_change=self._apply_search_query)
        self._search_field = self._search_bar.field
        self._search_clear_btn = self._search_bar.clear_btn
        self._search_box = self._search_bar.control
        self._tree_container = ft.Container(width=330, bgcolor=SURFACE_TREE)
        self._tree_scroll = ft.Column(
            key="exp_tree_scroll",
            expand=True,
            spacing=2,
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[],
        )
        self._tree_scroll_wrap = ft.Container(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=8, vertical=10),
            content=self._tree_scroll,
        )
        self._editor_top_host = ft.Container()
        self._editor_scroll = ft.Column(
            key="exp_editor_scroll",
            expand=True,
            spacing=10,
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[],
        )
        self._editor_inner_host = ft.Container(expand=True, content=self._editor_scroll)
        self._editor_pane_host = ft.Container(
            expand=True,
            bgcolor=BG_CARD,
            content=ft.Column(
                expand=True,
                spacing=0,
                controls=[self._editor_top_host, self._editor_inner_host],
            ),
        )
        self._header_host = ft.Container()
        self._editor_slot = ft.Container(expand=True, content=self._editor_pane_host)
        self._normal_layout = ft.Container(
            expand=True,
            bgcolor=BG_CARD,
            content=ft.Column(
                spacing=0,
                expand=True,
                controls=[
                    self._header_host,
                    ft.Divider(height=1, color=BORDER),
                    ft.Row(
                        expand=True,
                        spacing=0,
                        vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=[
                            self._tree_container,
                            ft.Container(width=1, bgcolor=BORDER),
                            self._editor_slot,
                        ],
                    ),
                ],
            ),
        )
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
        except Exception as exc:
            logger.warning("page.update skipped: %s", exc)

    def _notify_changed(self) -> None:
        if self.on_memory_changed:
            self.on_memory_changed()

    def _default_selection(self) -> Optional[ExpDoc]:
        tops = self.state.list_top_level_experiences()
        if not tops:
            return None
        work = [d for d in tops if d.metadata.type == "work"]
        return work[0] if work else tops[0]

    def _load_editor_state(self, doc_id: str) -> None:
        doc = self.state.get_experience(doc_id)
        if not doc:
            return
        self.selected_id = doc_id
        parent = self.state.get_experience_parent(doc_id)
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

    def refresh(self) -> None:
        docs = self.state.list_experiences()
        if self.selected_id is None or self.selected_id not in docs:
            default_doc = self._default_selection()
            if default_doc is not None:
                self._load_editor_state(default_doc.id)
            else:
                self.selected_id = None

        if self.fullscreen and self.selected_id and self.selected_id in docs:
            self.root.content = self._build_editor_pane(docs[self.selected_id])
            return

        self._search_bar.sync(self.search_query)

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
            self._build_editor_pane(docs[self.selected_id])
            if self.selected_id and self.selected_id in docs
            else self._build_empty_editor()
        )

        self._header_host.content = header
        self._editor_slot.content = editor_pane
        if self.root.content is not self._normal_layout:
            self.root.content = self._normal_layout

    def get_overlays(self) -> list[ft.Control]:
        """Returns full-window overlays (new experience drawer) to render above the sidebar."""
        if self.show_new_drawer:
            return [self._wrap_new_drawer()]
        return []

__all__ = ["ExperiencesView"]
