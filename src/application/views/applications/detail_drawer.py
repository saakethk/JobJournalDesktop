"""Application detail slide-over drawer, date pickers, and document actions."""

from __future__ import annotations

from datetime import date, datetime
from typing import (
    Callable,
    Literal,
    Optional,
)

import flet as ft

from ....backend import (
    STAGES,
    ApplicationRecord,
    StageType,
)
from ...ui.async_util import run_bg
from ...ui.components import (
    format_picker_date,
    open_date_picker,
    outline_button,
    primary_button,
    show_error_dialog,
    soft_button,
)
from ...ui.tokens import (
    ACCENT_DARK,
    BG_CARD,
    BG_SUBTLE,
    BG_TINT,
    BORDER,
    BRAND,
    RADIUS_MD,
    RADIUS_PILL,
    RADIUS_SM,
    SUCCESS,
    SUCCESS_BG,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)


from .drawer_widgets import (
    build_date_field,
    build_stage_stepper,
    deadline_countdown_text,
    wrap_drawer,
)


class DetailDrawerMixin:
    def _wrap_drawer(
        self,
        panel: ft.Control,
        on_dismiss,
        bgcolor: str = BG_CARD,
        padding: int = 26,
    ) -> ft.Control:
        return wrap_drawer(
            panel,
            on_dismiss,
            dismiss_enabled=not self.busy_message,
            bgcolor=bgcolor,
            padding=padding,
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

    def _delete_app(self, app_id: str) -> None:
        self.state.delete_application(app_id)
        if self.selected_app_id == app_id:
            self.selected_app_id = None
        self._notify_shell()
        self.show_snack("Application deleted.", False)

    def _deadline_countdown_text(self, deadline_str: str) -> Optional[str]:
        return deadline_countdown_text(deadline_str)

    def _build_stage_stepper(self, app: ApplicationRecord) -> ft.Control:
        return build_stage_stepper(app, self._move_stage)

    def _build_detail_drawer(self, app: ApplicationRecord) -> ft.Control:
        step_accent = BRAND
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
            self.state.update_application(app)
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
            on_pick=lambda iso: (setattr(app, "date_applied", iso), self.state.update_application(app), self._notify_shell()),
        )
        deadline_tf = self._build_date_field(
            value=app.deadline,
            placeholder="No deadline",
            help_text="Select application deadline",
            bgcolor=field_bg,
            height=42,
            on_pick=lambda iso: (setattr(app, "deadline", iso), self.state.update_application(app), self._notify_shell()),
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
            generating = bool(self.is_generating_doc and self.is_generating_doc(app.id, mode))
            if ready:
                subtitle = "Tailored · Edit"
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
            elif generating:
                subtitle = "Generating..."
                trailing = ft.Row(
                    spacing=8,
                    tight=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Container(
                            width=16,
                            height=16,
                            alignment=ft.Alignment(0, 0),
                            content=ft.ProgressRing(width=14, height=14, stroke_width=2, color=step_accent),
                        ),
                        ft.Text("Generating...", size=12, weight=ft.FontWeight.W_500, color=TEXT_MUTED),
                    ],
                )
            else:
                subtitle = "Not created yet"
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
                                    subtitle,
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

        if self._last_detail_app_id != app.id:
            self._detail_scroll = ft.Column(
                key=f"app_detail_scroll_{app.id}",
                expand=True,
                scroll=ft.ScrollMode.AUTO,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                spacing=18,
                controls=[],
            )
            self._last_detail_app_id = app.id
        self._detail_scroll.controls = [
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
        ]
        scroll_body = ft.Container(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=28, vertical=18),
            content=self._detail_scroll,
        )

        next_stage_map: dict[StageType, tuple[str, Optional[StageType]]] = {
            "Saved": ("Mark as applied", "Applied"),
            "Applied": ("Move to interviewing", "Interviewing"),
            "Interviewing": ("Mark as offer", "Offer"),
            "Offer": ("Offer received", None),
            "Rejected": ("Restore to applied", "Applied"),
        }
        cta_label, next_stage = next_stage_map.get(app.stage, ("Mark as applied", "Applied"))

        secondary_actions: list[ft.Control] = []
        if app.stage != "Rejected":
            secondary_actions.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                    on_click=lambda _: (
                        self._move_stage(app.id, "Rejected"),
                        self._close_drawers(),
                        self.show_snack(f"Moved {app.company or app.role} to Rejected.", False),
                    ),
                    content=ft.Text("Mark rejected", size=13, weight=ft.FontWeight.W_500, color=TEXT_MUTED),
                )
            )
        secondary_actions.append(
            ft.Container(
                padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                on_click=lambda _: self._close_drawers(),
                content=ft.Text("Close", size=13, weight=ft.FontWeight.W_500, color=TEXT_SECONDARY),
            )
        )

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
                    ft.Row(
                        alignment=ft.MainAxisAlignment.CENTER,
                        spacing=16,
                        controls=secondary_actions,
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
        return format_picker_date(val)

    def _open_date_picker(
        self,
        current_value: str,
        help_text: str,
        on_pick: Callable[[str], None],
    ) -> None:
        open_date_picker(self.page, current_value, help_text, on_pick, first_date=date(2020, 1, 1))

    def _build_date_field(
        self,
        value: str,
        placeholder: str,
        help_text: str,
        on_pick: Callable[[str], None],
        bgcolor: str = BG_CARD,
        height: int = 44,
    ) -> ft.Container:
        return build_date_field(
            value,
            placeholder,
            on_open_picker=lambda: self._open_date_picker(value, help_text, on_pick),
            on_clear=lambda: on_pick(""),
            bgcolor=bgcolor,
            height=height,
        )

    def _generate_and_open(self, app: ApplicationRecord, mode: Literal["resume", "cover_letter"]) -> None:
        if not self.state.has_api_key():
            if self.on_require_ai:
                self.on_require_ai()
            else:
                self.show_snack("Connect an AI model in Settings first.", True)
            return

        self.selected_app_id = None
        self.busy_message = None
        self._notify_shell()

        if self.on_generate_doc is not None:
            self.on_generate_doc(app, mode)
            return

        def _work() -> str:
            if mode == "resume":
                _, msg, _ = self.state.generate_resume(app, on_progress=self._set_progress)
            else:
                _, msg, _ = self.state.generate_cover_letter(app, on_progress=self._set_progress)
            return msg

        def _on_done(msg: str) -> None:
            self.busy_message = None
            self.on_open_builder(app, mode)
            self.show_snack(msg, False)

        def _on_error(exc: Exception) -> None:
            self.busy_message = None
            self.refresh()
            self.safe_update()
            show_error_dialog(
                self.page,
                f"Could not generate {'resume' if mode == 'resume' else 'cover letter'}",
                str(exc),
            )

        run_bg(self.page, _work, on_done=_on_done, on_error=_on_error)

    def _export_doc(self, app: ApplicationRecord, mode: Literal["resume", "cover_letter"], fmt: Literal["pdf", "docx"]) -> None:
        if self.on_export_doc is not None:
            self.on_export_doc(app, mode, fmt)
            return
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
