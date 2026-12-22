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


class EditorMixin:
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
            doc_path = self.state.get_experience_path(doc.id)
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

        # Continue the current list item type on Enter.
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
