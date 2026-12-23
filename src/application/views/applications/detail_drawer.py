"""Application detail slide-over drawer, date pickers, and document actions."""

from __future__ import annotations

from datetime import date, datetime
import threading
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

EMPTY_HINTS: dict[StageType, str] = {
    "Saved": "Found a role you like?\nPaste the posting to save it for later.",
    "Applied": "No applications here yet.\nMove a card when you apply.",
    "Interviewing": "Move a card here when\nyou get an interview.",
    "Offer": "Offers land here. Fingers\ncrossed.",
}


class DetailDrawerMixin:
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

    def _delete_app(self, app_id: str) -> None:
        self.state.delete_application(app_id)
        if self.selected_app_id == app_id:
            self.selected_app_id = None
        self._notify_shell()
        self.show_snack("Application deleted.", False)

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
        active_idx = STAGES.index(app.stage) if app.stage in STAGES else -1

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
        if not self.state.has_api_key():
            if self.on_require_ai:
                self.on_require_ai()
            else:
                self.show_snack("Connect an AI model in Settings first.", True)
            return
        self._set_progress("Preparing document generator...")

        def _worker():
            try:
                if mode == "resume":
                    _, msg, _ = self.state.generate_resume(app, on_progress=self._set_progress)
                else:
                    _, msg, _ = self.state.generate_cover_letter(app, on_progress=self._set_progress)
                self.busy_message = None
                self.on_open_builder(app, mode)
                self.show_snack(msg, False)
            except Exception as exc:
                self.busy_message = None
                self.refresh()
                self.safe_update()
                show_error_dialog(
                    self.page,
                    f"Could not generate {'resume' if mode == 'resume' else 'cover letter'}",
                    str(exc),
                )

        threading.Thread(target=_worker, daemon=True).start()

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
