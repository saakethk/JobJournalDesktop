"""Kanban board columns, drag-and-drop cards, and search filtering."""

from __future__ import annotations

from datetime import date
from typing import Optional

import flet as ft

from ....backend import (
    STAGES,
    ApplicationRecord,
    StageType,
)
from ...ui.components import pill_badge
from ...ui.tokens import (
    BG_CARD,
    BORDER,
    BORDER_STRONG,
    BRAND,
    CARD_SHADOW,
    PEACH_BG,
    PEACH_FG,
    RADIUS_MD,
    RADIUS_PILL,
    SURFACE_SOFT,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)

EMPTY_HINTS: dict[StageType, str] = {
    "Saved": "Found a role you like?\nPaste the posting to save it for later.",
    "Applied": "No applications here yet.\nMove a card when you apply.",
    "Interviewing": "Move a card here when\nyou get an interview.",
    "Offer": "Offers land here. Fingers\ncrossed.",
}


class BoardMixin:
    def _build_columns_row(self) -> ft.Row:
        apps = self.state.list_applications()
        q = self.search_query.strip().lower()
        filtered = [
            a for a in apps
            if not q or q in a.company.lower() or q in a.role.lower()
        ]
        return ft.Row(
            spacing=0,
            expand=True,
            vertical_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[self._build_column(stage, [a for a in filtered if a.stage == stage]) for stage in STAGES],
        )

    def _toggle_rejected(self) -> None:
        self._show_rejected = not self._show_rejected
        self.refresh()
        self.safe_update()

    def _build_rejected_view(self) -> ft.Control:
        apps = self.state.list_applications()
        q = self.search_query.strip().lower()
        rejected = [
            a for a in apps
            if a.stage == "Rejected" and (not q or q in a.company.lower() or q in a.role.lower())
        ]
        if not rejected:
            return ft.Container(
                expand=True,
                alignment=ft.Alignment(0, 0),
                content=ft.Column(
                    tight=True,
                    spacing=6,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Icon(ft.Icons.ARCHIVE_OUTLINED, size=28, color=TEXT_MUTED),
                        ft.Text("No rejected applications", size=14, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                        ft.Text(
                            "Open any application and click 'Mark rejected' to archive it here.",
                            size=12.5,
                            color=TEXT_MUTED,
                        ),
                    ],
                ),
            )

        rows: list[ft.Control] = []
        for app in rejected:
            rows.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=16, vertical=12),
                    border=ft.Border.only(bottom=ft.BorderSide(1, BORDER)),
                    on_click=lambda _, aid=app.id: self._open_detail(aid),
                    content=ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Column(
                                spacing=2,
                                expand=True,
                                controls=[
                                    ft.Text(
                                        app.company or "Untitled company",
                                        size=14,
                                        weight=ft.FontWeight.BOLD,
                                        color=TEXT_PRIMARY,
                                    ),
                                    ft.Text(
                                        f"{app.role}  ·  {app.days_ago_label()}",
                                        size=12.5,
                                        color=TEXT_SECONDARY,
                                    ),
                                ],
                            ),
                            ft.Container(
                                padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                                border_radius=RADIUS_MD,
                                bgcolor=SURFACE_SOFT,
                                border=ft.Border.all(1, BORDER),
                                on_click=lambda _, aid=app.id: self._move_stage(aid, "Applied"),
                                content=ft.Text(
                                    "Restore",
                                    size=12,
                                    weight=ft.FontWeight.W_600,
                                    color=TEXT_PRIMARY,
                                ),
                            ),
                        ],
                    ),
                )
            )

        return ft.Container(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=24, vertical=16),
            content=ft.Column(
                expand=True,
                scroll=ft.ScrollMode.AUTO,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Container(
                        width=760,
                        border=ft.Border.all(1, BORDER),
                        border_radius=RADIUS_MD,
                        bgcolor=BG_CARD,
                        content=ft.Column(spacing=0, controls=rows),
                    )
                ],
            ),
        )

    def _apply_search_query(self, val: str) -> None:
        self.search_query = val
        self._board_container.content = (
            self._build_rejected_view() if self._show_rejected else self._build_columns_row()
        )
        self.safe_update()

    def _on_search_change(self, e: ft.ControlEvent) -> None:
        val = e.control.value or ""
        self._search_bar.sync(val)
        self._apply_search_query(val)

    def _clear_search(self) -> None:
        self._search_bar.clear()

    def _build_column(self, stage: StageType, items: list[ApplicationRecord]) -> ft.Control:
        col_header_left = ft.Row(
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Text(
                    stage.upper(),
                    size=11.5,
                    weight=ft.FontWeight.BOLD,
                    style=ft.TextStyle(color=TEXT_MUTED, letter_spacing=0.6),
                ),
                ft.Container(
                    content=ft.Text(str(len(items)), size=11, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                    bgcolor=SURFACE_SOFT,
                    border=ft.Border.all(1, BORDER),
                    border_radius=RADIUS_PILL,
                    padding=ft.Padding.symmetric(horizontal=7, vertical=1),
                ),
            ],
        )

        col_header = ft.Container(
            height=28,
            content=ft.Row(
                alignment=ft.MainAxisAlignment.START,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[col_header_left],
            ),
        )

        if not items:
            body: ft.Control = ft.Column(
                spacing=0,
                expand=True,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Container(
                        content=ft.Text(
                            EMPTY_HINTS[stage],
                            size=12.5,
                            color=TEXT_MUTED,
                            text_align=ft.TextAlign.CENTER,
                        ),
                        bgcolor=SURFACE_SOFT,
                        border=ft.Border.all(1, BORDER),
                        border_radius=10,
                        padding=ft.Padding.symmetric(horizontal=16, vertical=26),
                        alignment=ft.Alignment(0, 0),
                        on_click=(lambda _: self._open_wizard(1, default_stage="Saved")) if stage == "Saved" else None,
                    ),
                ],
            )
        else:
            body = ft.Column(
                spacing=10,
                scroll=ft.ScrollMode.AUTO,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                expand=True,
                controls=[self._build_draggable_card(app) for app in items],
            )

        idle_border = (
            ft.Border.only(left=ft.BorderSide(1, BORDER))
            if stage != "Saved"
            else ft.Border.all(1, "transparent")
        )
        is_hovered = self._hover_stage == stage
        col_box = ft.Container(
            expand=True,
            bgcolor=PEACH_BG if is_hovered else None,
            border=ft.Border.all(1.5, BRAND) if is_hovered else idle_border,
            border_radius=0,
            padding=ft.Padding.symmetric(horizontal=18, vertical=18),
            content=ft.Column(
                spacing=12,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                expand=True,
                controls=[col_header, body],
            ),
        )

        def _on_will_accept(e: ft.DragWillAcceptEvent, st: StageType = stage) -> None:
            if self._hover_stage != st:
                self._hover_stage = st
                col_box.bgcolor = PEACH_BG
                col_box.border = ft.Border.all(1.5, BRAND)
                self.safe_update()

        def _on_leave(e, st: StageType = stage) -> None:
            if self._hover_stage == st:
                self._hover_stage = None
                col_box.bgcolor = None
                col_box.border = idle_border
                self.safe_update()

        def _on_accept(e: ft.DragTargetEvent, st: StageType = stage) -> None:
            self._hover_stage = None
            app_id: Optional[str] = self._dragging_app_id
            if not app_id:
                try:
                    src = self.page.get_control(e.src_id)
                    app_id = getattr(src, "data", None)
                except Exception:
                    app_id = None
            self._dragging_app_id = None
            if app_id:
                self._move_stage(app_id, st)
            else:
                col_box.bgcolor = None
                col_box.border = idle_border
                self.safe_update()

        return ft.Container(
            expand=1,
            content=ft.DragTarget(
                group="app_card",
                on_will_accept=_on_will_accept,
                on_leave=_on_leave,
                on_accept=_on_accept,
                content=col_box,
            ),
        )

    def _build_draggable_card(self, app: ApplicationRecord) -> ft.Draggable:
        card = self._build_card(app)
        ghost = ft.Container(
            opacity=0.35,
            bgcolor=BG_CARD,
            border=ft.Border.all(1, BORDER_STRONG),
            border_radius=RADIUS_MD,
            padding=14,
            content=ft.Column(
                spacing=2,
                controls=[
                    ft.Text(app.company or "Untitled Company", size=14, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                    ft.Text(app.role or "Role", size=12.5, color=TEXT_SECONDARY),
                ],
            ),
        )
        feedback = ft.Container(
            width=220,
            bgcolor=BG_CARD,
            border=ft.Border.all(1.5, BRAND),
            border_radius=10,
            padding=14,
            shadow=CARD_SHADOW,
            content=ft.Column(
                spacing=2,
                tight=True,
                controls=[
                    ft.Text(
                        app.company or "Untitled Company",
                        size=14,
                        weight=ft.FontWeight.W_600,
                        color=TEXT_PRIMARY,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                    ft.Text(
                        app.role or "Role",
                        size=12.5,
                        color=TEXT_SECONDARY,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                ],
            ),
        )

        def _on_start(_, aid: str = app.id) -> None:
            self._dragging_app_id = aid

        def _on_complete(_) -> None:
            self._dragging_app_id = None
            if self._hover_stage is not None:
                self._hover_stage = None
                self.refresh()
                self.safe_update()

        return ft.Draggable(
            group="app_card",
            data=app.id,
            content=card,
            content_when_dragging=ghost,
            content_feedback=feedback,
            on_drag_start=_on_start,
            on_drag_complete=_on_complete,
        )

    def _build_card(self, app: ApplicationRecord) -> ft.Container:
        menu_items: list[ft.PopupMenuItem] = [
            ft.PopupMenuItem(
                content=f"Move to {s}",
                on_click=lambda _, st=s, aid=app.id: self._move_stage(aid, st),
            )
            for s in STAGES
            if s != app.stage
        ]
        menu_items.append(ft.PopupMenuItem())
        menu_items.append(
            ft.PopupMenuItem(
                content="Open details",
                on_click=lambda _, aid=app.id: self._open_detail(aid),
            )
        )
        menu_items.append(
            ft.PopupMenuItem(
                content="Open resume builder" if app.resume else "Generate resume",
                on_click=lambda _, a=app: (
                    self.on_open_builder(a, "resume") if a.resume else self._generate_and_open(a, "resume")
                ),
            )
        )
        menu_items.append(
            ft.PopupMenuItem(
                content="Delete",
                on_click=lambda _, aid=app.id: self._delete_app(aid),
            )
        )

        selected = self.selected_app_id == app.id
        card_controls: list[ft.Control] = [
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.START,
                controls=[
                    ft.Column(
                        spacing=2,
                        expand=True,
                        controls=[
                            ft.Text(
                                app.company or "Untitled Company",
                                size=14,
                                weight=ft.FontWeight.W_600,
                                color=TEXT_PRIMARY,
                                max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                            ft.Text(
                                app.role or "Role",
                                size=12.5,
                                color=TEXT_SECONDARY,
                                max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                        ],
                    ),
                    ft.PopupMenuButton(
                        icon=ft.Icons.MORE_HORIZ,
                        icon_color=TEXT_MUTED,
                        icon_size=18,
                        items=menu_items,
                    ),
                ],
            ),
            ft.Text(app.days_ago_label(), size=11.5, color=TEXT_MUTED),
        ]
        deadline_lbl = app.deadline_label()
        if deadline_lbl:
            card_controls.append(
                ft.Row(controls=[pill_badge(deadline_lbl, bgcolor=PEACH_BG, color=PEACH_FG, size=10.5)])
            )

        return ft.Container(
            bgcolor=BG_CARD,
            border=ft.Border.all(1.5 if selected else 1, BRAND if selected else BORDER),
            border_radius=10,
            padding=14,
            on_click=lambda _, aid=app.id: self._open_detail(aid),
            content=ft.Column(
                spacing=8,
                controls=card_controls,
            ),
        )

    def _move_stage(self, app_id: str, stage: StageType) -> None:
        app = self.state.get_application(app_id)
        if not app:
            return
        app.stage = stage
        if stage == "Applied" and not app.date_applied:
            app.date_applied = date.today().isoformat()
        self.state.update_application(app)
        self._notify_shell()
