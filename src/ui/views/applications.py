"""Applications Kanban board, Detail Drawer, and 2-step New Application Wizard."""

from __future__ import annotations

from datetime import date, datetime
import threading
from typing import Any, Callable, Literal, Optional

import flet as ft

from ..state import STAGES, ApplicationRecord, AppState, StageType, make_id
from ..theme import (
    ACCENT,
    ACCENT_DARK,
    BG_CANVAS,
    BG_CARD,
    BG_COLUMN,
    BG_SUBTLE,
    BG_TINT,
    BORDER,
    BORDER_STRONG,
    CARD_SHADOW,
    DANGER,
    RADIUS_LG,
    RADIUS_MD,
    RADIUS_PILL,
    RADIUS_SM,
    SUCCESS,
    SUCCESS_BG,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    outline_button,
    pill_badge,
    primary_button,
    soft_button,
    styled_textfield,
)

EMPTY_HINTS: dict[StageType, str] = {
    "Saved": "Found a role you like?\nPaste the posting to save it for later.",
    "Applied": "No applications here yet.\nMove a card when you apply.",
    "Interviewing": "Move a card here when\nyou get an interview.",
    "Offer": "Offers land here. Fingers\ncrossed.",
}

BRAND = "#B85314"
BRAND_HOVER = "#9E450F"
SURFACE_SOFT = "#FBF8F3"
PEACH_BG = "#FCECD9"
PEACH_FG = "#9A4510"


class ApplicationsView:
    """Renders the Applications Kanban board, slide-over drawers, and live generation progress."""

    def __init__(
        self,
        page: ft.Page,
        state: AppState,
        on_open_builder: Callable[[ApplicationRecord, Literal["resume", "cover_letter"]], None],
        show_snack: Callable[..., None],
        safe_update: Callable[[], None],
        on_state_changed: Optional[Callable[[], None]] = None,
    ):
        self.page = page
        self.state = state
        self.on_open_builder = on_open_builder
        self.show_snack = show_snack
        self.safe_update = safe_update
        self.on_state_changed = on_state_changed

        self.search_query: str = ""
        self._search_field = ft.TextField(
            value="",
            hint_text="Search company or role",
            expand=True,
            dense=True,
            border=ft.InputBorder.NONE,
            filled=False,
            content_padding=0,
            color=TEXT_PRIMARY,
            text_size=13.5,
            hint_style=ft.TextStyle(color=TEXT_MUTED, size=13),
            on_change=self._on_search_change,
        )
        self._search_clear_btn = ft.Container(
            width=24,
            height=24,
            border_radius=RADIUS_SM,
            alignment=ft.Alignment(0, 0),
            visible=False,
            on_click=lambda _: self._clear_search(),
            content=ft.Icon(ft.Icons.CLOSE, size=15, color=TEXT_MUTED),
        )
        self._search_box = ft.Container(
            width=260,
            height=40,
            bgcolor=SURFACE_SOFT,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_SM,
            padding=ft.Padding.only(left=12, right=6),
            content=ft.Row(
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(ft.Icons.SEARCH, size=17, color=TEXT_MUTED),
                    self._search_field,
                    self._search_clear_btn,
                ],
            ),
        )
        self._board_container = ft.Container(expand=True, padding=0)
        self.selected_app_id: Optional[str] = None
        self.wizard_step: Optional[int] = None
        self.busy_message: Optional[str] = None
        self._dragging_app_id: Optional[str] = None
        self._hover_stage: Optional[StageType] = None
        self._reqs_expanded: bool = False
        self._jd_expanded: bool = False

        # Wizard draft state
        self.wiz_jd: str = ""
        self.wiz_company: str = ""
        self.wiz_role: str = ""
        self.wiz_deadline: str = ""
        self.wiz_stage: StageType = "Saved"
        self.wiz_parsed_from_posting: bool = False
        self.wiz_used_ai: bool = False
        self.wiz_parsed_desc: Optional[dict[str, Any]] = None

        self.root = ft.Container(expand=True, bgcolor=BG_CANVAS)
        self.refresh()

    def build(self) -> ft.Control:
        self.refresh()
        return self.root

    def _notify_shell(self) -> None:
        if self.on_state_changed:
            self.on_state_changed()
        else:
            self.refresh()
            self.safe_update()

    def _set_progress(self, msg: Optional[str]) -> None:
        self.busy_message = msg
        self._notify_shell()

    def _build_columns_row(self) -> ft.Row:
        apps = self.state.store.applications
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

    def refresh(self) -> None:
        self._search_field.value = self.search_query
        self._search_clear_btn.visible = bool(self.search_query)

        new_btn = ft.Button(
            content="+ New application",
            height=40,
            on_click=lambda _: self._open_wizard(1),
            style=ft.ButtonStyle(
                bgcolor={
                    ft.ControlState.DEFAULT: BRAND,
                    ft.ControlState.HOVERED: BRAND_HOVER,
                },
                color="#FFFFFF",
                text_style=ft.TextStyle(size=13.5, weight=ft.FontWeight.W_600),
                shape=ft.RoundedRectangleBorder(radius=RADIUS_SM),
                padding=ft.Padding.symmetric(horizontal=16),
                elevation=0,
            ),
        )

        header = ft.Container(
            bgcolor=BG_CARD,
            padding=ft.Padding.symmetric(horizontal=22, vertical=20),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text("Applications", size=26, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ft.Row(
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[self._search_box, new_btn],
                    ),
                ],
            ),
        )

        self._board_container.content = self._build_columns_row()

        board = ft.Container(
            expand=True,
            bgcolor=BG_CARD,
            content=ft.Column(
                spacing=0,
                expand=True,
                controls=[
                    header,
                    ft.Divider(height=1, color=BORDER),
                    self._board_container,
                ],
            ),
        )

        self.root.content = board

    def get_overlays(self) -> list[ft.Control]:
        """Returns full-window overlays (drawers and progress modal) to render above the sidebar."""
        layers: list[ft.Control] = []
        if self.selected_app_id is not None:
            app = self.state.store.get(self.selected_app_id)
            if app is not None:
                layers.append(
                    self._wrap_drawer(
                        self._build_detail_drawer(app),
                        on_dismiss=self._close_drawers,
                        bgcolor=BG_CARD,
                        padding=0,
                    )
                )
        if self.wizard_step is not None:
            content = self._build_wizard_step1() if self.wizard_step == 1 else self._build_wizard_step2()
            layers.append(self._wrap_drawer(content, on_dismiss=self._close_drawers, bgcolor=BG_CARD, padding=0))
        if self.busy_message:
            layers.append(self._build_progress_overlay(self.busy_message))
        return layers

    def _build_progress_overlay(self, message: str) -> ft.Control:
        return ft.Container(
            expand=True,
            bgcolor="#66211A14",
            alignment=ft.Alignment(0, 0),
            content=ft.Container(
                width=360,
                bgcolor=BG_CARD,
                border=ft.Border.all(1, BORDER),
                border_radius=RADIUS_LG,
                padding=26,
                shadow=CARD_SHADOW,
                content=ft.Column(
                    tight=True,
                    spacing=14,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.ProgressRing(color=BRAND, stroke_width=3, width=34, height=34),
                        ft.Text("Working on it...", size=16, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                        ft.Text(
                            message,
                            size=13,
                            color=TEXT_SECONDARY,
                            text_align=ft.TextAlign.CENTER,
                        ),
                    ],
                ),
            ),
        )

    def _on_search_change(self, e: ft.ControlEvent) -> None:
        self.search_query = e.control.value or ""
        self._search_clear_btn.visible = bool(self.search_query)
        self._board_container.content = self._build_columns_row()
        self.safe_update()

    def _clear_search(self) -> None:
        self.search_query = ""
        self._search_field.value = ""
        self._search_clear_btn.visible = False
        self._board_container.content = self._build_columns_row()
        self.safe_update()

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

    def _wrap_drawer(
        self,
        panel: ft.Control,
        on_dismiss,
        bgcolor: str = BG_CARD,
        padding: int = 26,
    ) -> ft.Control:
        return ft.Row(
            expand=True,
            spacing=0,
            controls=[
                ft.Container(
                    expand=True,
                    bgcolor="#55211A14",
                    on_click=(lambda _: on_dismiss()) if not self.busy_message else None,
                ),
                ft.Container(
                    width=480,
                    bgcolor=bgcolor,
                    border=ft.Border.only(left=ft.BorderSide(1, BORDER)),
                    padding=padding,
                    content=panel,
                ),
            ],
        )

    def _open_detail(self, app_id: str) -> None:
        self.wizard_step = None
        self.selected_app_id = app_id
        self._notify_shell()

    def _close_drawers(self) -> None:
        if self.busy_message:
            return
        self.selected_app_id = None
        self.wizard_step = None
        self._notify_shell()

    def _move_stage(self, app_id: str, stage: StageType) -> None:
        app = self.state.store.get(app_id)
        if not app:
            return
        app.stage = stage
        if stage == "Applied" and not app.date_applied:
            app.date_applied = date.today().isoformat()
        self.state.store.update(app)
        self._notify_shell()

    def _delete_app(self, app_id: str) -> None:
        self.state.store.delete(app_id)
        if self.selected_app_id == app_id:
            self.selected_app_id = None
        self._notify_shell()
        self.show_snack("Application deleted.", False)

    # ---- Application Detail Drawer ----

    def _deadline_countdown_text(self, deadline_str: str) -> Optional[str]:
        text = (deadline_str or "").strip()
        if not text:
            return None
        try:
            due = datetime.strptime(text[:10], "%Y-%m-%d").date()
        except ValueError:
            return f"Deadline: {text}"
        delta = (due - date.today()).days
        if delta > 1:
            return f"{delta} days until the deadline"
        if delta == 1:
            return "1 day until the deadline"
        if delta == 0:
            return "Deadline is today"
        days_past = abs(delta)
        return f"Deadline passed {days_past} day{'s' if days_past != 1 else ''} ago"

    def _build_stage_stepper(self, app: ApplicationRecord) -> ft.Control:
        step_accent = BRAND
        line_inactive = "#DDD3C8"
        circle_border = "#D5C9BC"
        active_idx = STAGES.index(app.stage) if app.stage in STAGES else 0

        circle_row_controls: list[ft.Control] = []
        label_row_controls: list[ft.Control] = []

        for i, stage in enumerate(STAGES):
            done_or_active = i <= active_idx
            is_current = i == active_idx

            if i > 0:
                seg_done = i <= active_idx
                circle_row_controls.append(
                    ft.Container(
                        expand=1,
                        height=1.5,
                        bgcolor=step_accent if seg_done else line_inactive,
                        margin=ft.Margin.symmetric(horizontal=6),
                    )
                )
                label_row_controls.append(ft.Container(expand=1))

            circle_row_controls.append(
                ft.Container(
                    width=28,
                    height=28,
                    border_radius=RADIUS_PILL,
                    bgcolor=step_accent if done_or_active else BG_CARD,
                    border=None if done_or_active else ft.Border.all(1.5, circle_border),
                    alignment=ft.Alignment(0, 0),
                    tooltip=f"Move to {stage}",
                    on_click=lambda _, st=stage: self._move_stage(app.id, st),
                    content=ft.Icon(ft.Icons.CHECK, size=15, color="#FFFFFF") if done_or_active else None,
                )
            )

            lbl_align = ft.Alignment(-1, 0) if i == 0 else (ft.Alignment(1, 0) if i == len(STAGES) - 1 else ft.Alignment(0, 0))
            lbl_w = 56 if i in (0, len(STAGES) - 1) else 84
            label_row_controls.append(
                ft.Container(
                    width=lbl_w,
                    alignment=lbl_align,
                    on_click=lambda _, st=stage: self._move_stage(app.id, st),
                    content=ft.Text(
                        stage,
                        size=12,
                        weight=ft.FontWeight.BOLD if is_current else ft.FontWeight.W_500,
                        color=TEXT_PRIMARY if is_current else TEXT_MUTED,
                        max_lines=1,
                    ),
                )
            )

        return ft.Column(
            spacing=6,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                ft.Row(spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER, controls=circle_row_controls),
                ft.Row(spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER, controls=label_row_controls),
            ],
        )

    def _build_detail_drawer(self, app: ApplicationRecord) -> ft.Control:
        step_accent = "#B85314"
        step_accent_hover = "#9E450F"
        field_bg = "#FBF8F3"
        deadline_bg = "#FCECD9"
        deadline_fg = "#9A4510"

        header_company = ft.Text(
            app.company or "Application",
            size=24,
            weight=ft.FontWeight.BOLD,
            color=TEXT_PRIMARY,
            max_lines=1,
            overflow=ft.TextOverflow.ELLIPSIS,
        )
        header_role = ft.Text(
            app.role or "Role",
            size=13.5,
            color=TEXT_MUTED,
            max_lines=2,
            overflow=ft.TextOverflow.ELLIPSIS,
        )

        def _update_field(attr: str, value: str) -> None:
            setattr(app, attr, value)
            if attr == "job_description":
                app.parsed_job_desc = None
            self.state.store.update(app)
            if attr == "company":
                header_company.value = value or "Application"
            elif attr == "role":
                header_role.value = value or "Role"

        def _commit_refresh(_) -> None:
            self._notify_shell()

        def _card_input(value: str, hint: str, on_change, on_blur=None) -> ft.Container:
            return ft.Container(
                height=42,
                bgcolor=field_bg,
                border=ft.Border.all(1, BORDER),
                border_radius=RADIUS_SM,
                padding=ft.Padding.symmetric(horizontal=12),
                alignment=ft.Alignment(-1, 0),
                content=ft.TextField(
                    value=value,
                    hint_text=hint,
                    dense=True,
                    border=ft.InputBorder.NONE,
                    filled=False,
                    content_padding=0,
                    color=TEXT_PRIMARY,
                    hint_style=ft.TextStyle(color=TEXT_MUTED, size=13),
                    text_style=ft.TextStyle(color=TEXT_PRIMARY, size=13.5),
                    on_change=on_change,
                    on_blur=on_blur,
                ),
            )

        company_tf = _card_input(
            app.company,
            "Company",
            on_change=lambda e: _update_field("company", e.control.value or ""),
            on_blur=_commit_refresh,
        )
        role_tf = _card_input(
            app.role,
            "Role",
            on_change=lambda e: _update_field("role", e.control.value or ""),
            on_blur=_commit_refresh,
        )
        date_tf = self._build_date_field(
            value=app.date_applied,
            placeholder="Not applied",
            help_text="Select date applied",
            bgcolor=field_bg,
            height=42,
            on_pick=lambda iso: (setattr(app, "date_applied", iso), self.state.store.update(app), self._notify_shell()),
        )
        deadline_tf = self._build_date_field(
            value=app.deadline,
            placeholder="No deadline",
            help_text="Select application deadline",
            bgcolor=field_bg,
            height=42,
            on_pick=lambda iso: (setattr(app, "deadline", iso), self.state.store.update(app), self._notify_shell()),
        )

        details_card_controls: list[ft.Control] = [
            ft.Row(
                spacing=12,
                controls=[
                    ft.Column(
                        expand=1,
                        spacing=5,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=[
                            ft.Text("Company", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                            company_tf,
                        ],
                    ),
                    ft.Column(
                        expand=1,
                        spacing=5,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=[
                            ft.Text("Role", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                            role_tf,
                        ],
                    ),
                ],
            ),
            ft.Row(
                spacing=12,
                controls=[
                    ft.Column(
                        expand=1,
                        spacing=5,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=[
                            ft.Text("Date applied", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                            date_tf,
                        ],
                    ),
                    ft.Column(
                        expand=1,
                        spacing=5,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=[
                            ft.Text("Deadline", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                            deadline_tf,
                        ],
                    ),
                ],
            ),
        ]

        countdown = self._deadline_countdown_text(app.deadline)
        if countdown:
            details_card_controls.append(
                ft.Container(
                    bgcolor=deadline_bg,
                    border_radius=RADIUS_SM,
                    padding=ft.Padding.symmetric(horizontal=12, vertical=9),
                    content=ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Icon(ft.Icons.SCHEDULE, size=15, color=deadline_fg),
                            ft.Text(
                                countdown,
                                size=12.5,
                                weight=ft.FontWeight.W_600,
                                color=deadline_fg,
                                expand=True,
                            ),
                        ],
                    ),
                )
            )

        details_section = ft.Column(
            spacing=12,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=details_card_controls,
        )

        def _micro_label(text: str) -> ft.Text:
            return ft.Text(
                text.upper(),
                size=11,
                weight=ft.FontWeight.BOLD,
                style=ft.TextStyle(color=TEXT_MUTED, letter_spacing=0.6),
            )

        resume_ready = app.resume is not None
        cl_ready = app.cover_letter is not None

        def _clean_doc_card(mode: Literal["resume", "cover_letter"], title: str, ready: bool, primary_gen: bool) -> ft.Container:
            if ready:
                trailing: ft.Control = ft.Row(
                    spacing=6,
                    tight=True,
                    controls=[
                        ft.Container(
                            border=ft.Border.all(1, BORDER),
                            border_radius=RADIUS_SM,
                            bgcolor=BG_CARD,
                            padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                            on_click=lambda _: self._export_doc(app, mode, "pdf"),
                            content=ft.Text("PDF", size=12, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                        ),
                        ft.Container(
                            border=ft.Border.all(1, BORDER),
                            border_radius=RADIUS_SM,
                            bgcolor=BG_CARD,
                            padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                            on_click=lambda _: self._export_doc(app, mode, "docx"),
                            content=ft.Text("DOCX", size=12, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                        ),
                    ],
                )
            else:
                trailing = ft.Button(
                    content="Generate",
                    disabled=bool(self.busy_message),
                    on_click=lambda _: self._generate_and_open(app, mode),
                    style=ft.ButtonStyle(
                        bgcolor=step_accent if primary_gen else deadline_bg,
                        color="#FFFFFF" if primary_gen else deadline_fg,
                        shape=ft.RoundedRectangleBorder(radius=RADIUS_SM),
                        padding=ft.Padding.symmetric(horizontal=14, vertical=8),
                        elevation=0,
                    ),
                )

            return ft.Container(
                bgcolor=field_bg,
                border=ft.Border.all(1, BORDER),
                border_radius=RADIUS_SM,
                padding=ft.Padding.symmetric(horizontal=14, vertical=12),
                on_click=(lambda _: self.on_open_builder(app, mode)) if ready else None,
                content=ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Column(
                            spacing=2,
                            expand=True,
                            controls=[
                                ft.Text(title, size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                                ft.Text(
                                    "Tailored · Edit" if ready else "Not created yet",
                                    size=12,
                                    color=TEXT_MUTED,
                                ),
                            ],
                        ),
                        trailing,
                    ],
                ),
            )

        def _toggle_jd(_):
            self._jd_expanded = not self._jd_expanded
            self._notify_shell()

        jd_box = ft.Container(
            bgcolor=field_bg,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_SM,
            padding=ft.Padding.symmetric(horizontal=12, vertical=10),
            content=ft.TextField(
                value=app.job_description,
                hint_text="Paste the posting here...",
                multiline=True,
                dense=True,
                min_lines=4,
                max_lines=16 if self._jd_expanded else 4,
                border=ft.InputBorder.NONE,
                filled=False,
                content_padding=0,
                text_style=ft.TextStyle(color=TEXT_PRIMARY, size=13, height=1.45),
                hint_style=ft.TextStyle(color=TEXT_MUTED, size=13),
                on_change=lambda e: _update_field("job_description", e.control.value or ""),
            ),
        )

        notes_box = ft.Container(
            bgcolor=field_bg,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_SM,
            padding=ft.Padding.symmetric(horizontal=12, vertical=10),
            content=ft.TextField(
                value=app.notes,
                hint_text="Contacts, referrals, interview prep...",
                multiline=True,
                dense=True,
                min_lines=3,
                max_lines=6,
                border=ft.InputBorder.NONE,
                filled=False,
                content_padding=0,
                text_style=ft.TextStyle(color=TEXT_PRIMARY, size=13, height=1.45),
                hint_style=ft.TextStyle(color=TEXT_MUTED, size=13),
                on_change=lambda e: _update_field("notes", e.control.value or ""),
            ),
        )

        header_company.size = 26
        header = ft.Container(
            padding=ft.Padding.only(left=28, right=24, top=24, bottom=18),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.START,
                controls=[
                    ft.Column(spacing=4, expand=True, controls=[header_company, header_role]),
                    ft.Row(
                        spacing=4,
                        tight=True,
                        controls=[
                            ft.Container(
                                width=32,
                                height=32,
                                border_radius=RADIUS_SM,
                                alignment=ft.Alignment(0, 0),
                                tooltip="Delete application",
                                on_click=lambda _: self._delete_app(app.id),
                                content=ft.Icon(ft.Icons.DELETE_OUTLINE, size=18, color=TEXT_MUTED),
                            ),
                            ft.Container(
                                width=32,
                                height=32,
                                border_radius=RADIUS_SM,
                                alignment=ft.Alignment(0, 0),
                                tooltip="Close",
                                on_click=lambda _: self._close_drawers(),
                                content=ft.Icon(ft.Icons.CLOSE, size=20, color=TEXT_SECONDARY),
                            ),
                        ],
                    ),
                ],
            ),
        )

        scroll_body = ft.Container(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=28, vertical=18),
            content=ft.Column(
                expand=True,
                scroll=ft.ScrollMode.AUTO,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                spacing=18,
                controls=[
                    self._build_stage_stepper(app),
                    details_section,
                    ft.Column(
                        spacing=8,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=[
                            _micro_label("Documents"),
                            _clean_doc_card("resume", "Resume", resume_ready, True),
                            _clean_doc_card("cover_letter", "Cover letter", cl_ready, False),
                        ],
                    ),
                    ft.Column(
                        spacing=8,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    _micro_label("Job description"),
                                    ft.Container(
                                        on_click=_toggle_jd,
                                        content=ft.Text(
                                            "Show less" if self._jd_expanded else "Show full",
                                            size=12,
                                            weight=ft.FontWeight.W_600,
                                            color=deadline_fg,
                                        ),
                                    ),
                                ],
                            ),
                            jd_box,
                        ],
                    ),
                    ft.Column(
                        spacing=8,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=[
                            _micro_label("Notes"),
                            notes_box,
                        ],
                    ),
                ],
            ),
        )

        next_stage_map: dict[StageType, tuple[str, Optional[StageType]]] = {
            "Saved": ("Mark as applied", "Applied"),
            "Applied": ("Move to interviewing", "Interviewing"),
            "Interviewing": ("Mark as offer", "Offer"),
            "Offer": ("Offer received", None),
        }
        cta_label, next_stage = next_stage_map.get(app.stage, ("Mark as applied", "Applied"))

        footer = ft.Container(
            padding=ft.Padding.only(left=28, right=28, top=16, bottom=22),
            content=ft.Column(
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Button(
                        content=cta_label,
                        height=48,
                        disabled=(next_stage is None),
                        on_click=(lambda _, ns=next_stage: self._move_stage(app.id, ns)) if next_stage else None,
                        style=ft.ButtonStyle(
                            bgcolor={
                                ft.ControlState.DEFAULT: step_accent,
                                ft.ControlState.HOVERED: step_accent_hover,
                                ft.ControlState.DISABLED: SUCCESS_BG,
                            },
                            color={
                                ft.ControlState.DEFAULT: "#FFFFFF",
                                ft.ControlState.DISABLED: SUCCESS,
                            },
                            text_style=ft.TextStyle(size=14.5, weight=ft.FontWeight.W_600),
                            shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
                            elevation=0,
                        ),
                    ),
                    ft.Container(
                        alignment=ft.Alignment(0, 0),
                        padding=ft.Padding.symmetric(vertical=4),
                        on_click=lambda _: self._close_drawers(),
                        content=ft.Text("Close", size=13, weight=ft.FontWeight.W_500, color=TEXT_SECONDARY),
                    ),
                ],
            ),
        )

        return ft.Column(
            expand=True,
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                header,
                ft.Divider(height=1, color=BORDER),
                scroll_body,
                ft.Divider(height=1, color=BORDER),
                footer,
            ],
        )

    def _format_picker_date(self, val: str) -> str:
        text = (val or "").strip()
        if not text:
            return ""
        try:
            return datetime.strptime(text[:10], "%Y-%m-%d").strftime("%b %d, %Y")
        except ValueError:
            return text

    def _open_date_picker(
        self,
        current_value: str,
        help_text: str,
        on_pick: Callable[[str], None],
    ) -> None:
        initial: date = date.today()
        if current_value.strip():
            try:
                initial = datetime.strptime(current_value.strip()[:10], "%Y-%m-%d").date()
            except ValueError:
                pass

        def _handle_change(e: ft.ControlEvent) -> None:
            picked = e.control.value
            if picked is None:
                return
            iso = picked.strftime("%Y-%m-%d") if hasattr(picked, "strftime") else str(picked)[:10]
            on_pick(iso)

        picker = ft.DatePicker(
            value=initial,
            first_date=date(2020, 1, 1),
            last_date=date(2035, 12, 31),
            help_text=help_text,
            on_change=_handle_change,
        )
        self.page.show_dialog(picker)

    def _build_date_field(
        self,
        value: str,
        placeholder: str,
        help_text: str,
        on_pick: Callable[[str], None],
        bgcolor: str = BG_CARD,
        height: int = 44,
    ) -> ft.Container:
        formatted = self._format_picker_date(value)
        has_val = bool(formatted)
        return ft.Container(
            height=height,
            bgcolor=bgcolor,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_SM,
            padding=ft.Padding.symmetric(horizontal=12),
            on_click=lambda _: self._open_date_picker(value, help_text, on_pick),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text(
                        formatted if has_val else placeholder,
                        size=13.5,
                        color=TEXT_PRIMARY if has_val else TEXT_MUTED,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                        expand=True,
                    ),
                    ft.IconButton(
                        icon=ft.Icons.CLOSE,
                        icon_size=14,
                        icon_color=TEXT_MUTED,
                        tooltip="Clear date",
                        padding=0,
                        width=20,
                        height=20,
                        on_click=lambda _: on_pick(""),
                    )
                    if has_val
                    else ft.Icon(ft.Icons.CALENDAR_TODAY_OUTLINED, size=15, color=TEXT_MUTED),
                ],
            ),
        )

    def _build_doc_card(
        self,
        app: ApplicationRecord,
        mode: Literal["resume", "cover_letter"],
        badge_text: str,
        title: str,
        subtitle: str,
        ready: bool,
        primary_generate: bool = True,
    ) -> ft.Container:
        if ready:
            trailing: ft.Control = ft.Row(
                spacing=6,
                tight=True,
                controls=[
                    soft_button("PDF", on_click=lambda _: self._export_doc(app, mode, "pdf")),
                    outline_button("DOCX", on_click=lambda _: self._export_doc(app, mode, "docx")),
                ],
            )
        else:
            btn_fn = primary_button if primary_generate else soft_button
            trailing = btn_fn(
                "Generate",
                disabled=bool(self.busy_message),
                on_click=lambda _: self._generate_and_open(app, mode),
            )

        return ft.Container(
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_MD,
            padding=ft.Padding.symmetric(horizontal=14, vertical=12),
            bgcolor=BG_CARD,
            on_click=(lambda _: self.on_open_builder(app, mode)) if ready else None,
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(
                        spacing=12,
                        expand=True,
                        controls=[
                            ft.Container(
                                width=38,
                                height=38,
                                border_radius=RADIUS_SM,
                                bgcolor=BG_TINT if ready else BG_SUBTLE,
                                alignment=ft.Alignment(0, 0),
                                content=ft.Text(
                                    badge_text,
                                    size=11,
                                    weight=ft.FontWeight.BOLD,
                                    color=ACCENT_DARK if ready else TEXT_MUTED,
                                ),
                            ),
                            ft.Column(
                                spacing=2,
                                expand=True,
                                controls=[
                                    ft.Text(title, size=13.5, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                                    ft.Text(subtitle, size=11.5, color=TEXT_MUTED),
                                ],
                            ),
                        ],
                    ),
                    trailing,
                ],
            ),
        )

    def _generate_and_open(self, app: ApplicationRecord, mode: Literal["resume", "cover_letter"]) -> None:
        self._set_progress("Preparing document generator...")

        def _worker():
            try:
                if mode == "resume":
                    _, msg, _ = self.state.generate_resume_for_app(app, on_progress=self._set_progress)
                else:
                    _, msg, _ = self.state.generate_cover_letter_for_app(app, on_progress=self._set_progress)
                self.busy_message = None
                self.on_open_builder(app, mode)
                self.show_snack(msg, False)
            except Exception as exc:
                self.busy_message = None
                self.refresh()
                self.safe_update()
                self.show_snack(f"Generation failed: {exc}", True)

        threading.Thread(target=_worker, daemon=True).start()

    def _export_doc(self, app: ApplicationRecord, mode: Literal["resume", "cover_letter"], fmt: Literal["pdf", "docx"]) -> None:
        try:
            out = self.state.export_pdf(app, mode) if fmt == "pdf" else self.state.export_docx(app, mode)
            self.show_snack(
                f"Exported {out}",
                False,
                action_label="Show in Finder",
                on_action=lambda p=out: self.state.reveal_in_finder(p),
            )
        except Exception as exc:
            self.show_snack(f"Export failed: {exc}", True)

    # ---- New Application Wizard (Pages 5 & 6) ----

    def _open_wizard(self, step: int, default_stage: StageType = "Saved") -> None:
        self.selected_app_id = None
        self.wizard_step = step
        self.wiz_jd = ""
        self.wiz_company = ""
        self.wiz_role = ""
        self.wiz_deadline = ""
        self.wiz_stage = default_stage
        self.wiz_parsed_from_posting = False
        self.wiz_used_ai = False
        self.wiz_parsed_desc = None
        self._notify_shell()

    def _build_wizard_step1(self) -> ft.Control:
        step_accent = "#B85314"
        step_accent_hover = "#9E450F"

        header = ft.Container(
            padding=ft.Padding.only(left=28, right=24, top=24, bottom=18),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.START,
                controls=[
                    ft.Column(
                        spacing=4,
                        expand=True,
                        controls=[
                            ft.Text("Step 1 of 2", size=12.5, color=TEXT_SECONDARY),
                            ft.Text("Add a job posting", size=26, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                            ft.Text(
                                "We'll read the company, role and deadline for you.",
                                size=13.5,
                                color=TEXT_SECONDARY,
                            ),
                        ],
                    ),
                    ft.Container(
                        width=32,
                        height=32,
                        border_radius=RADIUS_SM,
                        alignment=ft.Alignment(0, 0),
                        tooltip="Close",
                        on_click=lambda _: self._close_drawers(),
                        content=ft.Icon(ft.Icons.CLOSE, size=20, color=TEXT_SECONDARY),
                    ),
                ],
            ),
        )

        jd_area = ft.Container(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=28, vertical=18),
            content=ft.TextField(
                value=self.wiz_jd,
                hint_text="Paste the job posting here...",
                multiline=True,
                expand=True,
                border=ft.InputBorder.NONE,
                filled=False,
                content_padding=0,
                text_vertical_align=ft.VerticalAlignment.START,
                text_style=ft.TextStyle(color=TEXT_PRIMARY, size=14.5, height=1.5),
                hint_style=ft.TextStyle(color=TEXT_MUTED, size=14.5),
                on_change=lambda e: setattr(self, "wiz_jd", e.control.value or ""),
            ),
        )

        footer = ft.Container(
            padding=ft.Padding.only(left=28, right=28, top=18, bottom=22),
            content=ft.Column(
                spacing=12,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Button(
                        content="Continue",
                        height=48,
                        disabled=bool(self.busy_message),
                        on_click=lambda _: self._wizard_parse_and_next(),
                        style=ft.ButtonStyle(
                            bgcolor={
                                ft.ControlState.DEFAULT: step_accent,
                                ft.ControlState.HOVERED: step_accent_hover,
                                ft.ControlState.DISABLED: BORDER_STRONG,
                            },
                            color="#FFFFFF",
                            text_style=ft.TextStyle(size=14.5, weight=ft.FontWeight.W_600),
                            shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
                            elevation=0,
                        ),
                    ),
                    ft.Container(
                        alignment=ft.Alignment(0, 0),
                        padding=ft.Padding.symmetric(vertical=4),
                        on_click=lambda _: self._wizard_manual(),
                        content=ft.Text(
                            "Enter details manually",
                            size=13,
                            weight=ft.FontWeight.W_500,
                            color=TEXT_SECONDARY,
                        ),
                    ),
                ],
            ),
        )

        return ft.Column(
            expand=True,
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                header,
                ft.Divider(height=1, color=BORDER),
                jd_area,
                ft.Divider(height=1, color=BORDER),
                footer,
            ],
        )

    def _wizard_manual(self) -> None:
        self.wiz_parsed_from_posting = False
        self.wiz_used_ai = False
        self.wiz_parsed_desc = None
        self.wizard_step = 2
        self._notify_shell()

    def _wizard_parse_and_next(self) -> None:
        if not self.wiz_jd.strip():
            self._wizard_manual()
            return

        self._set_progress("Reading job posting...")

        def _worker():
            company, role, deadline, parsed_dict, used_ai = self.state.parse_job_description(
                self.wiz_jd,
                on_progress=self._set_progress,
            )
            self.wiz_company = company
            self.wiz_role = role
            self.wiz_deadline = deadline
            self.wiz_parsed_desc = parsed_dict
            self.wiz_used_ai = used_ai
            self.wiz_parsed_from_posting = bool(company or role)
            self.busy_message = None
            self.wizard_step = 2
            self._notify_shell()

        threading.Thread(target=_worker, daemon=True).start()

    def _build_wizard_step2(self) -> ft.Control:
        step_accent = "#B85314"
        step_accent_hover = "#9E450F"
        field_bg = "#FBF8F3"

        stage_pills = ft.Row(
            spacing=8,
            controls=[
                ft.Container(
                    expand=1,
                    bgcolor=step_accent if self.wiz_stage == s else BG_CARD,
                    border=ft.Border.all(1, step_accent if self.wiz_stage == s else BORDER),
                    border_radius=RADIUS_SM,
                    padding=ft.Padding.symmetric(vertical=9),
                    alignment=ft.Alignment(0, 0),
                    on_click=lambda _, st=s: self._set_wiz_stage(st),
                    content=ft.Text(
                        s,
                        size=12.5,
                        weight=ft.FontWeight.W_600,
                        color="#FFFFFF" if self.wiz_stage == s else TEXT_SECONDARY,
                    ),
                )
                for s in STAGES
            ],
        )

        header = ft.Container(
            padding=ft.Padding.only(left=28, right=24, top=24, bottom=18),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.START,
                controls=[
                    ft.Column(
                        spacing=4,
                        expand=True,
                        controls=[
                            ft.Text("Step 2 of 2", size=12.5, color=TEXT_SECONDARY),
                            ft.Text("Check the details", size=26, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                        ],
                    ),
                    ft.Container(
                        width=32,
                        height=32,
                        border_radius=RADIUS_SM,
                        alignment=ft.Alignment(0, 0),
                        tooltip="Close",
                        on_click=lambda _: self._close_drawers(),
                        content=ft.Icon(ft.Icons.CLOSE, size=20, color=TEXT_SECONDARY),
                    ),
                ],
            ),
        )

        scroll_body = ft.Container(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=28, vertical=18),
            content=ft.Column(
                expand=True,
                scroll=ft.ScrollMode.AUTO,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                spacing=16,
                controls=[
                    ft.Row(
                        spacing=12,
                        controls=[
                            ft.Column(
                                expand=1,
                                spacing=5,
                                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                                controls=[
                                    ft.Text("Company", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                                    ft.TextField(
                                        value=self.wiz_company,
                                        hint_text="e.g. Chase",
                                        dense=True,
                                        height=42,
                                        bgcolor=field_bg,
                                        color=TEXT_PRIMARY,
                                        border_color=BORDER,
                                        focused_border_color=ACCENT,
                                        border_radius=RADIUS_SM,
                                        content_padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                                        on_change=lambda e: setattr(self, "wiz_company", e.control.value or ""),
                                    ),
                                ],
                            ),
                            ft.Column(
                                expand=1,
                                spacing=5,
                                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                                controls=[
                                    ft.Text("Role", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                                    ft.TextField(
                                        value=self.wiz_role,
                                        hint_text="e.g. Data Scientist",
                                        dense=True,
                                        height=42,
                                        bgcolor=field_bg,
                                        color=TEXT_PRIMARY,
                                        border_color=BORDER,
                                        focused_border_color=ACCENT,
                                        border_radius=RADIUS_SM,
                                        content_padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                                        on_change=lambda e: setattr(self, "wiz_role", e.control.value or ""),
                                    ),
                                ],
                            ),
                        ],
                    ),
                    ft.Column(
                        spacing=5,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=[
                            ft.Text("Deadline", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                            self._build_date_field(
                                value=self.wiz_deadline,
                                placeholder="Add a deadline",
                                help_text="Select application deadline",
                                bgcolor=field_bg,
                                height=42,
                                on_pick=lambda iso: (setattr(self, "wiz_deadline", iso), self._notify_shell()),
                            ),
                            ft.Text(
                                "We couldn't find a deadline in the posting. Add one and we'll remind you before it passes."
                                if not self.wiz_deadline
                                else "Deadline saved.",
                                size=11.5,
                                color=TEXT_MUTED,
                            ),
                        ],
                    ),
                    ft.Column(
                        spacing=6,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=[
                            ft.Text("Stage", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                            stage_pills,
                        ],
                    ),
                    ft.Column(
                        spacing=5,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=[
                            ft.Text("Job description", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                            ft.Container(
                                bgcolor=field_bg,
                                border=ft.Border.all(1, BORDER),
                                border_radius=RADIUS_SM,
                                padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                                content=ft.TextField(
                                    value=self.wiz_jd,
                                    hint_text="Paste the job posting here...",
                                    multiline=True,
                                    dense=True,
                                    min_lines=4,
                                    max_lines=7,
                                    border=ft.InputBorder.NONE,
                                    filled=False,
                                    content_padding=0,
                                    text_style=ft.TextStyle(color=TEXT_PRIMARY, size=13, height=1.45),
                                    hint_style=ft.TextStyle(color=TEXT_MUTED, size=13),
                                    on_change=lambda e: setattr(self, "wiz_jd", e.control.value or ""),
                                ),
                            ),
                        ],
                    ),
                ],
            ),
        )

        footer = ft.Container(
            padding=ft.Padding.only(left=28, right=28, top=16, bottom=22),
            content=ft.Column(
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Button(
                        content="Save and build resume",
                        height=48,
                        disabled=bool(self.busy_message),
                        on_click=lambda _: self._save_wizard(build_resume=True),
                        style=ft.ButtonStyle(
                            bgcolor={
                                ft.ControlState.DEFAULT: step_accent,
                                ft.ControlState.HOVERED: step_accent_hover,
                                ft.ControlState.DISABLED: BORDER_STRONG,
                            },
                            color="#FFFFFF",
                            text_style=ft.TextStyle(size=14.5, weight=ft.FontWeight.W_600),
                            shape=ft.RoundedRectangleBorder(radius=RADIUS_MD),
                            elevation=0,
                        ),
                    ),
                    ft.Row(
                        alignment=ft.MainAxisAlignment.CENTER,
                        spacing=20,
                        controls=[
                            ft.Container(
                                padding=ft.Padding.symmetric(vertical=4, horizontal=8),
                                on_click=(lambda _: self._save_wizard(build_resume=False)) if not self.busy_message else None,
                                content=ft.Text("Save for later", size=13, weight=ft.FontWeight.W_500, color=TEXT_SECONDARY),
                            ),
                            ft.Container(
                                padding=ft.Padding.symmetric(vertical=4, horizontal=8),
                                on_click=lambda _: self._back_to_step1(),
                                content=ft.Text("Back", size=13, weight=ft.FontWeight.W_500, color=TEXT_MUTED),
                            ),
                        ],
                    ),
                ],
            ),
        )

        return ft.Column(
            expand=True,
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                header,
                ft.Divider(height=1, color=BORDER),
                scroll_body,
                ft.Divider(height=1, color=BORDER),
                footer,
            ],
        )

    def _set_wiz_stage(self, stage: StageType) -> None:
        self.wiz_stage = stage
        self._notify_shell()

    def _back_to_step1(self) -> None:
        self.wizard_step = 1
        self._notify_shell()

    def _save_wizard(self, build_resume: bool) -> None:
        if not self.wiz_company.strip():
            self.show_snack("Please enter a company name.", True)
            return

        record = ApplicationRecord(
            id=make_id("app"),
            company=self.wiz_company.strip(),
            role=self.wiz_role.strip() or "Role",
            stage=self.wiz_stage,
            date_applied=date.today().isoformat() if self.wiz_stage != "Saved" else "",
            deadline=self.wiz_deadline.strip(),
            job_description=self.wiz_jd.strip(),
            parsed_job_desc=self.wiz_parsed_desc,
        )
        self.state.store.add(record)

        if not build_resume:
            self.wizard_step = None
            self._notify_shell()
            self.show_snack(f"Saved {record.company} ({record.role}).", False)
            return

        self.wizard_step = None
        self._generate_and_open(record, "resume")
