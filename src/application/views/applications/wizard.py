"""Two-step New Application wizard drawer."""

from __future__ import annotations

from datetime import date
import threading

import flet as ft

from ....backend import (
    STAGES,
    ApplicationRecord,
    StageType,
    make_id,
)
from ...ui.components import show_error_dialog
from ...ui.tokens import (
    ACCENT,
    BG_CARD,
    BORDER,
    BORDER_STRONG,
    RADIUS_MD,
    RADIUS_SM,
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


class WizardMixin:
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
        self._last_parsed_jd = ""
        self._notify_shell()
        if step == 1 and self.state.has_api_key():
            if hasattr(self.page, "run_thread"):
                self.page.run_thread(self.state.warmup_llm)
            else:
                threading.Thread(target=self.state.warmup_llm, daemon=True).start()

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
        raw_jd = self.wiz_jd.strip()
        if not raw_jd:
            self._wizard_manual()
            return
        if raw_jd == self._last_parsed_jd and self.wiz_parsed_desc is not None:
            self.wizard_step = 2
            self._notify_shell()
            return
        if not self.state.has_api_key():
            if self.on_require_ai:
                self.on_require_ai()
            else:
                self.show_snack("Connect an AI model in Settings first.", True)
            return

        self._set_progress("Parsing job posting with AI...")

        def _worker():
            try:
                company, role, deadline, parsed_dict, used_ai = self.state.parse_job_description(raw_jd)
                self.wiz_company = company
                self.wiz_role = role
                self.wiz_deadline = deadline
                self.wiz_parsed_desc = parsed_dict
                self.wiz_used_ai = used_ai
                self.wiz_parsed_from_posting = bool(company or role)
                self._last_parsed_jd = raw_jd
                self.busy_message = None
                self.wizard_step = 2
                self._notify_shell()
            except Exception as exc:
                self.busy_message = None
                self._notify_shell()
                show_error_dialog(self.page, "Could not parse job posting", str(exc))

        if hasattr(self.page, "run_thread"):
            self.page.run_thread(_worker)
        else:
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

        if build_resume and not self.state.has_api_key():
            if self.on_require_ai:
                self.on_require_ai()
            else:
                self.show_snack("Connect an AI model in Settings first.", True)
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
        self.state.create_application(record)

        if not build_resume:
            self.wizard_step = None
            self._notify_shell()
            self.show_snack(f"Saved {record.company} ({record.role}).", False)
            return

        self.wizard_step = None
        self._generate_and_open(record, "resume")
