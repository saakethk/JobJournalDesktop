"""Document Builder view (Page 2 of Refined UX): AI tailoring chat + directly editable paper."""

from __future__ import annotations

import copy
from datetime import datetime
import threading
from typing import Any, Callable, Literal, Optional

import flet as ft

from ..state import (
    ApplicationRecord,
    AppState,
    fmt_display_date,
    format_display_link,
    normalize_cover_letter_paras,
)
from ..theme import (
    ACCENT,
    ACCENT_DARK,
    BG_CANVAS,
    BG_CARD,
    BG_CHAT_BOT,
    BG_TINT,
    BORDER,
    CARD_SHADOW,
    PAPER_SHADOW,
    RADIUS_MD,
    RADIUS_PILL,
    RADIUS_SM,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    primary_button,
)

FOCUS_TINT = "#FFF8EE"


class DocumentBuilderView:
    """Full-screen Document Builder with left tailoring chat and directly editable right paper."""

    def __init__(
        self,
        page: ft.Page,
        state: AppState,
        app: ApplicationRecord,
        initial_mode: Literal["resume", "cover_letter"],
        on_back: Callable[[], None],
        show_snack: Callable[..., None],
        safe_update: Callable[[], None],
    ):
        self.page = page
        self.state = state
        self.app = app
        self.mode: Literal["resume", "cover_letter"] = initial_mode
        self.on_back = on_back
        self.show_snack = show_snack
        self.safe_update = safe_update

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

    def _build_chat_panel(self) -> ft.Control:
        bubbles: list[ft.Control] = []
        for msg in self.app.chat_history:
            is_user = msg.get("role") == "user"
            bubble = ft.Container(
                bgcolor=ACCENT if is_user else BG_CHAT_BOT,
                border=None if is_user else ft.Border.all(1, BORDER),
                border_radius=ft.BorderRadius.only(
                    top_left=14,
                    top_right=14,
                    bottom_left=14 if is_user else 4,
                    bottom_right=4 if is_user else 14,
                ),
                padding=ft.Padding.symmetric(horizontal=14, vertical=10),
                content=ft.Text(
                    msg.get("text", ""),
                    size=13,
                    color="#FFFFFF" if is_user else TEXT_PRIMARY,
                ),
            )
            if is_user:
                bubbles.append(
                    ft.Row(
                        alignment=ft.MainAxisAlignment.END,
                        controls=[
                            ft.Container(width=36),
                            ft.Container(expand=True, alignment=ft.Alignment(1, 0), content=bubble),
                        ],
                    )
                )
            else:
                bubbles.append(
                    ft.Row(
                        alignment=ft.MainAxisAlignment.START,
                        controls=[
                            ft.Container(expand=True, alignment=ft.Alignment(-1, 0), content=bubble),
                            ft.Container(width=24),
                        ],
                    )
                )

        if self.busy_message:
            bubbles.append(
                ft.Container(
                    bgcolor=BG_TINT,
                    border=ft.Border.all(1, "#F5D7B2"),
                    border_radius=ft.BorderRadius.only(
                        top_left=14,
                        top_right=14,
                        bottom_left=4,
                        bottom_right=14,
                    ),
                    padding=ft.Padding.symmetric(horizontal=12, vertical=9),
                    content=ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.ProgressRing(width=14, height=14, stroke_width=2, color=ACCENT),
                            ft.Text(self.busy_message, size=12, color=TEXT_SECONDARY, expand=True),
                        ],
                    ),
                )
            )

        chat_list = ft.Column(
            expand=True,
            spacing=10,
            scroll=ft.ScrollMode.AUTO,
            auto_scroll=True,
            controls=bubbles,
        )

        regen_chip = ft.Row(
            controls=[
                ft.Container(
                    bgcolor=BG_TINT,
                    border=ft.Border.all(1, "#F5D7B2"),
                    border_radius=RADIUS_PILL,
                    padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                    on_click=(lambda _: self._regenerate_async(self.mode)) if not self.busy_message else None,
                    content=ft.Row(
                        spacing=4,
                        tight=True,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Icon(ft.Icons.REFRESH, size=12, color=ACCENT_DARK),
                            ft.Text("Regenerate", size=11, color=ACCENT_DARK, weight=ft.FontWeight.W_600),
                        ],
                    ),
                )
            ],
        )

        input_field = ft.TextField(
            value=self.chat_input_text,
            hint_text="Ask for a change...",
            multiline=True,
            shift_enter=True,
            dense=True,
            min_lines=1,
            max_lines=4,
            expand=True,
            border=ft.InputBorder.NONE,
            bgcolor="transparent",
            color=TEXT_PRIMARY,
            text_size=13,
            hint_style=ft.TextStyle(color=TEXT_MUTED, size=12.5),
            content_padding=ft.Padding.symmetric(horizontal=8, vertical=6),
            on_change=lambda e: setattr(self, "chat_input_text", e.control.value or ""),
            on_submit=lambda _: self._send_chat(),
        )

        send_icon = ft.Container(
            width=32,
            height=32,
            border_radius=RADIUS_SM,
            bgcolor=ACCENT if not self.busy_message else BORDER,
            alignment=ft.Alignment(0, 0),
            tooltip="Send",
            on_click=(lambda _: self._send_chat()) if not self.busy_message else None,
            content=ft.Icon(ft.Icons.ARROW_UPWARD, size=17, color="#FFFFFF"),
        )

        composer = ft.Container(
            bgcolor=BG_CARD,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_MD,
            padding=ft.Padding.symmetric(horizontal=6, vertical=6),
            shadow=CARD_SHADOW,
            content=ft.Row(
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[input_field, send_icon],
            ),
        )

        return ft.Container(
            width=340,
            border=ft.Border.only(right=ft.BorderSide(1, BORDER)),
            padding=ft.Padding.only(right=20, top=6, bottom=4),
            content=ft.Column(
                expand=True,
                spacing=12,
                controls=[chat_list, regen_chip, composer],
            ),
        )

    def _send_chat(self) -> None:
        text = self.chat_input_text.strip()
        if not text or self.busy_message:
            return
        self.chat_input_text = ""
        self.app.chat_history.append({"role": "user", "text": text})
        self.state.update_application(self.app)
        self._set_busy("Applying change...")

        def _worker():
            self._push_undo()
            reply = self.state.edit_document(
                self.app,
                self.mode,
                text,
                history=self.app.chat_history,
            )
            if reply.changed and reply.updated_doc is not None:
                if self.mode == "resume":
                    self.app.resume = reply.updated_doc
                else:
                    self.app.cover_letter = reply.updated_doc
            elif not reply.changed and self.undo_stack:
                self.undo_stack.pop()
            if self.mode == "cover_letter" and self.app.cover_letter:
                self._normalize_cl_in_place()
            self.app.chat_history.append({"role": "assistant", "text": reply.message})
            self.state.update_application(self.app)
            self.busy_message = None
            self.refresh()
            self.safe_update()

        threading.Thread(target=_worker, daemon=True).start()

    def _regenerate_async(self, mode: Literal["resume", "cover_letter"]) -> None:
        if self.busy_message:
            return
        self._push_undo()
        self._set_busy(f"Generating {('resume' if mode == 'resume' else 'cover letter')}...")

        def _worker():
            try:
                if mode == "resume":
                    _, msg, _ = self.state.generate_resume(self.app, on_progress=self._set_busy)
                else:
                    _, msg, _ = self.state.generate_cover_letter(self.app, on_progress=self._set_busy)
                    self._normalize_cl_in_place()
                self.app.chat_history.append({"role": "assistant", "text": msg})
                self.state.update_application(self.app)
                self.busy_message = None
                self.refresh()
                self.safe_update()
                self.show_snack(msg, False)
            except Exception as exc:
                if self.undo_stack:
                    self.undo_stack.pop()
                self.busy_message = None
                self.refresh()
                self.safe_update()
                self.show_snack(f"Generation failed: {exc}", True)

        threading.Thread(target=_worker, daemon=True).start()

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

    def _render_resume_paper(self) -> ft.Control:
        data = self.app.resume
        sections = data.get("sections", [])

        def _save() -> None:
            self.state.update_application(self.app)

        def _move_section(si: int, delta: int) -> None:
            ni = si + delta
            if 0 <= ni < len(sections):
                self._push_undo()
                sections[si], sections[ni] = sections[ni], sections[si]
                _save()
                self.refresh()
                self.safe_update()

        def _add_bullet(si: int, ii: int) -> None:
            self._push_undo()
            sections[si]["items"][ii].setdefault("bullets", []).append("")
            _save()
            self.refresh()
            self.safe_update()

        def _del_bullet(si: int, ii: int, bi: int) -> None:
            self._push_undo()
            sections[si]["items"][ii]["bullets"].pop(bi)
            _save()
            self.refresh()
            self.safe_update()

        def _del_item(si: int, ii: int) -> None:
            self._push_undo()
            sections[si]["items"].pop(ii)
            _save()
            self.refresh()
            self.safe_update()

        controls: list[ft.Control] = [
            self._inline_field(
                data["header"]["name"],
                lambda v: (data["header"].__setitem__("name", v), _save()),
                size=24,
                weight=ft.FontWeight.BOLD,
                multiline=False,
                pad_x=0,
                height=1.15,
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Container(
                alignment=ft.Alignment(0, 0),
                padding=ft.Padding.only(top=2, bottom=14),
                content=self._links_text(data["header"].get("links", {})),
            ),
        ]

        for si, sec in enumerate(sections):
            if not sec.get("items"):
                continue

            controls.append(
                ft.Column(
                    spacing=2,
                    controls=[
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Text(sec["title"], size=13.5, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                ft.Row(
                                    spacing=0,
                                    tight=True,
                                    controls=[
                                        ft.IconButton(
                                            ft.Icons.ARROW_UPWARD,
                                            icon_size=14,
                                            icon_color=TEXT_MUTED,
                                            padding=0,
                                            width=24,
                                            height=24,
                                            tooltip="Move section up",
                                            disabled=(si == 0),
                                            on_click=lambda _, i=si: _move_section(i, -1),
                                        ),
                                        ft.IconButton(
                                            ft.Icons.ARROW_DOWNWARD,
                                            icon_size=14,
                                            icon_color=TEXT_MUTED,
                                            padding=0,
                                            width=24,
                                            height=24,
                                            tooltip="Move section down",
                                            disabled=(si == len(sections) - 1),
                                            on_click=lambda _, i=si: _move_section(i, 1),
                                        ),
                                    ],
                                ),
                            ],
                        ),
                        ft.Container(height=2, bgcolor=ACCENT),
                    ],
                )
            )
            controls.append(ft.Container(height=4))

            for ii, item in enumerate(sec.get("items", [])):
                kind = item.get("_kind")
                if kind == "ExpItem":
                    date_str = f"{fmt_display_date(item.get('start_date'))} – {fmt_display_date(item.get('end_date'))}"
                    is_lead = sec["title"] in ("Experience", "Extracurriculars") and ii == 0 and si == 0
                    header_row = ft.Container(
                        bgcolor=BG_TINT if is_lead else "transparent",
                        border_radius=4,
                        padding=ft.Padding.symmetric(horizontal=6, vertical=2) if is_lead else ft.Padding.all(0),
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Text(
                                    spans=[
                                        ft.TextSpan(item.get("company", ""), style=ft.TextStyle(weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY)),
                                        ft.TextSpan(f", {item.get('title', '')} | {date_str}", style=ft.TextStyle(color=TEXT_PRIMARY)),
                                    ],
                                    size=12.5,
                                    expand=True,
                                ),
                                ft.IconButton(
                                    ft.Icons.CLOSE,
                                    icon_size=13,
                                    icon_color=BORDER,
                                    padding=0,
                                    width=20,
                                    height=20,
                                    tooltip="Remove role",
                                    on_click=lambda _, s=si, j=ii: _del_item(s, j),
                                ),
                            ],
                        ),
                    )
                    controls.append(header_row)
                    for bi, b in enumerate(item.get("bullets", [])):
                        controls.append(
                            ft.Row(
                                spacing=4,
                                vertical_alignment=ft.CrossAxisAlignment.START,
                                controls=[
                                    ft.Container(padding=ft.Padding.only(left=6), content=ft.Text("•", size=12.5, style=ft.TextStyle(color=TEXT_PRIMARY, height=1.42))),
                                    self._inline_field(
                                        b,
                                        lambda v, s=si, j=ii, idx=bi: (sections[s]["items"][j]["bullets"].__setitem__(idx, v), _save()),
                                        size=12.5,
                                        expand=True,
                                        hint_text="Describe impact...",
                                    ),
                                    ft.IconButton(
                                        ft.Icons.CLOSE,
                                        icon_size=12,
                                        icon_color=BORDER,
                                        padding=0,
                                        width=18,
                                        height=22,
                                        tooltip="Remove bullet",
                                        on_click=lambda _, s=si, j=ii, idx=bi: _del_bullet(s, j, idx),
                                    ),
                                ],
                            )
                        )
                    controls.append(
                        ft.Container(
                            padding=ft.Padding.only(left=18, bottom=4),
                            on_click=lambda _, s=si, j=ii: _add_bullet(s, j),
                            content=ft.Text("+ Add bullet", size=11, color=TEXT_MUTED),
                        )
                    )

                elif kind == "ProjectItem":
                    date_str = f"{fmt_display_date(item.get('start_date'))} – {fmt_display_date(item.get('end_date'))}"
                    controls.append(
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Text(
                                    spans=[
                                        ft.TextSpan(item.get("title", ""), style=ft.TextStyle(weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY)),
                                        ft.TextSpan(f" | {date_str}", style=ft.TextStyle(color=TEXT_PRIMARY)),
                                    ],
                                    size=12.5,
                                    expand=True,
                                ),
                                ft.IconButton(
                                    ft.Icons.CLOSE,
                                    icon_size=13,
                                    icon_color=BORDER,
                                    padding=0,
                                    width=20,
                                    height=20,
                                    tooltip="Remove project",
                                    on_click=lambda _, s=si, j=ii: _del_item(s, j),
                                ),
                            ],
                        )
                    )
                    controls.append(
                        ft.Row(
                            spacing=4,
                            vertical_alignment=ft.CrossAxisAlignment.START,
                            controls=[
                                ft.Container(padding=ft.Padding.only(left=6), content=ft.Text("•", size=12.5, style=ft.TextStyle(color=TEXT_PRIMARY, height=1.42))),
                                self._inline_field(
                                    item.get("summary", ""),
                                    lambda v, s=si, j=ii: (sections[s]["items"][j].__setitem__("summary", v), _save()),
                                    size=12.5,
                                    expand=True,
                                    hint_text="Project summary...",
                                ),
                            ],
                        )
                    )
                    controls.append(ft.Container(height=4))

                elif kind == "EducationItem":
                    date_str = f"{fmt_display_date(item.get('start_date'))} – {fmt_display_date(item.get('end_date'))}"
                    controls.append(
                        ft.Text(
                            spans=[
                                ft.TextSpan(item.get("title", ""), style=ft.TextStyle(weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY)),
                                ft.TextSpan(f", {item.get('degree', '')} | {date_str}", style=ft.TextStyle(color=TEXT_PRIMARY)),
                            ],
                            size=12.5,
                        )
                    )
                    controls.append(
                        ft.Row(
                            spacing=2,
                            vertical_alignment=ft.CrossAxisAlignment.START,
                            controls=[
                                ft.Text(
                                    "Coursework:",
                                    size=12,
                                    weight=ft.FontWeight.W_600,
                                    style=ft.TextStyle(color=TEXT_SECONDARY, height=1.42),
                                ),
                                self._inline_field(
                                    ", ".join(item.get("relevant_courses", [])),
                                    lambda v, s=si, j=ii: (
                                        sections[s]["items"][j].__setitem__(
                                            "relevant_courses",
                                            [c.strip() for c in v.split(",") if c.strip()],
                                        ),
                                        _save(),
                                    ),
                                    size=12,
                                    height=1.42,
                                    color=TEXT_SECONDARY,
                                    expand=True,
                                ),
                            ],
                        )
                    )
                    controls.append(ft.Container(height=4))

                elif kind == "SkillItem":
                    controls.append(
                        ft.Row(
                            spacing=2,
                            vertical_alignment=ft.CrossAxisAlignment.START,
                            controls=[
                                ft.Text(
                                    f"{item.get('title', '')}:",
                                    size=12.5,
                                    weight=ft.FontWeight.BOLD,
                                    style=ft.TextStyle(color=TEXT_PRIMARY, height=1.42),
                                ),
                                self._inline_field(
                                    ", ".join(item.get("items", [])),
                                    lambda v, s=si, j=ii: (
                                        sections[s]["items"][j].__setitem__(
                                            "items",
                                            [c.strip() for c in v.split(",") if c.strip()],
                                        ),
                                        _save(),
                                    ),
                                    size=12.5,
                                    height=1.42,
                                    expand=True,
                                ),
                            ],
                        )
                    )

            controls.append(ft.Container(height=8))

        return ft.Column(spacing=3, horizontal_alignment=ft.CrossAxisAlignment.STRETCH, controls=controls)

    def _render_cover_letter_paper(self) -> ft.Control:
        data = self.app.cover_letter
        paras = data.setdefault("paras", [])

        def _save() -> None:
            self.state.update_application(self.app)

        def _add_para() -> None:
            self._push_undo()
            insert_at = max(0, len(paras) - 1) if paras and "sincerely" in paras[-1].lower() else len(paras)
            paras.insert(insert_at, "")
            _save()
            self.refresh()
            self.safe_update()

        def _del_para(idx: int) -> None:
            self._push_undo()
            paras.pop(idx)
            _save()
            self.refresh()
            self.safe_update()

        controls: list[ft.Control] = [
            self._inline_field(
                data["header"]["name"],
                lambda v: (data["header"].__setitem__("name", v), _save()),
                size=24,
                weight=ft.FontWeight.BOLD,
                multiline=False,
                pad_x=0,
                height=1.15,
                text_align=ft.TextAlign.CENTER,
            ),
            ft.Container(
                alignment=ft.Alignment(0, 0),
                padding=ft.Padding.only(top=2, bottom=10),
                content=self._links_text(data["header"].get("links", {})),
            ),
            ft.Container(height=2, bgcolor=ACCENT, margin=ft.Margin.only(bottom=18)),
            ft.Container(
                padding=ft.Padding.only(bottom=10),
                content=ft.Text(
                    datetime.now().strftime("%B %d, %Y"),
                    size=12.5,
                    color=TEXT_MUTED,
                ),
            ),
        ]

        add_para_btn = ft.Container(
            padding=ft.Padding.only(top=2, bottom=10),
            on_click=lambda _: _add_para(),
            content=ft.Text("+ Add paragraph", size=12, weight=ft.FontWeight.W_600, color=ACCENT_DARK),
        )

        signoff_keywords = ("sincerely", "best regards", "warm regards", "regards,", "respectfully", "best,")
        signoff_idx: Optional[int] = None
        if paras and any(kw in paras[-1].lower() for kw in signoff_keywords):
            signoff_idx = len(paras) - 1

        for i, p in enumerate(paras):
            if signoff_idx is not None and i == signoff_idx:
                controls.append(add_para_btn)
            controls.append(
                ft.Row(
                    spacing=4,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                    controls=[
                        self._inline_field(
                            p,
                            lambda v, idx=i: (paras.__setitem__(idx, v), _save()),
                            size=13.5,
                            height=1.55,
                            expand=True,
                            hint_text="Write a paragraph...",
                            pad_x=0,
                        ),
                        ft.IconButton(
                            ft.Icons.CLOSE,
                            icon_size=13,
                            icon_color=BORDER,
                            padding=0,
                            width=20,
                            height=24,
                            tooltip="Remove paragraph",
                            on_click=lambda _, idx=i: _del_para(idx),
                        ),
                    ],
                )
            )
            controls.append(ft.Container(height=8))

        if signoff_idx is None:
            controls.append(add_para_btn)

        return ft.Column(spacing=2, horizontal_alignment=ft.CrossAxisAlignment.STRETCH, controls=controls)

    def _export(self, fmt: Literal["pdf", "docx"]) -> None:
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
