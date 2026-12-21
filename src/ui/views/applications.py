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
        self.selected_app_id: Optional[str] = None
        self.wizard_step: Optional[int] = None
        self.busy_message: Optional[str] = None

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

    def refresh(self) -> None:
        apps = self.state.store.applications
        applied_count = sum(1 for a in apps if a.stage in ("Applied", "Interviewing", "Offer"))
        interview_count = sum(1 for a in apps if a.stage in ("Interviewing", "Offer"))

        search_box = ft.TextField(
            value=self.search_query,
            hint_text="Search company or role",
            prefix_icon=ft.Icons.SEARCH,
            suffix=(
                ft.IconButton(
                    icon=ft.Icons.CLOSE,
                    icon_size=16,
                    icon_color=TEXT_MUTED,
                    on_click=lambda _: self._clear_search(),
                )
                if self.search_query
                else None
            ),
            width=265,
            height=40,
            bgcolor=BG_CARD,
            color=TEXT_PRIMARY,
            border_color=BORDER,
            focused_border_color=ACCENT,
            border_radius=RADIUS_SM,
            text_size=13.5,
            content_padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            on_change=self._on_search_change,
        )

        header = ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Column(
                    spacing=2,
                    controls=[
                        ft.Text("Applications", size=28, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                        ft.Text(
                            f"{applied_count} applied · {interview_count} interviews so far",
                            size=13.5,
                            color=TEXT_MUTED,
                        ),
                    ],
                ),
                ft.Row(
                    spacing=12,
                    controls=[
                        search_box,
                        primary_button("+ New application", on_click=lambda _: self._open_wizard(1)),
                    ],
                ),
            ],
        )

        q = self.search_query.strip().lower()
        filtered = [
            a for a in apps
            if not q or q in a.company.lower() or q in a.role.lower()
        ]

        columns = ft.Row(
            spacing=16,
            expand=True,
            vertical_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[self._build_column(stage, [a for a in filtered if a.stage == stage]) for stage in STAGES],
        )

        board = ft.Container(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=32, vertical=26),
            content=ft.Column(
                spacing=22,
                expand=True,
                controls=[header, columns],
            ),
        )

        self.root.content = board

    def get_overlays(self) -> list[ft.Control]:
        """Returns full-window overlays (drawers and progress modal) to render above the sidebar."""
        layers: list[ft.Control] = []
        if self.selected_app_id is not None:
            app = self.state.store.get(self.selected_app_id)
            if app is not None:
                layers.append(self._wrap_drawer(self._build_detail_drawer(app), on_dismiss=self._close_drawers))
        if self.wizard_step is not None:
            content = self._build_wizard_step1() if self.wizard_step == 1 else self._build_wizard_step2()
            layers.append(self._wrap_drawer(content, on_dismiss=self._close_drawers))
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
                        ft.ProgressRing(color=ACCENT, stroke_width=3, width=34, height=34),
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
        self.refresh()
        self.safe_update()

    def _clear_search(self) -> None:
        self.search_query = ""
        self.refresh()
        self.safe_update()

    def _build_column(self, stage: StageType, items: list[ApplicationRecord]) -> ft.Container:
        col_header_left = ft.Row(
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Text(stage, size=14, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                ft.Container(
                    content=ft.Text(str(len(items)), size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                    bgcolor=BG_CARD,
                    border_radius=RADIUS_PILL,
                    padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                ),
            ],
        )

        col_header_controls: list[ft.Control] = [col_header_left]
        if stage == "Saved":
            col_header_controls.append(
                ft.IconButton(
                    icon=ft.Icons.ADD,
                    icon_color=ACCENT_DARK,
                    icon_size=18,
                    tooltip="Save a new role",
                    on_click=lambda _: self._open_wizard(1, default_stage="Saved"),
                )
            )

        col_header = ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=col_header_controls,
        )

        if not items:
            body: ft.Control = ft.Container(
                content=ft.Text(
                    EMPTY_HINTS[stage],
                    size=12.5,
                    color=TEXT_MUTED,
                    text_align=ft.TextAlign.CENTER,
                ),
                border=ft.Border.all(1, BORDER_STRONG),
                border_radius=RADIUS_MD,
                padding=ft.Padding.symmetric(horizontal=16, vertical=26),
                alignment=ft.Alignment(0, 0),
                on_click=(lambda _: self._open_wizard(1, default_stage="Saved")) if stage == "Saved" else None,
            )
        else:
            body = ft.Column(
                spacing=10,
                scroll=ft.ScrollMode.AUTO,
                expand=True,
                controls=[self._build_card(app) for app in items],
            )

        return ft.Container(
            expand=1,
            bgcolor=BG_COLUMN,
            border_radius=RADIUS_LG,
            padding=14,
            content=ft.Column(
                spacing=12,
                expand=True,
                controls=[col_header, body],
            ),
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
        badges: list[ft.Control] = []
        if app.resume:
            badges.append(pill_badge("Resume", bgcolor=BG_TINT, color=ACCENT_DARK, size=10.5))
        if app.cover_letter:
            badges.append(pill_badge("CL", bgcolor=SUCCESS_BG, color=SUCCESS, size=10.5))
        if app.deadline_label():
            badges.append(pill_badge(app.deadline_label(), bgcolor=BG_SUBTLE, color=TEXT_SECONDARY, size=10.5))

        return ft.Container(
            bgcolor=BG_CARD,
            border=ft.Border.all(1.5 if selected else 1, ACCENT if selected else BORDER),
            border_radius=RADIUS_MD,
            padding=14,
            shadow=CARD_SHADOW,
            on_click=lambda _, aid=app.id: self._open_detail(aid),
            content=ft.Column(
                spacing=8,
                controls=[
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
                    ft.Row(wrap=True, spacing=6, run_spacing=4, controls=badges) if badges else ft.Container(),
                ],
            ),
        )

    def _wrap_drawer(self, panel: ft.Control, on_dismiss) -> ft.Control:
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
                    bgcolor=BG_CARD,
                    border=ft.Border.only(left=ft.BorderSide(1, BORDER)),
                    padding=26,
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

    # ---- Application Detail Drawer (Page 4) ----

    def _build_detail_drawer(self, app: ApplicationRecord) -> ft.Control:
        header_company = ft.Text(app.company or "Application", size=22, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY)
        header_role = ft.Text(app.role or "Role", size=14, color=TEXT_MUTED)

        stage_pills = ft.Row(
            spacing=8,
            controls=[
                ft.Container(
                    expand=1,
                    bgcolor=ACCENT if app.stage == s else BG_CARD,
                    border=ft.Border.all(1, ACCENT if app.stage == s else BORDER),
                    border_radius=RADIUS_SM,
                    padding=ft.Padding.symmetric(vertical=9),
                    alignment=ft.Alignment(0, 0),
                    on_click=lambda _, st=s: self._move_stage(app.id, st),
                    content=ft.Text(
                        s,
                        size=12.5,
                        weight=ft.FontWeight.W_600,
                        color="#FFFFFF" if app.stage == s else TEXT_SECONDARY,
                    ),
                )
                for s in STAGES
            ],
        )

        def _update_field(attr: str, value: str) -> None:
            setattr(app, attr, value)
            if attr == "job_description":
                app.parsed_job_desc = None  # invalidate cached parse when JD changes
            self.state.store.update(app)
            if attr == "company":
                header_company.value = value or "Application"
            elif attr == "role":
                header_role.value = value or "Role"

        def _commit_refresh(_) -> None:
            self.refresh()
            self.safe_update()

        company_tf = styled_textfield(
            value=app.company,
            hint_text="Company",
            on_change=lambda e: _update_field("company", e.control.value or ""),
            on_blur=_commit_refresh,
        )
        role_tf = styled_textfield(
            value=app.role,
            hint_text="Role",
            on_change=lambda e: _update_field("role", e.control.value or ""),
            on_blur=_commit_refresh,
        )
        date_tf = self._build_date_field(
            value=app.date_applied,
            placeholder="Not applied yet",
            help_text="Select date applied",
            on_pick=lambda iso: (setattr(app, "date_applied", iso), self.state.store.update(app), self._notify_shell()),
        )
        deadline_tf = self._build_date_field(
            value=app.deadline,
            placeholder="No deadline set",
            help_text="Select application deadline",
            on_pick=lambda iso: (setattr(app, "deadline", iso), self.state.store.update(app), self._notify_shell()),
        )
        jd_tf = styled_textfield(
            value=app.job_description,
            hint_text="Paste the posting here",
            multiline=True,
            min_lines=3,
            max_lines=6,
            on_change=lambda e: _update_field("job_description", e.control.value or ""),
        )
        notes_tf = styled_textfield(
            value=app.notes,
            hint_text="Recruiter, referrals, follow-up dates",
            multiline=True,
            min_lines=2,
            max_lines=4,
            on_change=lambda e: _update_field("notes", e.control.value or ""),
        )

        resume_ready = app.resume is not None
        cl_ready = app.cover_letter is not None
        reqs = (app.parsed_job_desc or {}).get("requirements", [])

        resume_card = self._build_doc_card(
            app=app,
            mode="resume",
            badge_text="PDF",
            title="Resume",
            subtitle="Tailored for this role · Click to edit" if resume_ready else "Not created yet",
            ready=resume_ready,
        )
        cl_card = self._build_doc_card(
            app=app,
            mode="cover_letter",
            badge_text="CL",
            title="Cover letter",
            subtitle="Tailored for this role · Click to edit" if cl_ready else "Not created yet",
            ready=cl_ready,
        )

        reqs_block: ft.Control = ft.Container()
        if reqs:
            reqs_block = ft.Container(
                bgcolor=BG_COLUMN,
                border_radius=RADIUS_SM,
                padding=10,
                content=ft.Column(
                    spacing=4,
                    controls=[
                        ft.Text(f"Parsed requirements ({len(reqs)})", size=11.5, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                        ft.Text(" · ".join(str(r) for r in reqs[:6]), size=11.5, color=TEXT_MUTED, max_lines=3, overflow=ft.TextOverflow.ELLIPSIS),
                    ],
                ),
            )

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            spacing=14,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                    controls=[
                        ft.Column(spacing=2, expand=True, controls=[header_company, header_role]),
                        outline_button("Close", on_click=lambda _: self._close_drawers()),
                    ],
                ),
                ft.Text("Stage", size=12.5, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                stage_pills,
                ft.Row(
                    spacing=12,
                    controls=[
                        ft.Column(expand=1, spacing=4, controls=[ft.Text("Company", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY), company_tf]),
                        ft.Column(expand=1, spacing=4, controls=[ft.Text("Role", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY), role_tf]),
                    ],
                ),
                ft.Row(
                    spacing=12,
                    controls=[
                        ft.Column(expand=1, spacing=4, controls=[ft.Text("Date applied", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY), date_tf]),
                        ft.Column(expand=1, spacing=4, controls=[ft.Text("Deadline", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY), deadline_tf]),
                    ],
                ),
                ft.Text("Documents", size=12.5, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                ft.Row(
                    spacing=10,
                    controls=[
                        primary_button(
                            "Generate resume",
                            expand=True,
                            disabled=bool(self.busy_message),
                            on_click=lambda _: self._generate_and_open(app, "resume"),
                        ),
                        soft_button(
                            "Generate cover letter",
                            expand=True,
                            disabled=bool(self.busy_message),
                            on_click=lambda _: self._generate_and_open(app, "cover_letter"),
                        ),
                    ],
                ),
                resume_card,
                cl_card,
                reqs_block,
                ft.Text("Job description", size=12.5, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                jd_tf,
                ft.Text("Notes", size=12.5, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                notes_tf,
                ft.Row(
                    alignment=ft.MainAxisAlignment.END,
                    controls=[
                        ft.TextButton(
                            "Delete application",
                            style=ft.ButtonStyle(color=DANGER),
                            on_click=lambda _: self._delete_app(app.id),
                        )
                    ],
                ),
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
    ) -> ft.Container:
        formatted = self._format_picker_date(value)
        has_val = bool(formatted)
        return ft.Container(
            bgcolor=BG_CARD,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_SM,
            padding=ft.Padding.symmetric(horizontal=12, vertical=9),
            on_click=lambda _: self._open_date_picker(value, help_text, on_pick),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(
                        spacing=8,
                        expand=True,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Icon(
                                ft.Icons.CALENDAR_TODAY_OUTLINED,
                                size=16,
                                color=ACCENT_DARK if has_val else TEXT_MUTED,
                            ),
                            ft.Text(
                                formatted if has_val else placeholder,
                                size=13.5,
                                color=TEXT_PRIMARY if has_val else TEXT_MUTED,
                                max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                        ],
                    ),
                    ft.IconButton(
                        icon=ft.Icons.CLOSE,
                        icon_size=15,
                        icon_color=TEXT_MUTED,
                        tooltip="Clear date",
                        padding=0,
                        width=22,
                        height=22,
                        on_click=lambda _: on_pick(""),
                    )
                    if has_val
                    else ft.Icon(ft.Icons.KEYBOARD_ARROW_DOWN, size=18, color=TEXT_MUTED),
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
    ) -> ft.Container:
        return ft.Container(
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_MD,
            padding=12,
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
                    ft.Row(
                        spacing=6,
                        controls=[
                            soft_button("PDF", on_click=lambda _: self._export_doc(app, mode, "pdf")),
                            outline_button("DOCX", on_click=lambda _: self._export_doc(app, mode, "docx")),
                        ],
                    )
                    if ready
                    else ft.Container(),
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
        jd_field = styled_textfield(
            value=self.wiz_jd,
            hint_text="Paste the job posting here...",
            multiline=True,
            min_lines=12,
            max_lines=16,
            border_color=ACCENT,
            focused_border_color=ACCENT,
            on_change=lambda e: setattr(self, "wiz_jd", e.control.value or ""),
        )

        return ft.Column(
            expand=True,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            spacing=14,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                    controls=[
                        ft.Column(
                            spacing=2,
                            controls=[
                                ft.Text("Step 1 of 2", size=12, color=TEXT_MUTED),
                                ft.Text("New application", size=22, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                            ],
                        ),
                        outline_button("Close", on_click=lambda _: self._close_drawers()),
                    ],
                ),
                ft.Text("Paste the job description", size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                jd_field,
                ft.Text(
                    "That's all we need. We'll read the company, role and deadline from it, so you don't have to type them.",
                    size=12.5,
                    color=TEXT_MUTED,
                ),
                ft.Row(
                    spacing=12,
                    controls=[
                        primary_button(
                            "Continue",
                            disabled=bool(self.busy_message),
                            on_click=lambda _: self._wizard_parse_and_next(),
                        ),
                        ft.TextButton(
                            "Enter details manually",
                            style=ft.ButtonStyle(color=ACCENT_DARK),
                            on_click=lambda _: self._wizard_manual(),
                        ),
                    ],
                ),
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
        stage_pills = ft.Row(
            spacing=8,
            controls=[
                ft.Container(
                    expand=1,
                    bgcolor=ACCENT if self.wiz_stage == s else BG_CARD,
                    border=ft.Border.all(1, ACCENT if self.wiz_stage == s else BORDER),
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

        badge_text = "Filled in from your posting (AI)" if self.wiz_used_ai else "Filled in from your posting"

        return ft.Column(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            spacing=14,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                    controls=[
                        ft.Column(
                            spacing=2,
                            controls=[
                                ft.Text("Step 2 of 2", size=12, color=TEXT_MUTED),
                                ft.Text("Check the details", size=22, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                            ],
                        ),
                        outline_button("Close", on_click=lambda _: self._close_drawers()),
                    ],
                ),
                ft.Row(controls=[pill_badge(badge_text)]) if self.wiz_parsed_from_posting else ft.Container(),
                ft.Row(
                    spacing=12,
                    controls=[
                        ft.Column(
                            expand=1,
                            spacing=4,
                            controls=[
                                ft.Text("Company", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                                styled_textfield(
                                    value=self.wiz_company,
                                    hint_text="e.g. Chase",
                                    on_change=lambda e: setattr(self, "wiz_company", e.control.value or ""),
                                ),
                            ],
                        ),
                        ft.Column(
                            expand=1,
                            spacing=4,
                            controls=[
                                ft.Text("Role", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                                styled_textfield(
                                    value=self.wiz_role,
                                    hint_text="e.g. Data Scientist",
                                    on_change=lambda e: setattr(self, "wiz_role", e.control.value or ""),
                                ),
                            ],
                        ),
                    ],
                ),
                ft.Column(
                    spacing=4,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[
                        ft.Text("Deadline", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                        self._build_date_field(
                            value=self.wiz_deadline,
                            placeholder="Add a deadline",
                            help_text="Select application deadline",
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
                ft.Text("Stage", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                stage_pills,
                ft.Text("Job description", size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY),
                styled_textfield(
                    value=self.wiz_jd,
                    multiline=True,
                    min_lines=4,
                    max_lines=6,
                    on_change=lambda e: setattr(self, "wiz_jd", e.control.value or ""),
                ),
                ft.Row(
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        primary_button(
                            "Save and build resume",
                            disabled=bool(self.busy_message),
                            on_click=lambda _: self._save_wizard(build_resume=True),
                        ),
                        soft_button(
                            "Save for later",
                            disabled=bool(self.busy_message),
                            on_click=lambda _: self._save_wizard(build_resume=False),
                        ),
                        ft.TextButton(
                            "Back",
                            style=ft.ButtonStyle(color=ACCENT_DARK),
                            on_click=lambda _: self._back_to_step1(),
                        ),
                    ],
                ),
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
