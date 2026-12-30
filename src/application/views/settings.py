"""Clean, tabbed Settings view for Storage, GitHub Sync, Resume defaults, AI, and Prompts."""

from __future__ import annotations

from typing import Callable, Literal, Optional
import webbrowser

import flet as ft

from ...backend import DeviceCodeRes, JobJournalAPI
from ..ui.async_util import run_bg
from ..ui.components import (
    bare_input,
    compact_box,
    kv_row,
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

SettingsTab = Literal["general", "resume", "ai", "prompts"]

_TABS: tuple[tuple[SettingsTab, str, str], ...] = (
    ("general", "General", ft.Icons.TUNE),
    ("resume", "Resume", ft.Icons.DESCRIPTION_OUTLINED),
    ("ai", "AI", ft.Icons.AUTO_AWESOME_OUTLINED),
    ("prompts", "Prompts", ft.Icons.EDIT_NOTE_OUTLINED),
)


class SettingsView:
    """Tabbed Settings view organized into General, Resume, AI, and Prompts."""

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

        self._active_tab: SettingsTab = "general"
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
        self._header_host = ft.Container()
        self._tab_scrolls: dict[SettingsTab, ft.Column] = {
            key: ft.Column(
                key=f"settings_scroll_{key}",
                expand=True,
                scroll=ft.ScrollMode.AUTO,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[],
            )
            for key, _, _ in _TABS
        }
        self._scroll_host = ft.Container(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=36, vertical=20),
            content=self._tab_scrolls[self._active_tab],
        )
        self.root = ft.Container(
            expand=True,
            bgcolor=BG_CARD,
            content=ft.Column(
                expand=True,
                spacing=0,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    self._header_host,
                    ft.Divider(height=1, color=BORDER),
                    self._scroll_host,
                ],
            ),
        )
        self.refresh()

    def build(self) -> ft.Control:
        self.refresh()
        return self.root

    def _notify(self) -> None:
        if self.on_state_changed:
            self.on_state_changed()

    def _switch_tab(self, tab: SettingsTab) -> None:
        if self._active_tab == tab:
            return
        self._active_tab = tab
        self._status_label.value = ""
        self.refresh()
        self.safe_update()

    def _section_card(
        self,
        title: str,
        subtitle: str,
        content: list[ft.Control],
        *,
        header_action: Optional[ft.Control] = None,
        padded: bool = True,
    ) -> ft.Control:
        header_controls: list[ft.Control] = [
            ft.Column(
                spacing=2,
                expand=True,
                controls=[
                    ft.Text(title, size=14.5, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                    ft.Text(subtitle, size=12.5, color=TEXT_MUTED),
                ],
            ),
        ]
        if header_action is not None:
            header_controls.append(header_action)

        return ft.Column(
            spacing=10,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=header_controls,
                ),
                ft.Container(
                    bgcolor=SURFACE_SOFT,
                    border=ft.Border.all(1, BORDER),
                    border_radius=RADIUS_SM,
                    padding=ft.Padding.symmetric(horizontal=16, vertical=14)
                    if padded
                    else ft.Padding.symmetric(horizontal=16, vertical=4),
                    content=ft.Column(
                        spacing=8 if padded else 0,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=content,
                    ),
                ),
            ],
        )

    def _build_tab_bar(self) -> ft.Control:
        items: list[ft.Control] = []
        for key, label, icon in _TABS:
            active = self._active_tab == key
            items.append(
                ft.Container(
                    bgcolor=BG_CARD if active else "transparent",
                    border=ft.Border.all(1, BORDER) if active else None,
                    border_radius=RADIUS_SM,
                    padding=ft.Padding.symmetric(vertical=6, horizontal=13),
                    alignment=ft.Alignment(0, 0),
                    on_click=lambda _, k=key: self._switch_tab(k),
                    content=ft.Row(
                        tight=True,
                        spacing=6,
                        alignment=ft.MainAxisAlignment.CENTER,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Icon(icon, size=15, color=BRAND if active else TEXT_MUTED),
                            ft.Text(
                                label,
                                size=13,
                                weight=ft.FontWeight.W_600 if active else ft.FontWeight.W_500,
                                color=TEXT_PRIMARY if active else TEXT_SECONDARY,
                            ),
                        ],
                    ),
                )
            )
        return ft.Container(
            bgcolor=SURFACE_SOFT,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_SM,
            padding=3,
            content=ft.Row(tight=True, spacing=2, controls=items),
        )

    # ── Tab: General (Storage + GitHub Sync) ─────────────────────────────────

    def _build_storage_card(self) -> ft.Control:
        _, exp_path = self.state.get_experiences_dir_display()
        exp_actions: list[ft.Control] = []
        if self.on_reset_dir and not self.state.is_default_experiences_dir():
            exp_actions.append(outline_button("Reset", on_click=lambda _: self.on_reset_dir()))
        if self.on_choose_dir:
            exp_actions.append(
                soft_action_button("Change", icon=ft.Icons.FOLDER_OPEN_OUTLINED, on_click=lambda _: self.on_choose_dir())
            )

        _, apps_path = self.state.get_apps_dir_display()
        apps_actions: list[ft.Control] = []
        if self.on_reset_apps_dir and not self.state.is_default_apps_dir():
            apps_actions.append(outline_button("Reset", on_click=lambda _: self.on_reset_apps_dir()))
        if self.on_choose_apps_dir:
            apps_actions.append(
                soft_action_button("Change", icon=ft.Icons.FOLDER_OPEN_OUTLINED, on_click=lambda _: self.on_choose_apps_dir())
            )

        def _folder_row(label: str, path: str, icon: str, actions: list[ft.Control]) -> ft.Control:
            return ft.Row(
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(icon, size=18, color=TEXT_MUTED),
                    ft.Column(
                        spacing=1,
                        expand=True,
                        controls=[
                            ft.Text(label, size=13, weight=ft.FontWeight.W_500, color=TEXT_PRIMARY),
                            ft.Text(
                                path,
                                size=12,
                                color=TEXT_MUTED,
                                selectable=True,
                                max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                        ],
                    ),
                    *actions,
                ],
            )

        return self._section_card(
            "Storage",
            "Where your experiences and job applications are saved locally.",
            [
                ft.Container(
                    padding=ft.Padding.symmetric(vertical=10),
                    content=_folder_row("Experiences Folder", exp_path, ft.Icons.FOLDER_OUTLINED, exp_actions),
                ),
                ft.Divider(height=1, color=BORDER),
                ft.Container(
                    padding=ft.Padding.symmetric(vertical=10),
                    content=_folder_row(
                        "Applications Database",
                        f"{apps_path}/applications.db",
                        ft.Icons.STORAGE_OUTLINED,
                        apps_actions,
                    ),
                ),
            ],
            padded=False,
        )

    def _build_github_card(self) -> ft.Control:
        meta_data = self.state.get_memory_meta()
        gh_connected, _ = self.state.get_github_auth_state()
        last_upd = str(meta_data.get("date_updated", ""))[:19] or "Never"
        linked = bool(meta_data.get("attached_remote")) and bool(self.github_repo.strip())

        if not gh_connected:
            body: list[ft.Control] = [
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Text(
                            "Not connected. Sign in to back up and sync your experiences.",
                            size=12.5,
                            color=TEXT_SECONDARY,
                            expand=True,
                        ),
                        ft.Button(
                            height=36,
                            disabled=self.github_busy or not self.state.has_github_client_id(),
                            on_click=lambda _: self._start_github_auth(),
                            content=ft.Row(
                                tight=True,
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Icon(ft.Icons.LOGIN, size=15, color=TEXT_PRIMARY),
                                    ft.Text("Sign in with GitHub", size=12.5, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                                ],
                            ),
                            style=ft.ButtonStyle(
                                bgcolor={
                                    ft.ControlState.DEFAULT: BG_CARD,
                                    ft.ControlState.HOVERED: "#F3ECE2",
                                },
                                side=ft.BorderSide(1, BORDER),
                                shape=ft.RoundedRectangleBorder(radius=RADIUS_SM),
                                padding=ft.Padding.symmetric(horizontal=14),
                                elevation=0,
                            ),
                        ),
                    ],
                )
            ]
            if self.device_code is not None:
                verify_url = str(self.device_code.verification_uri)
                body.append(
                    ft.Container(
                        bgcolor=PEACH_BG,
                        border=ft.Border.all(1, BRAND),
                        border_radius=RADIUS_SM,
                        padding=12,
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
            subtitle = "Back up your experiences folder to a private GitHub repository."
        else:
            subtitle = f"Last updated {last_upd} · {'Remote linked' if meta_data.get('attached_remote') else 'Local only'}"
            body = [
                ft.Row(
                    spacing=10,
                    controls=[
                        ft.Column(
                            spacing=4,
                            expand=1,
                            controls=[
                                ft.Text("Owner (optional)", size=11.5, color=TEXT_MUTED),
                                compact_box(
                                    self.github_owner,
                                    hint_text="e.g. octocat",
                                    height=36,
                                    on_change=lambda e: setattr(self, "github_owner", e.control.value or ""),
                                    on_blur=lambda _: self._persist_github(),
                                    on_submit=lambda _: self._persist_github(),
                                ),
                            ],
                        ),
                        ft.Column(
                            spacing=4,
                            expand=1,
                            controls=[
                                ft.Text("Repository", size=11.5, color=TEXT_MUTED),
                                compact_box(
                                    self.github_repo,
                                    hint_text="job-journal-experiences",
                                    height=36,
                                    on_change=lambda e: setattr(self, "github_repo", e.control.value or ""),
                                    on_blur=lambda _: self._persist_github(),
                                    on_submit=lambda _: self._persist_github(),
                                ),
                            ],
                        ),
                    ],
                ),
                ft.Divider(height=1, color=BORDER),
                ft.Row(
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
                                    "Auto-sync on save" if linked else "Auto-sync (push or pull once to link)",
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
            ]

        sync_status_info = self.state.get_github_sync_status()
        display_status = self.github_status or sync_status_info.get("message", "")
        show_spinner = self.github_busy or (not self.github_status and sync_status_info.get("state") == "syncing")
        status_color = (
            DANGER_TEXT
            if not self.github_status and sync_status_info.get("state") == "error"
            else TEXT_SECONDARY
        )
        if display_status:
            body.append(
                ft.Row(
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.ProgressRing(width=14, height=14, stroke_width=2, color=BRAND)
                        if show_spinner
                        else ft.Container(),
                        ft.Text(display_status, size=12, color=status_color, expand=True),
                    ],
                )
            )

        return self._section_card("GitHub Sync", subtitle, body)

    def _build_general_tab(self) -> list[ft.Control]:
        return [
            self._build_storage_card(),
            self._build_github_card(),
        ]

    # ── Tab: Resume (Generation Defaults + Export Template) ──────────────────

    def _build_generation_card(self) -> ft.Control:
        cfg = self.state.get_generation_config()
        draft: dict[str, int] = {
            "experience_max_items": cfg.experience_max_items,
            "experience_max_bullets": cfg.experience_max_bullets,
            "extracurriculars_max_items": cfg.extracurriculars_max_items,
            "extracurriculars_max_bullets": cfg.extracurriculars_max_bullets,
            "projects_max_items": cfg.projects_max_items,
            "skills_max_per_category": cfg.skills_max_per_category,
            "education_max_courses": cfg.education_max_courses,
        }

        def _int_slider(key: str, min_val: int, max_val: int) -> ft.Row:
            clamped = max(min_val, min(max_val, int(draft[key])))
            draft[key] = clamped
            readout = ft.Text(
                str(clamped),
                size=13,
                weight=ft.FontWeight.W_600,
                color=TEXT_PRIMARY,
                width=30,
                text_align=ft.TextAlign.RIGHT,
            )

            def _on_slide(e, k=key, lbl=readout) -> None:
                val = int(round(float(e.control.value)))
                draft[k] = val
                lbl.value = str(val)
                try:
                    lbl.update()
                except Exception:
                    self.safe_update()

            return ft.Row(
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Slider(
                        value=clamped,
                        min=min_val,
                        max=max_val,
                        active_color=BRAND,
                        inactive_color=BORDER,
                        thumb_color=BRAND,
                        year_2023=True,
                        padding=0,
                        expand=True,
                        on_change=_on_slide,
                    ),
                    readout,
                ],
            )

        def _save_defaults(_) -> None:
            try:
                self.state.save_generation_config(dict(draft))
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

        return self._section_card(
            "Generation Defaults",
            "Control how many items and bullets are generated per section (set to 0 to omit).",
            [
                kv_row("Experience items", _int_slider("experience_max_items", 0, 10), label_width=175),
                kv_row("Experience bullets / item", _int_slider("experience_max_bullets", 1, 8), label_width=175),
                kv_row("Extracurricular items", _int_slider("extracurriculars_max_items", 0, 10), label_width=175),
                kv_row("Extracurricular bullets / item", _int_slider("extracurriculars_max_bullets", 1, 8), label_width=175),
                kv_row("Projects", _int_slider("projects_max_items", 0, 10), label_width=175),
                kv_row("Skills / category", _int_slider("skills_max_per_category", 0, 20), label_width=175),
                kv_row("Education courses", _int_slider("education_max_courses", 0, 20), label_width=175, show_border=False),
                ft.Row(
                    alignment=ft.MainAxisAlignment.END,
                    spacing=8,
                    controls=[
                        outline_button("Reset", on_click=_reset_defaults),
                        soft_action_button("Save defaults", on_click=_save_defaults),
                    ],
                ),
            ],
        )

    def _open_color_picker(self, title: str, initial_hex: str, on_apply: Callable[[str], None]) -> None:
        clean = initial_hex.strip().lstrip("#")
        if len(clean) == 6 and all(c in "0123456789abcdefABCDEF" for c in clean):
            r0, g0, b0 = int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16)
        else:
            r0, g0, b0 = 31, 58, 95
        rgb = [r0, g0, b0]

        def _hex() -> str:
            return f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"

        preview = ft.Container(
            height=48,
            border_radius=RADIUS_SM,
            bgcolor=_hex(),
            border=ft.Border.all(1, BORDER),
            alignment=ft.Alignment(0, 0),
        )
        hex_label = ft.Text(
            _hex(),
            size=13,
            weight=ft.FontWeight.W_600,
            color=TEXT_PRIMARY,
        )

        def _refresh_preview() -> None:
            h = _hex()
            preview.bgcolor = h
            hex_label.value = h
            try:
                preview.update()
                hex_label.update()
            except Exception:
                self.safe_update()

        def _channel_row(label: str, idx: int, color: str) -> ft.Row:
            val_lbl = ft.Text(str(rgb[idx]), size=12, color=TEXT_SECONDARY, width=30, text_align=ft.TextAlign.RIGHT)

            def _on_change(e) -> None:
                rgb[idx] = int(round(float(e.control.value)))
                val_lbl.value = str(rgb[idx])
                try:
                    val_lbl.update()
                except Exception:
                    pass
                _refresh_preview()

            return ft.Row(
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text(label, size=12, weight=ft.FontWeight.W_600, color=TEXT_SECONDARY, width=16),
                    ft.Slider(
                        value=rgb[idx],
                        min=0,
                        max=255,
                        active_color=color,
                        inactive_color=BORDER,
                        thumb_color=color,
                        year_2023=True,
                        padding=0,
                        expand=True,
                        on_change=_on_change,
                    ),
                    val_lbl,
                ],
            )

        def _close(_=None) -> None:
            self.page.pop_dialog()

        def _apply(_=None) -> None:
            chosen = _hex()
            self.page.pop_dialog()
            on_apply(chosen)

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=BG_CARD,
            shape=ft.RoundedRectangleBorder(radius=RADIUS_SM),
            title=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text(title, size=16, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    hex_label,
                ],
            ),
            content=ft.Container(
                width=320,
                content=ft.Column(
                    tight=True,
                    spacing=12,
                    controls=[
                        preview,
                        _channel_row("R", 0, "#C0392B"),
                        _channel_row("G", 1, "#2E7D32"),
                        _channel_row("B", 2, "#1F5AA6"),
                    ],
                ),
            ),
            actions=[
                outline_button("Cancel", on_click=_close),
                soft_action_button("Apply", on_click=_apply),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        self.page.show_dialog(dlg)

    def _build_template_card(self) -> ft.Control:
        style = self.state.get_export_style()
        fonts = self.state.get_available_fonts()
        draft: dict[str, str] = {
            "font_name": style.font_name,
            "font_size_pt": str(style.font_size_pt),
            "margin_inches": str(style.margin_inches),
            "accent_color": style.accent_color,
            "body_color": style.body_color,
        }

        accent_presets = ("#1F3A5F", "#0F766E", "#1E4D3B", "#6B1F2A", "#334155", "#B45309")
        body_presets = ("#111111", "#222222", "#334155", "#1F2937", "#2C2620")

        def _is_valid_hex(val: str) -> bool:
            clean = val.strip().lstrip("#")
            return len(clean) == 6 and all(c in "0123456789abcdefABCDEF" for c in clean)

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
                ft.dropdown.Option(key=f, text=f, style=ft.ButtonStyle(color=TEXT_PRIMARY))
                for f in fonts
            ],
            text_size=13,
            color=TEXT_PRIMARY,
            text_style=ft.TextStyle(size=13, color=TEXT_PRIMARY),
            dense=True,
            width=220,
            content_padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            border_color=BORDER,
            bgcolor=BG_CARD,
            fill_color=BG_CARD,
            on_select=lambda e: draft.__setitem__("font_name", e.control.value or fonts[0]),
        )

        def _float_slider(key: str, min_val: float, max_val: float, step: float, fmt: str) -> ft.Row:
            try:
                raw_val = float(draft[key])
            except (TypeError, ValueError):
                raw_val = min_val
            clamped = round(max(min_val, min(max_val, raw_val)), 2)
            draft[key] = f"{clamped:.2f}" if step < 0.1 else f"{clamped:.1f}"
            readout = ft.Text(
                fmt.format(clamped),
                size=13,
                weight=ft.FontWeight.W_600,
                color=TEXT_PRIMARY,
                width=56,
                text_align=ft.TextAlign.RIGHT,
            )

            def _on_slide(e, k=key, lbl=readout) -> None:
                snapped = round(round(float(e.control.value) / step) * step, 2)
                snapped = max(min_val, min(max_val, snapped))
                draft[k] = f"{snapped:.2f}" if step < 0.1 else f"{snapped:.1f}"
                lbl.value = fmt.format(snapped)
                try:
                    lbl.update()
                except Exception:
                    self.safe_update()

            return ft.Row(
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Slider(
                        value=clamped,
                        min=min_val,
                        max=max_val,
                        active_color=BRAND,
                        inactive_color=BORDER,
                        thumb_color=BRAND,
                        year_2023=True,
                        padding=0,
                        expand=True,
                        on_change=_on_slide,
                    ),
                    readout,
                ],
            )

        def _color_picker_row(title: str, key: str, hint: str, presets: tuple[str, ...]) -> ft.Row:
            current = draft[key].upper() if _is_valid_hex(draft[key]) else presets[0]
            swatch_box = ft.Container(
                width=28,
                height=28,
                border_radius=6,
                bgcolor=current,
                border=ft.Border.all(1, BORDER),
                tooltip="Click for custom color",
            )
            hex_field = ft.TextField(
                value=draft[key],
                hint_text=hint,
                text_size=12.5,
                color=TEXT_PRIMARY,
                cursor_color=TEXT_PRIMARY,
                hint_style=ft.TextStyle(size=12.5, color=TEXT_MUTED),
                dense=True,
                width=96,
                bgcolor=BG_CARD,
                border_color=BORDER,
                content_padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            )
            preset_dots: list[ft.Control] = []

            def _apply_hex(new_hex: str, *, update_field: bool = True) -> None:
                norm = f"#{new_hex.strip().lstrip('#').upper()}" if _is_valid_hex(new_hex) else new_hex
                draft[key] = norm
                if _is_valid_hex(norm):
                    swatch_box.bgcolor = norm
                if update_field:
                    hex_field.value = norm
                for dot_hex, dot_ctrl in preset_dots_map:
                    dot_ctrl.border = (
                        ft.Border.all(2, BRAND)
                        if _is_valid_hex(norm) and norm.upper() == dot_hex.upper()
                        else ft.Border.all(1, BORDER)
                    )
                try:
                    swatch_box.update()
                    if update_field:
                        hex_field.update()
                    for _, dot_ctrl in preset_dots_map:
                        dot_ctrl.update()
                except Exception:
                    self.safe_update()

            preset_dots_map: list[tuple[str, ft.Container]] = []
            for p_hex in presets:
                selected = _is_valid_hex(draft[key]) and draft[key].upper() == p_hex.upper()
                dot = ft.Container(
                    width=20,
                    height=20,
                    border_radius=10,
                    bgcolor=p_hex,
                    border=ft.Border.all(2, BRAND) if selected else ft.Border.all(1, BORDER),
                    tooltip=p_hex,
                    on_click=lambda _, h=p_hex: _apply_hex(h),
                )
                preset_dots_map.append((p_hex, dot))
                preset_dots.append(dot)

            swatch_box.on_click = lambda _: self._open_color_picker(
                title, draft[key], lambda chosen: _apply_hex(chosen)
            )
            hex_field.on_change = lambda e: _apply_hex(e.control.value or "", update_field=False)

            return ft.Row(
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    swatch_box,
                    hex_field,
                    ft.Container(width=4),
                    ft.Row(spacing=6, tight=True, controls=preset_dots),
                ],
            )

        return self._section_card(
            "Export Template",
            "Typography, margins, and colors used for DOCX and PDF exports.",
            [
                kv_row("Font", font_dropdown, label_width=130),
                kv_row("Font size", _float_slider("font_size_pt", 7.0, 12.0, 0.5, "{:.1f} pt"), label_width=130),
                kv_row("Margins", _float_slider("margin_inches", 0.25, 1.0, 0.05, "{:.2f} in"), label_width=130),
                kv_row(
                    "Accent color",
                    _color_picker_row("Accent color", "accent_color", "#1F3A5F", accent_presets),
                    label_width=130,
                ),
                kv_row(
                    "Primary color",
                    _color_picker_row("Primary color", "body_color", "#222222", body_presets),
                    label_width=130,
                    show_border=False,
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
        )

    def _build_resume_tab(self) -> list[ft.Control]:
        return [
            self._build_generation_card(),
            self._build_template_card(),
        ]

    # ── Tab: AI (Model Connection + Token Usage) ─────────────────────────────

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

    def _build_ai_card(self) -> ft.Control:
        ai_cfg = self.state.get_ai_settings()
        url_draft = [ai_cfg["base_url"]]
        model_draft = [ai_cfg["model_name"]]
        key_draft = [ai_cfg["api_key"]]
        temp_draft = [ai_cfg.get("temperature", "0.2")]

        def _persist_ai() -> None:
            raw_temp = temp_draft[0].strip()
            try:
                parsed_temp = float(raw_temp) if raw_temp else 0.2
                if not 0.0 <= parsed_temp <= 2.0:
                    raise ValueError("out of range")
            except ValueError:
                self.show_snack("Temperature must be a number between 0.0 and 2.0.", True)
                return
            self.state.save_ai_settings(url_draft[0], model_draft[0], key_draft[0], temperature=parsed_temp)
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

        body: list[ft.Control] = [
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
                height=44,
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
                height=44,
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
                height=44,
            ),
            kv_row(
                "Temperature",
                bare_input(
                    temp_draft[0],
                    hint_text="0.0–2.0 (default 0.2)",
                    on_change=lambda e: temp_draft.__setitem__(0, e.control.value or ""),
                    on_blur=lambda _: _persist_ai(),
                    on_submit=lambda _: _persist_ai(),
                ),
                label_width=110,
                height=44,
                show_border=False,
            ),
            ft.Text(
                "0.0–2.0 · Lower values keep JSON and phrasing consistent; higher values add more variety.",
                size=11.5,
                color=TEXT_MUTED,
            ),
        ]

        if self._ai_testing or self._ai_test_status:
            body.append(
                ft.Row(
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
                )
            )

        return self._section_card(
            "Model Endpoint",
            "Connect any OpenAI-compatible API or local server.",
            body,
            header_action=soft_action_button(
                "Testing..." if self._ai_testing else "Test connection",
                disabled=self._ai_testing or not self.state.has_api_key(),
                on_click=lambda _: (_persist_ai(), self._test_ai_endpoint()),
            ),
        )

    def _build_usage_card(self) -> ft.Control:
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

        body: list[ft.Control] = [
            ft.Row(
                spacing=12,
                controls=[
                    self._stat_pill("Calls", f"{total_calls:,}"),
                    self._stat_pill("Input", f"{in_tok:,}"),
                    self._stat_pill("Output", f"{out_tok:,}"),
                    self._stat_pill("Total tokens", f"{tot_tok:,}"),
                ],
            )
        ]
        if by_step:
            body.append(ft.Divider(height=1, color=BORDER))
            for step_name, info in sorted(
                by_step.items(),
                key=lambda kv: int((kv[1] or {}).get("total_tokens") or 0),
                reverse=True,
            ):
                body.append(
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Text(str(step_name), size=12, color=TEXT_SECONDARY),
                            ft.Text(
                                f"{int(info.get('calls') or 0):,} calls · {int(info.get('total_tokens') or 0):,} tok",
                                size=12,
                                color=TEXT_MUTED,
                            ),
                        ],
                    )
                )

        return self._section_card(
            "Token Usage",
            "Cumulative usage across parsing, ranking, writing, and editing.",
            body,
            header_action=outline_button("Reset", on_click=_reset_usage) if total_calls > 0 else None,
        )

    @staticmethod
    def _stat_pill(label: str, value: str) -> ft.Control:
        return ft.Container(
            expand=True,
            bgcolor=BG_CARD,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_SM,
            padding=ft.Padding.symmetric(horizontal=10, vertical=8),
            content=ft.Column(
                spacing=1,
                controls=[
                    ft.Text(label, size=11, color=TEXT_MUTED),
                    ft.Text(value, size=14, weight=ft.FontWeight.W_600, color=TEXT_PRIMARY),
                ],
            ),
        )

    def _build_ai_tab(self) -> list[ft.Control]:
        return [
            self._build_ai_card(),
            self._build_usage_card(),
        ]

    # ── Tab: Prompts ─────────────────────────────────────────────────────────

    def _toggle_prompt(self, name: str) -> None:
        self._expanded_prompt = None if self._expanded_prompt == name else name
        self.refresh()
        self.safe_update()

    def _build_prompts_tab(self) -> list[ft.Control]:
        prompts = self.state.list_prompts()
        custom_count = sum(1 for p in prompts if p["is_custom"])
        rows: list[ft.Control] = []

        for idx, entry in enumerate(prompts):
            name = entry["name"]
            expanded = self._expanded_prompt == name
            is_custom = bool(entry["is_custom"])
            draft = [entry["content"]]

            badges: list[ft.Control] = []
            if is_custom:
                badges.append(
                    ft.Container(
                        bgcolor=PEACH_BG,
                        border_radius=RADIUS_SM,
                        padding=ft.Padding.symmetric(horizontal=7, vertical=2),
                        content=ft.Text("Custom", size=10.5, weight=ft.FontWeight.W_600, color=BRAND),
                    )
                )

            rows.append(
                ft.Container(
                    padding=ft.Padding.symmetric(vertical=11),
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
                            *badges,
                        ],
                    ),
                )
            )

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

                rows.append(
                    ft.Container(
                        padding=ft.Padding.only(bottom=12),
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
                )

            if idx < len(prompts) - 1:
                rows.append(ft.Divider(height=1, color=BORDER))

        subtitle = "Customize system prompts for parsing, ranking, and writing."
        if custom_count:
            subtitle = f"{subtitle} ({custom_count} customized)"

        return [
            self._section_card("System Prompts", subtitle, rows, padded=False),
        ]

    # ── Render ───────────────────────────────────────────────────────────────

    def refresh(self) -> None:
        self._header_host.content = ft.Container(
            bgcolor=BG_CARD,
            padding=ft.Padding.symmetric(horizontal=22, vertical=16),
            content=ft.Row(
                spacing=16,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(
                        tight=True,
                        spacing=12,
                        vertical_alignment=ft.CrossAxisAlignment.END,
                        controls=[
                            ft.Text("Settings", size=26, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                            ft.Container(padding=ft.Padding.only(bottom=4), content=self._status_label),
                        ],
                    ),
                    ft.Container(expand=True),
                    self._build_tab_bar(),
                ],
            ),
        )

        if self._active_tab == "general":
            tab_sections = self._build_general_tab()
        elif self._active_tab == "resume":
            tab_sections = self._build_resume_tab()
        elif self._active_tab == "ai":
            tab_sections = self._build_ai_tab()
        else:
            tab_sections = self._build_prompts_tab()

        body = ft.Column(
            spacing=22,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                *tab_sections,
                ft.Container(height=20),
            ],
        )

        active_scroll = self._tab_scrolls[self._active_tab]
        active_scroll.controls = [ft.Container(width=660, content=body)]
        if self._scroll_host.content is not active_scroll:
            self._scroll_host.content = active_scroll

    # ── GitHub actions ───────────────────────────────────────────────────────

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
