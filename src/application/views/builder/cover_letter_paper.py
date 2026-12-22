"""Inline-editable cover letter paper canvas."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

import flet as ft

from ...ui.tokens import (
    ACCENT,
    ACCENT_DARK,
    BORDER,
    TEXT_MUTED,
)

FOCUS_TINT = "#FFF8EE"


class CoverLetterPaperMixin:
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
