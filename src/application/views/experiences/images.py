"""Image upload, asset copying, and block deletion helpers."""

from __future__ import annotations

import logging
from pathlib import Path
import re
import shutil
from typing import Optional


from ....backend import (
    ExpDoc,
    get_exp_types,
)
from ...ui.md_blocks import (
    DocBlock,
    commit_block_text,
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


class ImagesMixin:
    def add_images_from_paths(self, file_paths: list[str]) -> int:
        """Copies selected image file(s) into the active experience's assets/ folder and appends blocks."""
        if not self.selected_id:
            return 0
        doc_path = self.state.get_experience_path(self.selected_id)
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
