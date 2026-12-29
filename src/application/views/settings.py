"""Minimalist Settings view for Experiences Folder, AI Pipeline, and GitHub Sync."""

from __future__ import annotations

from typing import Callable, Optional
import webbrowser

import flet as ft

from ...backend import DeviceCodeRes, JobJournalAPI
from ..ui.async_util import run_bg
from ..ui.components import (
    bare_input,
    compact_box,
    kv_row,
    micro_label,
    outline_button,
    soft_action_button,
)
from ..ui.tokens import (
    BG_CARD,
    BORDER,
    BRAND,
    DANGER_TEXT,
    PEACH_BG,
    RADIUS_SM,
    SUCCESS,
    SURFACE_SOFT,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)


class SettingsView:
    """Dedicated minimal Settings view for Experiences Folder, OpenAI-compatible AI, and GitHub Sync."""

    def __init__(
        self,
        page: ft.Page,
        state: JobJournalAPI,
        show_snack: Callable[..., None],
        safe_update: Callable[[], None],
        on_state_changed: Optional[Callable[[], None]] = None,
        on_choose_dir: Optional[Callable[[], None]] = None,
        on_reset_dir: Optional[Callable[[], None]] = None,
        on_choose_apps_dir: Optional[Callable[[], None]] = None,
        on_reset_apps_dir: Optional[Callable[[], None]] = None,
    ):
        self.page = page
        self.state = state
        self.show_snack = show_snack
        self.safe_update = safe_update
        self.on_state_changed = on_state_changed
        self.on_choose_dir = on_choose_dir
        self.on_reset_dir = on_reset_dir
        self.on_choose_apps_dir = on_choose_apps_dir
        self.on_reset_apps_dir = on_reset_apps_dir

        self._ai_testing: bool = False
        self._ai_test_status: str = ""
        self._ai_test_ok: Optional[bool] = None
        self._status_label = ft.Text("", size=12, color=TEXT_MUTED)

        gh_cfg = state.get_github_settings()
        self.github_repo: str = gh_cfg.get("repo", "") or "job-journal-experiences"
        self.github_owner: str = gh_cfg.get("owner", "")
        self.github_status: str = ""
        self.github_busy: bool = False
        self.device_code: Optional[DeviceCodeRes] = None
        self._expanded_prompt: Optional[str] = None
        self._advanced_open: bool = False

        self.root = ft.Container(expand=True, bgcolor=BG_CARD)
        self.refresh()

    def build(self) -> ft.Control:
        self.refresh()
        return self.root

    def _notify(self) -> None:
        if self.on_state_changed:
            self.on_state_changed()

    def _test_ai_endpoint(self) -> None:
        if self._ai_testing:
            return
        self._ai_testing = True
        self._ai_test_status = "Connecting..."
        self._ai_test_ok = None
        self.refresh()
        self.safe_update()

        def _on_done(result: tuple[bool, str]) -> None:
            ok, msg = result
            self._ai_testing = False
            self._ai_test_ok = ok
            self._ai_test_status = msg
            self.show_snack(msg, not ok)
            self.refresh()
            self.safe_update()

        def _on_error(exc: Exception) -> None:
            self._ai_testing = False
            self._ai_test_ok = False
            self._ai_test_status = str(exc)
            self.show_snack(self._ai_test_status, True)
            self.refresh()
            self.safe_update()

        run_bg(self.page, self.state.connect_ai_endpoint, on_done=_on_done, on_error=_on_error)

    def _build_folder_section(self) -> ft.Control:
        _, display_path = self.state.get_experiences_dir_display()
        actions: list[ft.Control] = []
        if self.on_reset_dir and not self.state.is_default_experiences_dir():
            actions.append(outline_button("Reset", on_click=lambda _: self.on_reset_dir()))
        if self.on_choose_dir:
            actions.append(
                soft_action_button("Change", icon=ft.Icons.FOLDER_OPEN_OUTLINED, on_click=lambda _: self.on_choose_dir())
            )
        return ft.Container(
            padding=ft.Padding.only(top=22, bottom=20),
            content=ft.Column(
                spacing=8,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    micro_label("Experiences Folder"),
                    ft.Row(
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Icon(ft.Icons.FOLDER_OUTLINED, size=16, color=TEXT_MUTED),
                            ft.Text(
                                display_path,
                                size=13,
                                color=TEXT_PRIMARY,
                                selectable=True,
                                expand=True,
                                max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                            *actions,
                        ],
                    ),
                ],
            ),
        )

    def _build_apps_folder_section(self) -> ft.Control:
        _, display_path = self.state.get_apps_dir_display()
        actions: list[ft.Control] = []
        if self.on_reset_apps_dir and not self.state.is_default_apps_dir():
            actions.append(outline_button("Reset", on_click=lambda _: self.on_reset_apps_dir()))
        if self.on_choose_apps_dir:
            actions.append(
                soft_action_button("Change", icon=ft.Icons.FOLDER_OPEN_OUTLINED, on_click=lambda _: self.on_choose_apps_dir())
            )
        return ft.Container(
            padding=ft.Padding.only(top=20, bottom=20),
            content=ft.Column(
                spacing=8,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    micro_label("Applications Database Folder"),
                    ft.Row(
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Icon(ft.Icons.STORAGE_OUTLINED, size=16, color=TEXT_MUTED),
                            ft.Text(
                                f"{display_path}/applications.db",
                                size=13,
                                color=TEXT_PRIMARY,
                                selectable=True,
                                expand=True,
                                max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                            *actions,
                        ],
                    ),
                ],
            ),
        )

    def _build_ai_section(self) -> ft.Control:
        ai_cfg = self.state.get_ai_settings()
        url_draft = [ai_cfg["base_url"]]
        model_draft = [ai_cfg["model_name"]]
        key_draft = [ai_cfg["api_key"]]

        def _persist_ai() -> None:
            self.state.save_ai_settings(url_draft[0], model_draft[0], key_draft[0])
            self._status_label.value = "Saved"
            self._notify()

        key_hint = (
            "Optional for local endpoints"
            if self.state.is_local_endpoint(ai_cfg["base_url"])
            else "Enter your API key"
        )
        status_color = (
            SUCCESS if self._ai_test_ok is True else (DANGER_TEXT if self._ai_test_ok is False else TEXT_MUTED)
        )

        ai_controls: list[ft.Control] = [
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Column(
                        spacing=2,
                        expand=True,
                        controls=[
                            micro_label("AI Pipeline"),
                            ft.Text("Connect any OpenAI-compatible API endpoint.", size=12.5, color=TEXT_MUTED),
                        ],
                    ),
                    soft_action_button(
                        "Connecting..." if self._ai_testing else "Connect",
                        disabled=self._ai_testing or not self.state.has_api_key(),
                        on_click=lambda _: (_persist_ai(), self._test_ai_endpoint()),
                    ),
                ],
            ),
            ft.Container(height=4),
            kv_row(
                "Base URL",
                bare_input(
                    url_draft[0],
                    hint_text="https://api.openai.com/v1",
                    on_change=lambda e: url_draft.__setitem__(0, e.control.value or ""),
                    on_blur=lambda _: _persist_ai(),
                    on_submit=lambda _: _persist_ai(),
                ),
                label_width=110,
                height=46,
            ),
            kv_row(
                "Model",
                bare_input(
                    model_draft[0],
                    hint_text="e.g. gpt-4o-mini, llama3.2",
                    on_change=lambda e: model_draft.__setitem__(0, e.control.value or ""),
                    on_blur=lambda _: _persist_ai(),
                    on_submit=lambda _: _persist_ai(),
                ),
                label_width=110,
                height=46,
            ),
            kv_row(
                "API Key",
                bare_input(
                    key_draft[0],
                    hint_text=key_hint,
                    password=True,
                    can_reveal_password=True,
                    on_change=lambda e: key_draft.__setitem__(0, e.control.value or ""),
                    on_blur=lambda _: _persist_ai(),
                    on_submit=lambda _: _persist_ai(),
                ),
                label_width=110,
                height=46,
                show_border=False,
            ),
        ]
        if self._ai_testing or self._ai_test_status:
            ai_controls.append(
                ft.Container(
                    padding=ft.Padding.only(top=6),
                    content=ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.ProgressRing(width=13, height=13, stroke_width=2, color=BRAND)
                            if self._ai_testing
                            else ft.Container(),
                            ft.Text(
                                self._ai_test_status,
                                size=12,
                                color=status_color,
                                expand=True,
                                max_lines=2,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                        ],
                    ),
                )
            )

        return ft.Container(
            padding=ft.Padding.symmetric(vertical=22),
            content=ft.Column(
                spacing=6,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=ai_controls,
            ),
        )

    def _build_github_section(self) -> ft.Control:
        meta_data = self.state.get_memory_meta()
        gh_connected, _ = self.state.get_github_auth_state()
        items: list[ft.Control] = []

        if not gh_connected:
            items.append(
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Column(
                            spacing=2,
                            expand=True,
                            controls=[
                                micro_label("GitHub Sync"),
                                ft.Text("Sign in to push or pull your experiences repository.", size=12.5, color=TEXT_MUTED),
                            ],
                        ),
                        ft.Button(
                            height=38,
                            disabled=self.github_busy or not self.state.has_github_client_id(),
                            on_click=lambda _: self._start_github_auth(),
                            content=ft.Row(
                                tight=True,
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Icon(ft.Icons.LOGIN, size=16, color=TEXT_PRIMARY),
                                    ft.Text(
                                        "Sign in with GitHub",
                                        size=13,
                                        weight=ft.FontWeight.W_600,
                                        color=TEXT_PRIMARY,
                                    ),
                                ],
                            ),
                            style=ft.ButtonStyle(
                                bgcolor={
                                    ft.ControlState.DEFAULT: SURFACE_SOFT,
                                    ft.ControlState.HOVERED: "#F3ECE2",
                                },
                                side=ft.BorderSide(1, BORDER),
                                shape=ft.RoundedRectangleBorder(radius=RADIUS_SM),
                                padding=ft.Padding.symmetric(horizontal=16),
                                elevation=0,
                            ),
                        ),
                    ],
                )
            )
            if self.device_code is not None:
                verify_url = str(self.device_code.verification_uri)
                items.append(
                    ft.Container(
                        bgcolor=PEACH_BG,
                        border=ft.Border.all(1, BRAND),
                        border_radius=RADIUS_SM,
                        padding=12,
                        margin=ft.Margin.only(top=8, bottom=4),
                        content=ft.Column(
                            spacing=4,
                            controls=[
                                ft.Text("Enter this code on GitHub:", size=12, color=TEXT_SECONDARY),
                                ft.Text(
                                    str(self.device_code.user_code),
                                    size=20,
                                    weight=ft.FontWeight.BOLD,
                                    color=TEXT_PRIMARY,
                                    selectable=True,
                                ),
                                ft.Container(
                                    on_click=lambda _, u=verify_url: webbrowser.open(u),
                                    content=ft.Text(
                                        verify_url,
                                        size=12,
                                        color=BRAND,
                                        style=ft.TextStyle(decoration=ft.TextDecoration.UNDERLINE),
                                    ),
                                ),
                            ],
                        ),
                    )
                )
        else:
            items.append(micro_label("GitHub Sync"))
            last_upd = str(meta_data.get("date_updated", ""))[:19] or "Never"
            items.extend([
                ft.Text(
                    f"Last updated {last_upd} · {'Remote attached' if meta_data.get('attached_remote') else 'Local only'}",
                    size=12.5,
                    color=TEXT_MUTED,
                ),
                ft.Container(height=4),
                ft.Row(
                    spacing=10,
                    controls=[
                        compact_box(
                            self.github_owner,
                            hint_text="Owner (optional)",
                            expand=1,
                            height=36,
                            on_change=lambda e: setattr(self, "github_owner", e.control.value or ""),
                            on_blur=lambda _: self._persist_github(),
                            on_submit=lambda _: self._persist_github(),
                        ),
                        compact_box(
                            self.github_repo,
                            hint_text="Repository name",
                            expand=1,
                            height=36,
                            on_change=lambda e: setattr(self, "github_repo", e.control.value or ""),
                            on_blur=lambda _: self._persist_github(),
                            on_submit=lambda _: self._persist_github(),
                        ),
                    ],
                ),
                ft.Container(
                    padding=ft.Padding.only(top=8),
                    content=ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Row(
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Switch(
                                        value=self.state.is_github_autosync_enabled(),
                                        active_color=BRAND,
                                        scale=0.8,
                                        on_change=lambda e: self._toggle_github_autosync(bool(e.control.value)),
                                    ),
                                    ft.Text(
                                        "Auto-sync on save"
                                        if meta_data.get("attached_remote") and self.github_repo.strip()
                                        else "Auto-sync (push or pull once to link)",
                                        size=12.5,
                                        color=TEXT_SECONDARY,
                                    ),
                                ],
                            ),
                            ft.Row(
                                spacing=8,
                                controls=[
                                    soft_action_button(
                                        "Push",
                                        icon=ft.Icons.CLOUD_UPLOAD_OUTLINED,
                                        disabled=self.github_busy,
                                        on_click=lambda _: self._sync_github(push=True),
                                    ),
                                    soft_action_button(
                                        "Pull",
                                        icon=ft.Icons.CLOUD_DOWNLOAD_OUTLINED,
                                        disabled=self.github_busy,
                                        on_click=lambda _: self._sync_github(push=False),
                                    ),
                                ],
                            ),
                        ],
                    ),
                ),
            ])

        sync_status_info = self.state.get_github_sync_status()
        display_status = self.github_status or sync_status_info.get("message", "")
        show_spinner = self.github_busy or (not self.github_status and sync_status_info.get("state") == "syncing")
        status_color = (
            DANGER_TEXT
            if not self.github_status and sync_status_info.get("state") == "error"
            else TEXT_SECONDARY
        )
        if display_status:
            items.append(
                ft.Container(
                    padding=ft.Padding.only(top=6),
                    content=ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.ProgressRing(width=14, height=14, stroke_width=2, color=BRAND)
                            if show_spinner
                            else ft.Container(),
                            ft.Text(display_status, size=12, color=status_color, expand=True),
                        ],
                    ),
                )
            )

        return ft.Container(
            padding=ft.Padding.symmetric(vertical=22),
            content=ft.Column(spacing=6, horizontal_alignment=ft.CrossAxisAlignment.STRETCH, controls=items),
        )

    def _toggle_advanced(self) -> None:
        self._advanced_open = not self._advanced_open
        if not self._advanced_open:
            self._expanded_prompt = None
        self.refresh()
        self.safe_update()

    def _toggle_prompt(self, name: str) -> None:
        self._expanded_prompt = None if self._expanded_prompt == name else name
        self.refresh()
        self.safe_update()

    def _build_generation_section(self) -> ft.Control:
        cfg = self.state.get_generation_config()
        draft: dict[str, str] = {
            "experience_max_items": str(cfg.experience_max_items),
            "experience_max_bullets": str(cfg.experience_max_bullets),
            "extracurriculars_max_items": str(cfg.extracurriculars_max_items),
            "extracurriculars_max_bullets": str(cfg.extracurriculars_max_bullets),
            "projects_max_items": str(cfg.projects_max_items),
            "skills_max_per_category": str(cfg.skills_max_per_category),
            "education_max_courses": str(cfg.education_max_courses),
        }

        def _int_field(key: str, default: str) -> ft.TextField:
            return ft.TextField(
                value=draft[key],
                hint_text=default,
                keyboard_type=ft.KeyboardType.NUMBER,
                text_size=13,
                color=TEXT_PRIMARY,
                cursor_color=TEXT_PRIMARY,
                hint_style=ft.TextStyle(size=13, color=TEXT_MUTED),
                dense=True,
                width=68,
                bgcolor=BG_CARD,
                border_color=BORDER,
                content_padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                on_change=lambda e, k=key: draft.__setitem__(k, e.control.value or ""),
            )

        def _pair(label: str, key: str, default: str) -> ft.Row:
            return ft.Row(
                spacing=6,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text(label, size=12, color=TEXT_SECONDARY),
                    _int_field(key, default),
                ],
            )

        def _save_defaults(_) -> None:
            try:
                payload = {k: int(v.strip()) for k, v in draft.items()}
                self.state.save_generation_config(payload)
                self._status_label.value = "Saved"
                self.show_snack("Resume generation defaults saved.", False)
                self.refresh()
                self.safe_update()
            except Exception as exc:
                self.show_snack(f"Invalid generation setting: {exc}", True)

        def _reset_defaults(_) -> None:
            self.state.reset_generation_config()
            self.show_snack("Resume generation defaults reset.", False)
            self.refresh()
            self.safe_update()

        return ft.Container(
            padding=ft.Padding.only(top=6, bottom=14),
            content=ft.Column(
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Column(
                        spacing=2,
                        controls=[
                            ft.Text("Resume Generation", size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                            ft.Text(
                                "Default item and bullet limits per section (set items/skills to 0 to omit).",
                                size=12,
                                color=TEXT_MUTED,
                            ),
                        ],
                    ),
                    ft.Container(
                        bgcolor=SURFACE_SOFT,
                        border=ft.Border.all(1, BORDER),
                        border_radius=RADIUS_SM,
                        padding=ft.Padding.all(12),
                        content=ft.Column(
                            spacing=10,
                            controls=[
                                kv_row(
                                    "Experience",
                                    ft.Row(
                                        spacing=12,
                                        tight=True,
                                        controls=[
                                            _pair("Items", "experience_max_items", "4"),
                                            _pair("Bullets / item", "experience_max_bullets", "4"),
                                        ],
                                    ),
                                ),
                                kv_row(
                                    "Extracurriculars",
                                    ft.Row(
                                        spacing=12,
                                        tight=True,
                                        controls=[
                                            _pair("Items", "extracurriculars_max_items", "4"),
                                            _pair("Bullets / item", "extracurriculars_max_bullets", "4"),
                                        ],
                                    ),
                                ),
                                kv_row(
                                    "Projects",
                                    _pair("Items", "projects_max_items", "4"),
                                ),
                                kv_row(
                                    "Skills",
                                    _pair("Per category", "skills_max_per_category", "10"),
                                ),
                                kv_row(
                                    "Education",
                                    _pair("Courses", "education_max_courses", "10"),
                                    show_border=False,
                                ),
                                ft.Row(
                                    alignment=ft.MainAxisAlignment.END,
                                    spacing=8,
                                    controls=[
                                        outline_button("Reset", on_click=_reset_defaults),
                                        soft_action_button("Save defaults", on_click=_save_defaults),
                                    ],
                                ),
                            ],
                        ),
                    ),
                ],
            ),
        )

    def _build_template_section(self) -> ft.Control:
        style = self.state.get_export_style()
        fonts = self.state.get_available_fonts()
        draft: dict[str, str] = {
            "font_name": style.font_name,
            "font_size_pt": str(style.font_size_pt),
            "margin_inches": str(style.margin_inches),
            "accent_color": style.accent_color,
            "body_color": style.body_color,
        }

        accent_swatch = ft.Container(
            width=20,
            height=20,
            border_radius=4,
            bgcolor=style.accent_color,
            border=ft.Border.all(1, BORDER),
        )
        body_swatch = ft.Container(
            width=20,
            height=20,
            border_radius=4,
            bgcolor=style.body_color,
            border=ft.Border.all(1, BORDER),
        )

        def _update_swatch(swatch: ft.Container, val: str) -> None:
            clean = val.strip().lstrip("#")
            if len(clean) == 6 and all(c in "0123456789abcdefABCDEF" for c in clean):
                swatch.bgcolor = f"#{clean.upper()}"
                self.safe_update()

        def _save_template(_) -> None:
            try:
                self.state.save_export_style({
                    "font_name": draft["font_name"],
                    "font_size_pt": float(draft["font_size_pt"]),
                    "margin_inches": float(draft["margin_inches"]),
                    "accent_color": draft["accent_color"],
                    "body_color": draft["body_color"],
                })
                self._status_label.value = "Saved"
                self.show_snack("Resume template saved.", False)
                self.refresh()
                self.safe_update()
            except Exception as exc:
                self.show_snack(f"Invalid template setting: {exc}", True)

        def _reset_template(_) -> None:
            self.state.reset_export_style()
            self.show_snack("Resume template reset to defaults.", False)
            self.refresh()
            self.safe_update()

        font_dropdown = ft.Dropdown(
            value=style.font_name if style.font_name in fonts else fonts[0],
            options=[
                ft.dropdown.Option(
                    key=f,
                    text=f,
                    style=ft.ButtonStyle(color=TEXT_PRIMARY),
                )
                for f in fonts
            ],
            text_size=13,
            color=TEXT_PRIMARY,
            text_style=ft.TextStyle(size=13, color=TEXT_PRIMARY),
            dense=True,
            content_padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            border_color=BORDER,
            bgcolor=BG_CARD,
            fill_color=BG_CARD,
            on_select=lambda e: draft.__setitem__("font_name", e.control.value or fonts[0]),
        )

        def _small_field(key: str, width: int = 110, hint: str = "") -> ft.TextField:
            return ft.TextField(
                value=draft[key],
                hint_text=hint,
                text_size=13,
                color=TEXT_PRIMARY,
                cursor_color=TEXT_PRIMARY,
                hint_style=ft.TextStyle(size=13, color=TEXT_MUTED),
                dense=True,
                width=width,
                bgcolor=BG_CARD,
                border_color=BORDER,
                content_padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                on_change=lambda e, k=key: draft.__setitem__(k, e.control.value or ""),
            )

        accent_field = ft.TextField(
            value=draft["accent_color"],
            hint_text="#1F3A5F",
            text_size=13,
            color=TEXT_PRIMARY,
            cursor_color=TEXT_PRIMARY,
            hint_style=ft.TextStyle(size=13, color=TEXT_MUTED),
            dense=True,
            width=110,
            bgcolor=BG_CARD,
            border_color=BORDER,
            content_padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            on_change=lambda e: (
                draft.__setitem__("accent_color", e.control.value or ""),
                _update_swatch(accent_swatch, e.control.value or ""),
            ),
        )
        body_field = ft.TextField(
            value=draft["body_color"],
            hint_text="#222222",
            text_size=13,
            color=TEXT_PRIMARY,
            cursor_color=TEXT_PRIMARY,
            hint_style=ft.TextStyle(size=13, color=TEXT_MUTED),
            dense=True,
            width=110,
            bgcolor=BG_CARD,
            border_color=BORDER,
            content_padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            on_change=lambda e: (
                draft.__setitem__("body_color", e.control.value or ""),
                _update_swatch(body_swatch, e.control.value or ""),
            ),
        )

        return ft.Container(
            padding=ft.Padding.only(top=6, bottom=14),
            content=ft.Column(
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Column(
                        spacing=2,
                        controls=[
                            ft.Text("Resume Template", size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                            ft.Text(
                                "Applies to both DOCX and PDF exports.",
                                size=12,
                                color=TEXT_MUTED,
                            ),
                        ],
                    ),
                    ft.Container(
                        bgcolor=SURFACE_SOFT,
                        border=ft.Border.all(1, BORDER),
                        border_radius=RADIUS_SM,
                        padding=ft.Padding.all(12),
                        content=ft.Column(
                            spacing=10,
                            controls=[
                                kv_row("Font", font_dropdown),
                                kv_row(
                                    "Font size (pt)",
                                    _small_field("font_size_pt", hint="9.0"),
                                ),
                                kv_row(
                                    "Margins (in)",
                                    _small_field("margin_inches", hint="0.5"),
                                ),
                                kv_row(
                                    "Accent color",
                                    ft.Row(
                                        spacing=8,
                                        tight=True,
                                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                        controls=[accent_swatch, accent_field],
                                    ),
                                ),
                                kv_row(
                                    "Primary color",
                                    ft.Row(
                                        spacing=8,
                                        tight=True,
                                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                        controls=[body_swatch, body_field],
                                    ),
                                ),
                                ft.Row(
                                    alignment=ft.MainAxisAlignment.END,
                                    spacing=8,
                                    controls=[
                                        outline_button("Reset", on_click=_reset_template),
                                        soft_action_button("Save template", on_click=_save_template),
                                    ],
                                ),
                            ],
                        ),
                    ),
                ],
            ),
        )

    def _build_prompts_section(self) -> ft.Control:
        prompts = self.state.list_prompts()
        rows: list[ft.Control] = []
        for entry in prompts:
            name = entry["name"]
            expanded = self._expanded_prompt == name
            is_custom = bool(entry["is_custom"])
            draft = [entry["content"]]

            badge_controls: list[ft.Control] = []
            if is_custom:
                badge_controls.append(
                    ft.Container(
                        bgcolor=PEACH_BG,
                        border_radius=RADIUS_SM,
                        padding=ft.Padding.symmetric(horizontal=7, vertical=2),
                        content=ft.Text("Custom", size=10.5, weight=ft.FontWeight.W_600, color=BRAND),
                    )
                )

            header_row = ft.Container(
                padding=ft.Padding.symmetric(vertical=9, horizontal=2),
                on_click=lambda _, n=name: self._toggle_prompt(n),
                content=ft.Row(
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Icon(
                            ft.Icons.KEYBOARD_ARROW_DOWN if expanded else ft.Icons.KEYBOARD_ARROW_RIGHT,
                            size=16,
                            color=TEXT_MUTED,
                        ),
                        ft.Text(entry["label"], size=13, weight=ft.FontWeight.W_500, color=TEXT_PRIMARY, expand=True),
                        ft.Text(entry["category"], size=11.5, color=TEXT_MUTED),
                        *badge_controls,
                    ],
                ),
            )
            rows.append(header_row)

            if expanded:
                def _save(_, n=name, d=draft):
                    try:
                        self.state.save_prompt(n, d[0])
                        self._status_label.value = "Saved"
                        self.show_snack("Prompt saved.", False)
                        self.refresh()
                        self.safe_update()
                    except Exception as exc:
                        self.show_snack(f"Could not save prompt: {exc}", True)

                def _reset(_, n=name):
                    try:
                        self.state.reset_prompt(n)
                        self.show_snack("Prompt reset to default.", False)
                        self.refresh()
                        self.safe_update()
                    except Exception as exc:
                        self.show_snack(f"Could not reset prompt: {exc}", True)

                actions: list[ft.Control] = []
                if is_custom:
                    actions.append(outline_button("Reset to default", on_click=_reset))
                actions.append(soft_action_button("Save prompt", on_click=_save))

                editor = ft.Container(
                    bgcolor=SURFACE_SOFT,
                    border=ft.Border.all(1, BORDER),
                    border_radius=RADIUS_SM,
                    padding=ft.Padding.all(10),
                    margin=ft.Margin.only(bottom=8),
                    content=ft.Column(
                        spacing=8,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=[
                            ft.TextField(
                                value=entry["content"],
                                multiline=True,
                                min_lines=6,
                                max_lines=14,
                                text_size=12,
                                bgcolor=BG_CARD,
                                border_color=BORDER,
                                on_change=lambda e, d=draft: d.__setitem__(0, e.control.value or ""),
                            ),
                            ft.Row(
                                alignment=ft.MainAxisAlignment.END,
                                spacing=8,
                                controls=actions,
                            ),
                        ],
                    ),
                )
                rows.append(editor)
            rows.append(ft.Divider(height=1, color=BORDER))

        toggle = ft.Container(
            padding=ft.Padding.symmetric(vertical=4),
            on_click=lambda _: self._toggle_advanced(),
            content=ft.Row(
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(
                        ft.Icons.KEYBOARD_ARROW_DOWN if self._advanced_open else ft.Icons.KEYBOARD_ARROW_RIGHT,
                        size=16,
                        color=TEXT_MUTED,
                    ),
                    micro_label("Advanced"),
                ],
            ),
        )

        section_controls: list[ft.Control] = [toggle]
        if self._advanced_open:
            section_controls.append(self._build_generation_section())
            section_controls.append(ft.Divider(height=1, color=BORDER))
            section_controls.append(self._build_template_section())
            section_controls.append(ft.Divider(height=1, color=BORDER))
            usage = self.state.get_token_usage()
            total_calls = int(usage.get("calls") or 0)
            in_tok = int(usage.get("input_tokens") or 0)
            out_tok = int(usage.get("output_tokens") or 0)
            tot_tok = int(usage.get("total_tokens") or 0)
            by_step: dict = usage.get("by_step") or {}

            def _reset_usage(_) -> None:
                self.state.reset_token_usage()
                self.show_snack("Token usage reset.", False)
                self.refresh()
                self.safe_update()

            usage_header_actions: list[ft.Control] = []
            if total_calls > 0:
                usage_header_actions.append(outline_button("Reset", on_click=_reset_usage))

            usage_details: list[ft.Control] = [
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Column(
                            spacing=2,
                            controls=[
                                ft.Text("Token Usage", size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                                ft.Text(
                                    f"{total_calls:,} calls · {in_tok:,} in · {out_tok:,} out · {tot_tok:,} total",
                                    size=12,
                                    color=TEXT_MUTED,
                                ),
                            ],
                        ),
                        *usage_header_actions,
                    ],
                )
            ]
            if by_step:
                step_rows = [
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text(str(step_name), size=11.5, color=TEXT_SECONDARY),
                            ft.Text(
                                f"{int(info.get('calls') or 0):,} calls · {int(info.get('total_tokens') or 0):,} tok",
                                size=11.5,
                                color=TEXT_MUTED,
                            ),
                        ],
                    )
                    for step_name, info in sorted(
                        by_step.items(),
                        key=lambda kv: int((kv[1] or {}).get("total_tokens") or 0),
                        reverse=True,
                    )
                ]
                usage_details.append(
                    ft.Container(
                        bgcolor=SURFACE_SOFT,
                        border=ft.Border.all(1, BORDER),
                        border_radius=RADIUS_SM,
                        padding=ft.Padding.symmetric(horizontal=10, vertical=8),
                        content=ft.Column(spacing=4, tight=True, controls=step_rows),
                    )
                )

            section_controls.append(
                ft.Container(
                    padding=ft.Padding.only(top=6, bottom=10),
                    content=ft.Column(spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH, controls=usage_details),
                )
            )
            section_controls.append(ft.Divider(height=1, color=BORDER))
            section_controls.append(
                ft.Column(
                    spacing=2,
                    controls=[
                        ft.Text("Prompts", size=13, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                        ft.Text(
                            "Customize the system prompts used for parsing, ranking, and writing.",
                            size=12,
                            color=TEXT_MUTED,
                        ),
                    ],
                )
            )
            section_controls.append(ft.Container(height=4))
            section_controls.extend(rows)

        return ft.Container(
            padding=ft.Padding.only(top=20, bottom=20),
            content=ft.Column(
                spacing=6,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=section_controls,
            ),
        )

    def refresh(self) -> None:
        header = ft.Container(
            bgcolor=BG_CARD,
            padding=ft.Padding.symmetric(horizontal=22, vertical=20),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text("Settings", size=26, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    self._status_label,
                ],
            ),
        )

        body = ft.Column(
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                self._build_folder_section(),
                ft.Divider(height=1, color=BORDER),
                self._build_apps_folder_section(),
                ft.Divider(height=1, color=BORDER),
                self._build_ai_section(),
                ft.Divider(height=1, color=BORDER),
                self._build_github_section(),
                ft.Divider(height=1, color=BORDER),
                self._build_prompts_section(),
                ft.Container(height=28),
            ],
        )

        self.root.content = ft.Container(
            expand=True,
            bgcolor=BG_CARD,
            content=ft.Column(
                expand=True,
                spacing=0,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    header,
                    ft.Divider(height=1, color=BORDER),
                    ft.Container(
                        expand=True,
                        padding=ft.Padding.symmetric(horizontal=36, vertical=10),
                        content=ft.Column(
                            expand=True,
                            scroll=ft.ScrollMode.AUTO,
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[ft.Container(width=640, content=body)],
                        ),
                    ),
                ],
            ),
        )

    def _start_github_auth(self) -> None:
        self.github_busy = True
        self.github_status = "Starting GitHub device authorization..."
        self.device_code = None
        self.refresh()
        self.safe_update()

        def _work() -> None:
            for event in self.state.authenticate_github():
                if isinstance(event, DeviceCodeRes):
                    self.device_code = event
                    self.github_status = "Waiting for you to authorize in your browser..."
                else:
                    self.github_status = str(event)
                self.refresh()
                self.safe_update()

        def _on_done(_) -> None:
            self.device_code = None
            self.github_busy = False
            self.github_status = ""
            self.show_snack("GitHub authentication complete.", False)
            self.refresh()
            self.safe_update()

        def _on_error(exc: Exception) -> None:
            self.device_code = None
            self.github_busy = False
            self.github_status = f"Auth failed: {exc}"
            self.show_snack(self.github_status, True)
            self.refresh()
            self.safe_update()

        run_bg(self.page, _work, on_done=_on_done, on_error=_on_error)

    def _persist_github(self) -> None:
        self.state.save_github_settings(self.github_owner, self.github_repo)
        self._status_label.value = "Saved"

    def _toggle_github_autosync(self, enabled: bool) -> None:
        self.state.set_github_autosync(enabled)
        self._status_label.value = "Saved"
        self.show_snack(
            "GitHub auto-sync enabled." if enabled else "GitHub auto-sync disabled.",
            False,
        )
        self.refresh()
        self.safe_update()

    def _sync_github(self, push: bool) -> None:
        repo = self.github_repo.strip()
        owner = self.github_owner.strip() or None
        if not repo:
            self.show_snack("Enter a GitHub repository name.", True)
            return
        self._persist_github()
        self.github_busy = True
        self.github_status = "Pushing experiences to GitHub..." if push else "Pulling experiences from GitHub..."
        self.refresh()
        self.safe_update()

        def _work() -> str:
            if push:
                res = self.state.push_to_github(repo=repo, owner=owner)
                if res.up_to_date:
                    return f"{res.owner}/{res.repo} ({res.branch}) is already up to date."
                return (
                    f"Synced to {res.owner}/{res.repo} ({res.branch}): "
                    f"{len(res.updated_files)} updated, {len(res.deleted_files)} deleted."
                )
            self.state.pull_from_github(repo=repo, owner=owner)
            return f"Pulled {len(self.state.list_experiences())} experiences from {repo}."

        def _on_done(status: str) -> None:
            self.github_status = status
            if not push:
                self._notify()
            self.show_snack(self.github_status, False)
            self.github_busy = False
            self.refresh()
            self.safe_update()

        def _on_error(exc: Exception) -> None:
            self.github_status = f"GitHub sync failed: {exc}"
            self.show_snack(self.github_status, True)
            self.github_busy = False
            self.refresh()
            self.safe_update()

        run_bg(self.page, _work, on_done=_on_done, on_error=_on_error)
