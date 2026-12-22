"""Inline Markdown link suggestion popover and relative-path resolution."""

from __future__ import annotations

import logging
import os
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
    PEACH_FG,
    RADIUS_MD,
    RADIUS_SM,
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


class LinkSuggestionsMixin:
    def _relative_md_link(self, target_doc_id: str) -> str:
        """Computes a repo-style relative Markdown path from the active doc to target_doc_id."""
        if not self.selected_id:
            return f"./{target_doc_id}/main.md"
        from_path = self.state.get_experience_path(self.selected_id)
        to_path = self.state.get_experience_path(target_doc_id)
        if from_path is None or to_path is None:
            return f"./{target_doc_id}/main.md"
        rel = os.path.relpath(to_path.resolve(), from_path.parent.resolve()).replace(os.sep, "/")
        if not rel.startswith("."):
            rel = "./" + rel
        return rel

    def _matching_link_docs(self, query: str, limit: int = 6) -> list[ExpDoc]:
        q = query.strip().lower()
        candidates: list[tuple[int, str, ExpDoc]] = []
        for d in self.state.list_experiences().values():
            if d.id == self.selected_id:
                continue
            heading, sub = _card_heading(d)
            parent = self.state.get_experience_parent(d.id)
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
                parent = self.state.get_experience_parent(d.id)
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
