"""Document Builder view (Page 2 of Refined UX): AI tailoring chat + live/editable paper preview."""

from __future__ import annotations

import copy
import threading
from typing import Any, Callable, Literal, Optional

import flet as ft

from ..state import (
    ApplicationRecord,
    AppState,
    cover_letter_from_dict,
    cover_letter_to_dict,
    fmt_display_date,
    resume_from_dict,
    resume_to_dict,
)
from ..theme import (
    ACCENT,
    ACCENT_DARK,
    BG_CANVAS,
    BG_CARD,
    BG_CHAT_BOT,
    BG_SUBTLE,
    BG_TINT,
    BORDER,
    DANGER,
    PAPER_SHADOW,
    RADIUS_LG,
    RADIUS_MD,
    RADIUS_PILL,
    RADIUS_SM,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    outline_button,
    primary_button,
    soft_button,
)


class DocumentBuilderView:
    """Full-screen Document Builder with left tailoring chat and right Resume/Cover Letter preview."""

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

        self.edit_mode: bool = False
        self.undo_stack: list[tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]] = []
        self.redo_stack: list[tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]] = []
        self.chat_input_text: str = ""
        self.busy_message: Optional[str] = None

        if not self.app.chat_history:
            doc_name = "resume" if initial_mode == "resume" else "cover letter"
            self.app.chat_history = [
                {
                    "role": "assistant",
                    "text": (
                        f"Here is your {doc_name} for {self.app.company or 'this role'}. "
                        "Ask me to reorder sections, lead with a specific experience, add or remove skills, "
                        "or shorten it to one page. You can also toggle Edit to tweak text directly."
                    ),
                }
            ]
            self.state.store.update(self.app)

        self.root = ft.Container(expand=True, bgcolor=BG_CANVAS)
        self.refresh()

    def build(self) -> ft.Control:
        self.refresh()
        return self.root

    def _snapshot(self) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]:
        return copy.deepcopy(self.app.resume), copy.deepcopy(self.app.cover_letter)

    def _push_undo(self) -> None:
        self.undo_stack.append(self._snapshot())
        self.redo_stack.clear()

    def _undo(self) -> None:
        if not self.undo_stack:
            return
        self.redo_stack.append(self._snapshot())
        res, cl = self.undo_stack.pop()
        self.app.resume = res
        self.app.cover_letter = cl
        self.state.store.update(self.app)
        self.refresh()
        self.safe_update()

    def _redo(self) -> None:
        if not self.redo_stack:
            return
        self.undo_stack.append(self._snapshot())
        res, cl = self.redo_stack.pop()
        self.app.resume = res
        self.app.cover_letter = cl
        self.state.store.update(self.app)
        self.refresh()
        self.safe_update()

    def _set_busy(self, msg: Optional[str]) -> None:
        self.busy_message = msg
        self.refresh()
        self.safe_update()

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

        edit_toggle = outline_button(
            "Done editing" if self.edit_mode else "Edit text",
            icon=ft.Icons.CHECK if self.edit_mode else ft.Icons.EDIT_OUTLINED,
            on_click=lambda _: self._toggle_edit_mode(),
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

        right_actions = ft.Row(
            spacing=8,
            controls=[
                edit_toggle,
                undo_btn,
                redo_btn,
                soft_button("DOCX", on_click=lambda _: self._export("docx")),
                primary_button("Export PDF", on_click=lambda _: self._export("pdf")),
            ],
        )

        return ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[left_group, segmented, right_actions],
        )

    def _toggle_edit_mode(self) -> None:
        self.edit_mode = not self.edit_mode
        self.refresh()
        self.safe_update()

    def _switch_mode(self, mode: Literal["resume", "cover_letter"]) -> None:
        self.mode = mode
        if mode == "cover_letter" and self.app.cover_letter is None:
            self._regenerate_async("cover_letter")
            return
        if mode == "resume" and self.app.resume is None:
            self._regenerate_async("resume")
            return
        self.refresh()
        self.safe_update()

    def _build_chat_panel(self) -> ft.Control:
        bubbles: list[ft.Control] = []
        for msg in self.app.chat_history:
            is_user = msg.get("role") == "user"
            bubble = ft.Container(
                bgcolor=ACCENT if is_user else BG_CHAT_BOT,
                border_radius=RADIUS_MD,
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
                            ft.Container(width=28),
                        ],
                    )
                )

        if self.busy_message:
            bubbles.append(
                ft.Container(
                    bgcolor=BG_TINT,
                    border_radius=RADIUS_MD,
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
            spacing=12,
            scroll=ft.ScrollMode.AUTO,
            auto_scroll=True,
            controls=bubbles,
        )

        # Quick suggestion chips
        chips = ft.Row(
            wrap=True,
            spacing=6,
            run_spacing=6,
            controls=[
                ft.Container(
                    bgcolor=BG_SUBTLE,
                    border_radius=RADIUS_PILL,
                    padding=ft.Padding.symmetric(horizontal=10, vertical=5),
                    on_click=lambda _, txt=s: self._quick_send(txt),
                    content=ft.Text(s, size=11, color=TEXT_SECONDARY, weight=ft.FontWeight.W_500),
                )
                for s in (
                    ["Keep to one page", "Add skills", "Remove skills"]
                    if self.mode == "resume"
                    else ["Make it more concise", "Emphasize technical impact"]
                )
            ],
        )

        input_field = ft.TextField(
            value=self.chat_input_text,
            hint_text="Ask for a change, e.g. lead with my Cummins work",
            multiline=True,
            shift_enter=True,
            min_lines=1,
            max_lines=3,
            expand=True,
            bgcolor=BG_CARD,
            color=TEXT_PRIMARY,
            border_color=BORDER,
            focused_border_color=ACCENT,
            border_radius=RADIUS_SM,
            text_size=12.5,
            hint_style=ft.TextStyle(color=TEXT_MUTED, size=12),
            content_padding=ft.Padding.symmetric(horizontal=12, vertical=10),
            on_change=lambda e: setattr(self, "chat_input_text", e.control.value or ""),
            on_submit=lambda _: self._send_chat(),
        )

        send_btn = primary_button(
            "Send",
            disabled=bool(self.busy_message),
            on_click=lambda _: self._send_chat(),
        )

        regen_row = ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            controls=[
                ft.Text("Tailor with chat", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                ft.TextButton(
                    "Regenerate",
                    style=ft.ButtonStyle(color=ACCENT_DARK, padding=ft.Padding.symmetric(horizontal=6, vertical=2)),
                    disabled=bool(self.busy_message),
                    on_click=lambda _: self._regenerate_async(self.mode),
                ),
            ],
        )

        return ft.Container(
            width=355,
            bgcolor=BG_CARD,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_LG,
            padding=16,
            shadow=PAPER_SHADOW,
            content=ft.Column(
                expand=True,
                spacing=12,
                controls=[
                    regen_row,
                    ft.Divider(height=1, color=BORDER),
                    chat_list,
                    chips,
                    ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.END,
                        controls=[input_field, send_btn],
                    ),
                ],
            ),
        )

    def _quick_send(self, text: str) -> None:
        if self.busy_message:
            return
        self.chat_input_text = text
        self._send_chat()

    def _send_chat(self) -> None:
        text = self.chat_input_text.strip()
        if not text or self.busy_message:
            return
        self.chat_input_text = ""
        self.app.chat_history.append({"role": "user", "text": text})
        self.state.store.update(self.app)
        self._set_busy("Applying change...")

        def _worker():
            self._push_undo()
            changed, reply = self.state.apply_chat_edit(self.app, self.mode, text)
            if not changed and self.undo_stack:
                self.undo_stack.pop()
            self.app.chat_history.append({"role": "assistant", "text": reply})
            self.state.store.update(self.app)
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
                    _, msg, _ = self.state.generate_resume_for_app(self.app, on_progress=self._set_busy)
                else:
                    _, msg, _ = self.state.generate_cover_letter_for_app(self.app, on_progress=self._set_busy)
                self.app.chat_history.append({"role": "assistant", "text": msg})
                self.state.store.update(self.app)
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
                paper_content = self._render_resume_editor() if self.edit_mode else self._render_resume_paper()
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
                paper_content = self._render_cover_letter_editor() if self.edit_mode else self._render_cover_letter_paper()

        paper = ft.Container(
            width=760,
            bgcolor=BG_CARD,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_MD,
            padding=ft.Padding.symmetric(horizontal=44, vertical=38),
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
        resume = resume_from_dict(self.app.resume)
        links_str = " | ".join(f"{k}: {v}" for k, v in resume.header.links.items() if v)

        controls: list[ft.Control] = [
            ft.Text(resume.header.name, size=24, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
            ft.Text(links_str, size=12, color=TEXT_SECONDARY),
            ft.Container(height=6),
        ]

        for sec in resume.sections:
            if not sec.items:
                continue
            controls.append(
                ft.Column(
                    spacing=4,
                    controls=[
                        ft.Text(sec.title, size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                        ft.Container(height=2, bgcolor=ACCENT),
                    ],
                )
            )
            controls.append(ft.Container(height=4))

            for idx, item in enumerate(sec.items):
                cls_name = type(item).__name__
                if cls_name == "ExpItem":
                    date_str = f"{fmt_display_date(item.start_date)} – {fmt_display_date(item.end_date)}"
                    is_lead = sec.title in ("Experience", "Extracurriculars") and idx == 0 and sec == resume.sections[0]
                    header_line = ft.Container(
                        bgcolor=BG_TINT if is_lead else "transparent",
                        border_radius=4,
                        padding=ft.Padding.symmetric(horizontal=6, vertical=2) if is_lead else 0,
                        content=ft.Text(
                            spans=[
                                ft.TextSpan(item.company, style=ft.TextStyle(weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY)),
                                ft.TextSpan(f", {item.title} | {date_str}", style=ft.TextStyle(color=TEXT_PRIMARY)),
                            ],
                            size=12.5,
                        ),
                    )
                    controls.append(header_line)
                    for b in item.bullets:
                        controls.append(
                            ft.Row(
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.START,
                                controls=[
                                    ft.Text("•", size=12.5, color=TEXT_PRIMARY),
                                    ft.Text(b, size=12.5, color=TEXT_PRIMARY, expand=True),
                                ],
                            )
                        )
                    controls.append(ft.Container(height=4))

                elif cls_name == "ProjectItem":
                    date_str = f"{fmt_display_date(item.start_date)} – {fmt_display_date(item.end_date)}"
                    controls.append(
                        ft.Text(
                            spans=[
                                ft.TextSpan(item.title, style=ft.TextStyle(weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY)),
                                ft.TextSpan(f" | {date_str}", style=ft.TextStyle(color=TEXT_PRIMARY)),
                            ],
                            size=12.5,
                        )
                    )
                    if item.summary:
                        controls.append(
                            ft.Row(
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.START,
                                controls=[
                                    ft.Text("•", size=12.5, color=TEXT_PRIMARY),
                                    ft.Text(item.summary, size=12.5, color=TEXT_PRIMARY, expand=True),
                                ],
                            )
                        )
                    controls.append(ft.Container(height=4))

                elif cls_name == "EducationItem":
                    date_str = f"{fmt_display_date(item.start_date)} – {fmt_display_date(item.end_date)}"
                    controls.append(
                        ft.Text(
                            spans=[
                                ft.TextSpan(item.title, style=ft.TextStyle(weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY)),
                                ft.TextSpan(f", {item.degree} | {date_str}", style=ft.TextStyle(color=TEXT_PRIMARY)),
                            ],
                            size=12.5,
                        )
                    )
                    if item.relevant_courses:
                        controls.append(
                            ft.Text(
                                f"Relevant Coursework: {', '.join(item.relevant_courses)}",
                                size=12,
                                color=TEXT_SECONDARY,
                            )
                        )
                    controls.append(ft.Container(height=4))

                elif cls_name == "SkillItem":
                    controls.append(
                        ft.Text(
                            spans=[
                                ft.TextSpan(f"{item.title}: ", style=ft.TextStyle(weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY)),
                                ft.TextSpan(", ".join(item.items), style=ft.TextStyle(color=TEXT_PRIMARY)),
                            ],
                            size=12.5,
                        )
                    )

            controls.append(ft.Container(height=8))

        return ft.Column(spacing=4, controls=controls)

    def _render_resume_editor(self) -> ft.Control:
        data = self.app.resume
        sections = data.get("sections", [])

        def _save_resume() -> None:
            self.state.store.update(self.app)

        def _move_section(si: int, delta: int) -> None:
            ni = si + delta
            if 0 <= ni < len(sections):
                self._push_undo()
                sections[si], sections[ni] = sections[ni], sections[si]
                _save_resume()
                self.refresh()
                self.safe_update()

        def _delete_section(si: int) -> None:
            self._push_undo()
            sections.pop(si)
            _save_resume()
            self.refresh()
            self.safe_update()

        def _delete_item(si: int, ii: int) -> None:
            self._push_undo()
            sections[si]["items"].pop(ii)
            _save_resume()
            self.refresh()
            self.safe_update()

        def _add_bullet(si: int, ii: int) -> None:
            self._push_undo()
            sections[si]["items"][ii].setdefault("bullets", []).append("New bullet point")
            _save_resume()
            self.refresh()
            self.safe_update()

        def _del_bullet(si: int, ii: int, bi: int) -> None:
            self._push_undo()
            sections[si]["items"][ii]["bullets"].pop(bi)
            _save_resume()
            self.refresh()
            self.safe_update()

        controls: list[ft.Control] = [
            ft.Text("Editing Resume — changes save automatically", size=12, color=ACCENT_DARK, weight=ft.FontWeight.W_600),
            ft.TextField(
                value=data["header"]["name"],
                label="Full name",
                border_color=BORDER,
                focused_border_color=ACCENT,
                text_style=ft.TextStyle(size=18, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                on_change=lambda e: (data["header"].__setitem__("name", e.control.value or ""), _save_resume()),
            ),
        ]

        for si, sec in enumerate(sections):
            sec_header = ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text(sec["title"], size=14.5, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ft.Row(
                        spacing=2,
                        controls=[
                            ft.IconButton(ft.Icons.ARROW_UPWARD, icon_size=16, tooltip="Move up", disabled=(si == 0), on_click=lambda _, i=si: _move_section(i, -1)),
                            ft.IconButton(ft.Icons.ARROW_DOWNWARD, icon_size=16, tooltip="Move down", disabled=(si == len(sections) - 1), on_click=lambda _, i=si: _move_section(i, 1)),
                            ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_size=16, icon_color=DANGER, tooltip="Remove section", on_click=lambda _, i=si: _delete_section(i)),
                        ],
                    ),
                ],
            )
            controls.append(ft.Container(height=6))
            controls.append(sec_header)
            controls.append(ft.Container(height=2, bgcolor=ACCENT))

            for ii, item in enumerate(sec.get("items", [])):
                kind = item.get("_kind")
                item_controls: list[ft.Control] = []

                if kind == "ExpItem":
                    item_controls.append(
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Text(f"{item.get('company', '')} — {item.get('title', '')}", size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY, expand=True),
                                ft.IconButton(ft.Icons.CLOSE, icon_size=15, icon_color=TEXT_MUTED, tooltip="Remove role", on_click=lambda _, s=si, j=ii: _delete_item(s, j)),
                            ],
                        )
                    )
                    for bi, bullet in enumerate(item.get("bullets", [])):
                        item_controls.append(
                            ft.Row(
                                spacing=6,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.TextField(
                                        value=bullet,
                                        multiline=True,
                                        min_lines=1,
                                        max_lines=3,
                                        expand=True,
                                        text_size=12.5,
                                        border_color=BORDER,
                                        focused_border_color=ACCENT,
                                        on_change=lambda e, s=si, j=ii, b=bi: (sections[s]["items"][j]["bullets"].__setitem__(b, e.control.value or ""), _save_resume()),
                                    ),
                                    ft.IconButton(ft.Icons.REMOVE_CIRCLE_OUTLINE, icon_size=15, icon_color=TEXT_MUTED, on_click=lambda _, s=si, j=ii, b=bi: _del_bullet(s, j, b)),
                                ],
                            )
                        )
                    item_controls.append(
                        ft.TextButton("+ Add bullet", style=ft.ButtonStyle(color=ACCENT_DARK), on_click=lambda _, s=si, j=ii: _add_bullet(s, j))
                    )

                elif kind == "ProjectItem":
                    item_controls.append(
                        ft.Row(
                            controls=[
                                ft.Text(item.get("title", ""), size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY, expand=True),
                                ft.IconButton(ft.Icons.CLOSE, icon_size=15, icon_color=TEXT_MUTED, on_click=lambda _, s=si, j=ii: _delete_item(s, j)),
                            ]
                        )
                    )
                    item_controls.append(
                        ft.TextField(
                            value=item.get("summary", ""),
                            multiline=True,
                            min_lines=1,
                            max_lines=4,
                            text_size=12.5,
                            border_color=BORDER,
                            focused_border_color=ACCENT,
                            on_change=lambda e, s=si, j=ii: (sections[s]["items"][j].__setitem__("summary", e.control.value or ""), _save_resume()),
                        )
                    )

                elif kind == "EducationItem":
                    item_controls.append(
                        ft.Text(f"{item.get('title', '')} — {item.get('degree', '')}", size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY)
                    )
                    item_controls.append(
                        ft.TextField(
                            value=", ".join(item.get("relevant_courses", [])),
                            label="Relevant coursework (comma-separated)",
                            text_size=12.5,
                            border_color=BORDER,
                            focused_border_color=ACCENT,
                            on_change=lambda e, s=si, j=ii: (
                                sections[s]["items"][j].__setitem__(
                                    "relevant_courses",
                                    [c.strip() for c in (e.control.value or "").split(",") if c.strip()],
                                ),
                                _save_resume(),
                            ),
                        )
                    )

                elif kind == "SkillItem":
                    item_controls.append(
                        ft.TextField(
                            value=", ".join(item.get("items", [])),
                            label=item.get("title", "Skills"),
                            text_size=12.5,
                            border_color=BORDER,
                            focused_border_color=ACCENT,
                            on_change=lambda e, s=si, j=ii: (
                                sections[s]["items"][j].__setitem__(
                                    "items",
                                    [c.strip() for c in (e.control.value or "").split(",") if c.strip()],
                                ),
                                _save_resume(),
                            ),
                        )
                    )

                controls.append(
                    ft.Container(
                        bgcolor=BG_CANVAS,
                        border=ft.Border.all(1, BORDER),
                        border_radius=RADIUS_SM,
                        padding=10,
                        content=ft.Column(spacing=6, controls=item_controls),
                    )
                )

        return ft.Column(spacing=8, controls=controls)

    def _render_cover_letter_paper(self) -> ft.Control:
        cl = cover_letter_from_dict(self.app.cover_letter)
        links_str = " | ".join(f"{k}: {v}" for k, v in cl.header.links.items() if v)
        controls: list[ft.Control] = [
            ft.Text(cl.header.name, size=24, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
            ft.Text(links_str, size=12, color=TEXT_SECONDARY),
            ft.Container(height=2, bgcolor=ACCENT, margin=ft.Margin.only(top=8, bottom=14)),
        ]
        for para in cl.paras:
            controls.append(ft.Text(para, size=13, color=TEXT_PRIMARY))
            controls.append(ft.Container(height=8))
        return ft.Column(spacing=4, controls=controls)

    def _render_cover_letter_editor(self) -> ft.Control:
        data = self.app.cover_letter
        paras = data.setdefault("paras", [])

        def _save_cl() -> None:
            self.state.store.update(self.app)

        def _add_para() -> None:
            self._push_undo()
            paras.append("")
            _save_cl()
            self.refresh()
            self.safe_update()

        def _del_para(i: int) -> None:
            self._push_undo()
            paras.pop(i)
            _save_cl()
            self.refresh()
            self.safe_update()

        controls: list[ft.Control] = [
            ft.Text("Editing Cover Letter — changes save automatically", size=12, color=ACCENT_DARK, weight=ft.FontWeight.W_600),
            ft.Text(data["header"]["name"], size=22, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
            ft.Container(height=2, bgcolor=ACCENT, margin=ft.Margin.only(bottom=8)),
        ]
        for i, p in enumerate(paras):
            controls.append(
                ft.Row(
                    spacing=6,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                    controls=[
                        ft.TextField(
                            value=p,
                            multiline=True,
                            min_lines=2,
                            max_lines=8,
                            expand=True,
                            text_size=13,
                            border_color=BORDER,
                            focused_border_color=ACCENT,
                            on_change=lambda e, idx=i: (paras.__setitem__(idx, e.control.value or ""), _save_cl()),
                        ),
                        ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_size=16, icon_color=DANGER, on_click=lambda _, idx=i: _del_para(idx)),
                    ],
                )
            )
        controls.append(soft_button("+ Add paragraph", on_click=lambda _: _add_para()))
        return ft.Column(spacing=10, controls=controls)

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
