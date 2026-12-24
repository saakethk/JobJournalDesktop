"""Debounced autosave, persistence, fullscreen toggle, and deletion."""

from __future__ import annotations

import logging
import re
import threading
from typing import (
    Any,
    Optional,
)

import flet as ft

from ....backend import (
    ExpDoc,
    get_exp_types,
)
from ...ui.md_blocks import (
    DocBlock,
    commit_block_text,
    detect_block_shortcut,
    serialize_md_blocks,
)
from ...ui.tokens import (
    PEACH_FG,
    TEXT_MUTED,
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


class AutosaveMixin:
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
        self._autosave_gen = getattr(self, "_autosave_gen", 0) + 1
        timer = self._autosave_timer
        self._autosave_timer = None
        if timer is not None:
            timer.cancel()

    def _schedule_autosave(self) -> None:
        self._cancel_autosave()
        if hasattr(self.page, "run_task"):
            import asyncio

            gen = getattr(self, "_autosave_gen", 0) + 1
            self._autosave_gen = gen

            async def _debounced() -> None:
                await asyncio.sleep(self._autosave_delay_sec)
                if getattr(self, "_autosave_gen", 0) != gen:
                    return
                if self.ed_dirty or self._quick_draft.strip():
                    self._persist_current_doc(silent=True)

            self.page.run_task(_debounced)
            return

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
            doc = self.state.get_experience(doc_id)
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
                self.state.save_experience(doc_id, meta, content_md)
                desired_parent = None if self.ed_parent_id == "__top__" else self.ed_parent_id
                current_parent = self.state.get_experience_parent(doc_id)
                if (current_parent.id if current_parent else None) != desired_parent:
                    self.state.move_experience_parent(doc_id, desired_parent)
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

    def _toggle_fullscreen(self, enabled: bool) -> None:
        if not enabled:
            self._flush_autosave()
            if self.selected_id and self.state.get_experience(self.selected_id) is not None:
                self._load_editor_state(self.selected_id)
        self.fullscreen = enabled
        self.refresh()
        self._safe_update()
        self._notify_changed()

    def _delete_current_exp(self, doc_id: str) -> None:
        self._cancel_autosave()
        if self.state.delete_experience(doc_id):
            self.selected_id = None
            self.fullscreen = False
            self.refresh()
            self._safe_update()
            self._notify_changed()
            self.show_snack("Experience deleted.", False)
