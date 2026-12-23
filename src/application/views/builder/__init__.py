"""Document Builder view: AI tailoring chat and directly editable resume/cover letter paper."""

from __future__ import annotations

import copy
from typing import Any, Callable, Literal, Optional

import flet as ft

from ....backend import (
    ApplicationRecord,
    JobJournalAPI,
    format_display_link,
    normalize_cover_letter_paras,
)
from ...ui.components import primary_button
from ...ui.tokens import (
    ACCENT,
    ACCENT_DARK,
    BG_CANVAS,
    BG_CARD,
    BORDER,
    PAPER_SHADOW,
    RADIUS_MD,
    RADIUS_PILL,
    RADIUS_SM,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)

FOCUS_TINT = "#FFF8EE"

from .chat_panel import ChatPanelMixin
from .cover_letter_paper import CoverLetterPaperMixin
from .resume_paper import ResumePaperMixin


class DocumentBuilderView(ChatPanelMixin, ResumePaperMixin, CoverLetterPaperMixin):
    """Full-screen Document Builder with left tailoring chat and directly editable right paper."""

    def __init__(
        self,
        page: ft.Page,
        state: JobJournalAPI,
        app: ApplicationRecord,
        initial_mode: Literal["resume", "cover_letter"],
        on_back: Callable[[], None],
        show_snack: Callable[..., None],
        safe_update: Callable[[], None],
        on_require_ai: Optional[Callable[[], None]] = None,
        on_export_doc: Optional[Callable[[ApplicationRecord, Literal["resume", "cover_letter"], Literal["pdf", "docx"]], None]] = None,
    ):
        self.page = page
        self.state = state
        self.app = app
        self.mode: Literal["resume", "cover_letter"] = initial_mode
        self.on_back = on_back
        self.show_snack = show_snack
        self.safe_update = safe_update
        self.on_require_ai = on_require_ai
        self.on_export_doc = on_export_doc

        self.undo_stack: list[tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]] = []
        self.redo_stack: list[tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]] = []
        self.chat_input_text: str = ""
        self.busy_message: Optional[str] = None
        self._dirty_snapshot_taken: bool = False

        if self.app.cover_letter:
            self._normalize_cl_in_place()

        changed_hist = False
        for msg in self.app.chat_history:
            txt = msg.get("text", "")
            if "toggle Edit" in txt:
                msg["text"] = txt.replace(
                    "You can also toggle Edit to tweak text directly.",
                    "Click any line on the page to edit it directly.",
                )
                changed_hist = True
        if changed_hist:
            self.state.update_application(self.app)

        if not self.app.chat_history:
            doc_name = "resume" if initial_mode == "resume" else "cover letter"
            self.app.chat_history = [
                {
                    "role": "assistant",
                    "text": (
                        f"Here is your {doc_name} for {self.app.company or 'this role'}. "
                        "Click any text on the page to edit it directly, or ask me to reorder sections, "
                        "lead with an experience, add/remove skills, or shorten it."
                    ),
                }
            ]
            self.state.update_application(self.app)

        self.root = ft.Container(expand=True, bgcolor=BG_CANVAS)
        self.refresh()

    def build(self) -> ft.Control:
        self.refresh()
        return self.root

    def _normalize_cl_in_place(self) -> None:
        if not self.app.cover_letter:
            return
        name = self.app.cover_letter.get("header", {}).get("name", "")
        raw_paras = list(self.app.cover_letter.get("paras", []))
        cleaned = normalize_cover_letter_paras(raw_paras, name)
        if cleaned != raw_paras:
            self.app.cover_letter["paras"] = cleaned
            self.state.update_application(self.app)

    def _snapshot(self) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]:
        return copy.deepcopy(self.app.resume), copy.deepcopy(self.app.cover_letter)

    def _push_undo(self) -> None:
        self.undo_stack.append(self._snapshot())
        self.redo_stack.clear()

    def _on_field_focus(self, _) -> None:
        self._dirty_snapshot_taken = False

    def _mark_edit_undo(self) -> None:
        if not self._dirty_snapshot_taken:
            self._push_undo()
            self._dirty_snapshot_taken = True

    def _undo(self) -> None:
        if not self.undo_stack:
            return
        self.redo_stack.append(self._snapshot())
        res, cl = self.undo_stack.pop()
        self.app.resume = res
        self.app.cover_letter = cl
        self.state.update_application(self.app)
        self.refresh()
        self.safe_update()

    def _redo(self) -> None:
        if not self.redo_stack:
            return
        self.undo_stack.append(self._snapshot())
        res, cl = self.redo_stack.pop()
        self.app.resume = res
        self.app.cover_letter = cl
        self.state.update_application(self.app)
        self.refresh()
        self.safe_update()

    def _set_busy(self, msg: Optional[str]) -> None:
        self.busy_message = msg
        self.refresh()
        self.safe_update()

    def _inline_field(
        self,
        value: str,
        on_change: Callable[[str], None],
        *,
        size: float = 12.5,
        weight: ft.FontWeight = ft.FontWeight.NORMAL,
        color: str = TEXT_PRIMARY,
        height: float = 1.42,
        multiline: bool = True,
        hint_text: str = "",
        expand: bool = False,
        bgcolor: Optional[str] = None,
        pad_x: float = 4,
        text_align: ft.TextAlign = ft.TextAlign.LEFT,
    ) -> ft.TextField:
        is_flush = pad_x == 0 and bgcolor is None
        return ft.TextField(
            value=value,
            hint_text=hint_text,
            multiline=multiline,
            min_lines=1,
            max_lines=20 if multiline else 1,
            dense=True,
            filled=False if is_flush else None,
            border=ft.InputBorder.NONE,
            bgcolor=None if is_flush else bgcolor,
            focused_bgcolor=None if is_flush else FOCUS_TINT,
            border_radius=None if is_flush else 4,
            content_padding=0 if is_flush else ft.Padding.symmetric(horizontal=pad_x, vertical=0),
            text_vertical_align=ft.VerticalAlignment.START,
            text_align=text_align,
            text_style=ft.TextStyle(
                size=size,
                weight=weight,
                color=color,
                height=height,
            ),
            hint_style=ft.TextStyle(size=size, color=TEXT_MUTED, height=height),
            expand=expand,
            on_focus=self._on_field_focus,
            on_change=lambda e: (self._mark_edit_undo(), on_change(e.control.value or "")),
        )

    def _links_text(self, links: dict[str, Any]) -> ft.Control:
        items = [format_display_link(str(v)) for v in links.values() if v]
        if not items:
            return ft.Container()
        return ft.Text(
            "  |  ".join(items),
            size=11.5,
            color=TEXT_SECONDARY,
            text_align=ft.TextAlign.CENTER,
        )

    def refresh(self) -> None:
        top_bar = self._build_top_bar()
        chat_panel = self._build_chat_panel()
        paper_panel = self._build_paper_panel()

        body = ft.Row(
            expand=True,
            spacing=28,
            vertical_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[chat_panel, paper_panel],
        )

        self.root.content = ft.Container(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=28, vertical=20),
            content=ft.Column(
                expand=True,
                spacing=18,
                controls=[top_bar, body],
            ),
        )

    def _build_top_bar(self) -> ft.Control:
        left_group = ft.Row(
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.TextButton(
                    "← Applications",
                    style=ft.ButtonStyle(color=ACCENT_DARK),
                    on_click=lambda _: self.on_back(),
                ),
                ft.Container(width=1, height=18, bgcolor=BORDER),
                ft.Text(
                    f"{self.app.company} · {self.app.role}",
                    size=13,
                    weight=ft.FontWeight.W_500,
                    color=TEXT_SECONDARY,
                    expand=True,
                    max_lines=1,
                    overflow=ft.TextOverflow.ELLIPSIS,
                ),
            ],
        )

        def _tab(label: str, key: Literal["resume", "cover_letter"]) -> ft.Container:
            active = self.mode == key
            return ft.Container(
                bgcolor=TEXT_PRIMARY if active else "transparent",
                border_radius=RADIUS_PILL,
                padding=ft.Padding.symmetric(horizontal=18, vertical=8),
                on_click=lambda _, m=key: self._switch_mode(m),
                content=ft.Text(
                    label,
                    size=13,
                    weight=ft.FontWeight.W_600,
                    color="#FFFFFF" if active else TEXT_PRIMARY,
                ),
            )

        segmented = ft.Container(
            bgcolor=BG_CARD,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_PILL,
            padding=3,
            content=ft.Row(
                spacing=2,
                tight=True,
                controls=[_tab("Resume", "resume"), _tab("Cover letter", "cover_letter")],
            ),
        )

        undo_btn = ft.Container(
            bgcolor=BG_CARD,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_SM,
            padding=7,
            tooltip="Undo",
            on_click=(lambda _: self._undo()) if self.undo_stack else None,
            content=ft.Icon(
                ft.Icons.UNDO,
                size=18,
                color=TEXT_PRIMARY if self.undo_stack else BORDER,
            ),
        )

        redo_btn = ft.Container(
            bgcolor=BG_CARD,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_SM,
            padding=7,
            tooltip="Redo",
            on_click=(lambda _: self._redo()) if self.redo_stack else None,
            content=ft.Icon(
                ft.Icons.REDO,
                size=18,
                color=TEXT_PRIMARY if self.redo_stack else BORDER,
            ),
        )

        export_btn = ft.PopupMenuButton(
            tooltip="Export document",
            content=ft.Container(
                bgcolor=ACCENT,
                border_radius=RADIUS_SM,
                padding=ft.Padding.symmetric(horizontal=16, vertical=10),
                content=ft.Row(
                    spacing=6,
                    tight=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Text("Export", size=13.5, weight=ft.FontWeight.W_600, color="#FFFFFF"),
                        ft.Icon(ft.Icons.KEYBOARD_ARROW_DOWN, size=17, color="#FFFFFF"),
                    ],
                ),
            ),
            items=[
                ft.PopupMenuItem(
                    content="Export as PDF",
                    icon=ft.Icons.PICTURE_AS_PDF_OUTLINED,
                    on_click=lambda _: self._export("pdf"),
                ),
                ft.PopupMenuItem(
                    content="Export as DOCX",
                    icon=ft.Icons.DESCRIPTION_OUTLINED,
                    on_click=lambda _: self._export("docx"),
                ),
            ],
        )

        right_actions = ft.Row(
            spacing=8,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[undo_btn, redo_btn, export_btn],
        )

        return ft.Row(
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Container(expand=1, alignment=ft.Alignment(-1, 0), content=left_group),
                segmented,
                ft.Container(expand=1, alignment=ft.Alignment(1, 0), content=right_actions),
            ],
        )

    def _switch_mode(self, mode: Literal["resume", "cover_letter"]) -> None:
        self.mode = mode
        if mode == "cover_letter" and self.app.cover_letter is None:
            self._regenerate_async("cover_letter")
            return
        if mode == "resume" and self.app.resume is None:
            self._regenerate_async("resume")
            return
        if mode == "cover_letter" and self.app.cover_letter:
            self._normalize_cl_in_place()
        self.refresh()
        self.safe_update()

    def _build_paper_panel(self) -> ft.Control:
        if self.mode == "resume":
            if self.app.resume is None:
                paper_content: ft.Control = ft.Container(
                    padding=ft.Padding.symmetric(vertical=60),
                    alignment=ft.Alignment(0, 0),
                    content=ft.Column(
                        spacing=14,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Text("No resume generated yet.", size=15, color=TEXT_MUTED),
                            primary_button(
                                "Generate resume",
                                disabled=bool(self.busy_message),
                                on_click=lambda _: self._regenerate_async("resume"),
                            ),
                        ],
                    ),
                )
            else:
                paper_content = self._render_resume_paper()
        else:
            if self.app.cover_letter is None:
                paper_content = ft.Container(
                    padding=ft.Padding.symmetric(vertical=60),
                    alignment=ft.Alignment(0, 0),
                    content=ft.Column(
                        spacing=14,
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Text("No cover letter generated yet.", size=15, color=TEXT_MUTED),
                            primary_button(
                                "Generate cover letter",
                                disabled=bool(self.busy_message),
                                on_click=lambda _: self._regenerate_async("cover_letter"),
                            ),
                        ],
                    ),
                )
            else:
                paper_content = self._render_cover_letter_paper()

        paper = ft.Container(
            width=760,
            bgcolor=BG_CARD,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_MD,
            padding=ft.Padding.symmetric(horizontal=48, vertical=40),
            shadow=PAPER_SHADOW,
            content=paper_content,
        )

        return ft.Container(
            expand=True,
            content=ft.Column(
                expand=True,
                scroll=ft.ScrollMode.AUTO,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[paper, ft.Container(height=20)],
            ),
        )

    def _export(self, fmt: Literal["pdf", "docx"]) -> None:
        if self.on_export_doc is not None:
            self.on_export_doc(self.app, self.mode, fmt)
            return
        try:
            out_path = self.state.export_pdf(self.app, self.mode) if fmt == "pdf" else self.state.export_docx(self.app, self.mode)
            self.show_snack(
                f"Exported {out_path}",
                False,
                action_label="Show in Finder",
                on_action=lambda p=out_path: self.state.reveal_in_finder(p),
            )
        except Exception as exc:
            self.show_snack(f"Export failed: {exc}", True)

__all__ = ["DocumentBuilderView"]
