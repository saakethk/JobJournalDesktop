"""Left tailoring chat panel and async agent / regeneration threads."""

from __future__ import annotations

from typing import Literal

import flet as ft

from ...ui.async_util import run_bg
from ...ui.components import show_error_dialog
from ...ui.tokens import (
    ACCENT,
    ACCENT_DARK,
    BG_CARD,
    BG_CHAT_BOT,
    BG_TINT,
    BORDER,
    CARD_SHADOW,
    RADIUS_MD,
    RADIUS_PILL,
    RADIUS_SM,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)

FOCUS_TINT = "#FFF8EE"


class ChatPanelMixin:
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
        if not self.state.has_api_key():
            if self.on_require_ai:
                self.on_require_ai()
            else:
                self.show_snack("Connect an AI model in Settings first.", True)
            return
        self.chat_input_text = ""
        self.app.chat_history.append({"role": "user", "text": text})
        self.state.update_application(self.app)
        self._set_busy("Applying change...")

        self._push_undo()

        def _work():
            return self.state.edit_document(
                self.app,
                self.mode,
                text,
                history=self.app.chat_history,
            )

        def _on_done(reply) -> None:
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

        def _on_error(exc: Exception) -> None:
            if self.undo_stack:
                self.undo_stack.pop()
            self.busy_message = None
            self.refresh()
            self.safe_update()
            show_error_dialog(self.page, "Could not apply change", str(exc))

        run_bg(self.page, _work, on_done=_on_done, on_error=_on_error)

    def _regenerate_async(self, mode: Literal["resume", "cover_letter"]) -> None:
        if self.busy_message:
            return
        if not self.state.has_api_key():
            if self.on_require_ai:
                self.on_require_ai()
            else:
                self.show_snack("Connect an AI model in Settings first.", True)
            return
        self._push_undo()
        self._set_busy(f"Generating {('resume' if mode == 'resume' else 'cover letter')}...")

        def _work() -> str:
            if mode == "resume":
                _, msg, _ = self.state.generate_resume(self.app, on_progress=self._set_busy)
            else:
                _, msg, _ = self.state.generate_cover_letter(self.app, on_progress=self._set_busy)
                self._normalize_cl_in_place()
            return msg

        def _on_done(msg: str) -> None:
            self.app.chat_history.append({"role": "assistant", "text": msg})
            self.state.update_application(self.app)
            self.busy_message = None
            self.refresh()
            self.safe_update()
            self.show_snack(msg, False)

        def _on_error(exc: Exception) -> None:
            if self.undo_stack:
                self.undo_stack.pop()
            self.busy_message = None
            self.refresh()
            self.safe_update()
            show_error_dialog(
                self.page,
                f"Could not generate {'resume' if mode == 'resume' else 'cover letter'}",
                str(exc),
            )

        run_bg(self.page, _work, on_done=_on_done, on_error=_on_error)
