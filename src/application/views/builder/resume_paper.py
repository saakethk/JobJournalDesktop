"""Inline-editable resume paper canvas."""

from __future__ import annotations


import flet as ft

from ....backend import fmt_display_date
from ...ui.tokens import (
    ACCENT,
    BG_TINT,
    BORDER,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)

FOCUS_TINT = "#FFF8EE"


class ResumePaperMixin:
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

        def _move_bullet(si: int, ii: int, bi: int, delta: int) -> None:
            bullets = sections[si]["items"][ii].get("bullets", [])
            ni = bi + delta
            if 0 <= ni < len(bullets):
                self._push_undo()
                bullets[bi], bullets[ni] = bullets[ni], bullets[bi]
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
                    bullets = item.get("bullets", [])
                    for bi, b in enumerate(bullets):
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
                                    ft.Row(
                                        spacing=0,
                                        tight=True,
                                        controls=[
                                            ft.IconButton(
                                                ft.Icons.ARROW_UPWARD,
                                                icon_size=12,
                                                icon_color=BORDER,
                                                padding=0,
                                                width=18,
                                                height=22,
                                                tooltip="Move bullet up",
                                                disabled=(bi == 0),
                                                on_click=lambda _, s=si, j=ii, idx=bi: _move_bullet(s, j, idx, -1),
                                            ),
                                            ft.IconButton(
                                                ft.Icons.ARROW_DOWNWARD,
                                                icon_size=12,
                                                icon_color=BORDER,
                                                padding=0,
                                                width=18,
                                                height=22,
                                                tooltip="Move bullet down",
                                                disabled=(bi == len(bullets) - 1),
                                                on_click=lambda _, s=si, j=ii, idx=bi: _move_bullet(s, j, idx, 1),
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
