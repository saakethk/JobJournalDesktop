"""Minimalist Settings view for AI Pipeline (OpenAI-compatible endpoint) and GitHub Sync."""

from __future__ import annotations

import threading
from typing import Callable, Optional

import flet as ft

from ...memory.github.models import DeviceCodeRes
from ..state import AppState
from ..theme import (
    BG_CARD,
    BORDER,
    RADIUS_SM,
    SUCCESS,
    SUCCESS_BG,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    outline_button,
    pill_badge,
)

# Shared visual tokens matching Applications, Experiences, and Profile pages
BRAND = "#B85314"
SURFACE_SOFT = "#FBF8F3"
PEACH_BG = "#FCECD9"
PEACH_FG = "#9A4510"

_ENDPOINT_PRESETS = [
    ("OpenAI", "https://api.openai.com/v1", "gpt-4o-mini"),
    ("Gemini", "https://generativelanguage.googleapis.com/v1beta/openai/", "gemini-2.5-flash"),
    ("OpenRouter", "https://openrouter.ai/api/v1", "openai/gpt-4o-mini"),
    ("Groq", "https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
    ("Ollama (local)", "http://localhost:11434/v1", "llama3.2"),
    ("LM Studio (local)", "http://127.0.0.1:1234/v1", "local-model"),
    ("vLLM (local)", "http://127.0.0.1:8000/v1", "local-model"),
]


def _micro_label(text: str) -> ft.Text:
    return ft.Text(
        text.upper(),
        size=10.5,
        weight=ft.FontWeight.BOLD,
        style=ft.TextStyle(color=TEXT_MUTED, letter_spacing=0.6),
    )


def _soft_action_button(
    text: str,
    *,
    icon=None,
    disabled: bool = False,
    height: int = 34,
    on_click=None,
) -> ft.Button:
    content: ft.Control | str
    if icon is not None:
        content = ft.Row(
            tight=True,
            spacing=5,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Icon(icon, size=14, color=TEXT_MUTED if disabled else PEACH_FG),
                ft.Text(
                    text,
                    size=12,
                    weight=ft.FontWeight.W_600,
                    color=TEXT_MUTED if disabled else PEACH_FG,
                ),
            ],
        )
    else:
        content = text
    return ft.Button(
        content=content,
        height=height,
        disabled=disabled,
        on_click=on_click,
        style=ft.ButtonStyle(
            bgcolor={
                ft.ControlState.DEFAULT: PEACH_BG,
                ft.ControlState.HOVERED: "#F5DEC3",
                ft.ControlState.DISABLED: SURFACE_SOFT,
            },
            color={
                ft.ControlState.DEFAULT: PEACH_FG,
                ft.ControlState.DISABLED: TEXT_MUTED,
            },
            text_style=ft.TextStyle(size=12, weight=ft.FontWeight.W_600),
            shape=ft.RoundedRectangleBorder(radius=RADIUS_SM),
            padding=ft.Padding.symmetric(horizontal=12),
            elevation=0,
        ),
    )


def _bare_input(
    value: str = "",
    *,
    hint_text: str = "",
    on_change=None,
    on_blur=None,
    on_submit=None,
    password: bool = False,
    can_reveal_password: bool = False,
) -> ft.TextField:
    return ft.TextField(
        value=value,
        hint_text=hint_text,
        expand=True,
        dense=True,
        password=password,
        can_reveal_password=can_reveal_password,
        border=ft.InputBorder.NONE,
        filled=False,
        content_padding=0,
        color=TEXT_PRIMARY,
        text_size=13.5,
        hint_style=ft.TextStyle(color=TEXT_MUTED, size=13),
        on_change=on_change,
        on_blur=on_blur,
        on_submit=on_submit,
    )


def _compact_box(
    value: str = "",
    *,
    hint_text: str = "",
    on_change=None,
    height: int = 36,
    expand: Optional[int | bool] = None,
) -> ft.Container:
    return ft.Container(
        height=height,
        expand=expand,
        bgcolor=SURFACE_SOFT,
        border=ft.Border.all(1, BORDER),
        border_radius=RADIUS_SM,
        padding=ft.Padding.symmetric(horizontal=11),
        alignment=ft.Alignment(-1, 0),
        content=_bare_input(value=value, hint_text=hint_text, on_change=on_change),
    )


class SettingsView:
    """Dedicated minimal Settings view for OpenAI-compatible AI Pipeline and GitHub Sync."""

    def __init__(
        self,
        page: ft.Page,
        state: AppState,
        show_snack: Callable[..., None],
        safe_update: Callable[[], None],
        on_state_changed: Optional[Callable[[], None]] = None,
    ):
        self.page = page
        self.state = state
        self.show_snack = show_snack
        self.safe_update = safe_update
        self.on_state_changed = on_state_changed

        self._ai_testing: bool = False
        self._ai_test_status: str = ""
        self._ai_test_ok: Optional[bool] = None
        self._status_label = ft.Text("", size=12, color=TEXT_MUTED)

        self.github_repo: str = "job-journal-experiences"
        self.github_owner: str = ""
        self.github_status: str = ""
        self.github_busy: bool = False
        self.device_code: Optional[DeviceCodeRes] = None

        self.root = ft.Container(expand=True, bgcolor=BG_CARD)
        self.refresh()

    def build(self) -> ft.Control:
        self.refresh()
        return self.root

    def _notify(self) -> None:
        if self.on_state_changed:
            self.on_state_changed()

    def _kv_row(
        self,
        label: str,
        value_ctrl: ft.Control,
        *,
        trailing: Optional[ft.Control] = None,
        label_width: int = 115,
    ) -> ft.Container:
        controls: list[ft.Control] = [
            ft.Container(
                width=label_width,
                content=ft.Text(label, size=13, weight=ft.FontWeight.W_500, color=TEXT_SECONDARY),
            ),
            value_ctrl,
        ]
        if trailing is not None:
            controls.append(trailing)
        return ft.Container(
            padding=ft.Padding.symmetric(vertical=9),
            border=ft.Border.only(bottom=ft.BorderSide(1, "#F1EAE0")),
            content=ft.Row(
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=controls,
            ),
        )

    def _apply_preset(self, base_url: str, model: str) -> None:
        self.state.llm_base_url = base_url
        self.state.llm_model_name = model
        self.state.save_ai_settings()
        self._ai_test_status = ""
        self._ai_test_ok = None
        self._status_label.value = "Saved"
        self.refresh()
        self.safe_update()
        self._notify()

    def _test_ai_endpoint(self) -> None:
        if self._ai_testing:
            return
        self._ai_testing = True
        self._ai_test_status = "Testing endpoint..."
        self._ai_test_ok = None
        self.refresh()
        self.safe_update()

        def _worker():
            ok, msg = self.state.test_llm_connection()
            self._ai_testing = False
            self._ai_test_ok = ok
            self._ai_test_status = msg
            self.show_snack(msg, not ok)
            self.refresh()
            self.safe_update()

        threading.Thread(target=_worker, daemon=True).start()

    def refresh(self) -> None:
        meta_data = dict(self.state.mem.reserved_file_info.get("meta.json", {}))

        page_header = ft.Container(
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

        # ---- AI Pipeline ----
        api_ready = self.state.has_api_key()
        preset_picker = ft.PopupMenuButton(
            tooltip="Fill from a preset",
            padding=0,
            menu_position=ft.PopupMenuPosition.UNDER,
            bgcolor=BG_CARD,
            items=[
                ft.PopupMenuItem(
                    content=ft.Text(name, size=13, color=TEXT_PRIMARY),
                    on_click=lambda _, u=url, m=mdl: self._apply_preset(u, m),
                )
                for name, url, mdl in _ENDPOINT_PRESETS
            ],
            content=ft.Row(
                tight=True,
                spacing=2,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text("Presets", size=12, weight=ft.FontWeight.W_600, color=PEACH_FG),
                    ft.Icon(ft.Icons.KEYBOARD_ARROW_DOWN, size=15, color=PEACH_FG),
                ],
            ),
        )

        url_draft = [self.state.llm_base_url]
        model_draft = [self.state.llm_model_name]
        key_draft = [self.state.llm_api_key]

        def _persist_ai() -> None:
            self.state.llm_base_url = url_draft[0].strip()
            self.state.llm_model_name = model_draft[0].strip()
            self.state.llm_api_key = key_draft[0].strip()
            self.state.save_ai_settings()
            self._status_label.value = "Saved"
            self._notify()

        key_hint = (
            "Optional for local endpoints"
            if self.state._is_local_endpoint(self.state.llm_base_url)
            else "Enter your API key"
        )

        ai_sec = ft.Container(
            padding=ft.Padding.only(top=22, bottom=20),
            content=ft.Column(
                spacing=6,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            _micro_label("AI Pipeline"),
                            pill_badge(
                                "Ready" if api_ready else "Missing key",
                                bgcolor=SUCCESS_BG if api_ready else SURFACE_SOFT,
                                color=SUCCESS if api_ready else TEXT_MUTED,
                                size=10.5,
                            ),
                        ],
                    ),
                    ft.Text(
                        "Connect any OpenAI-compatible API endpoint.",
                        size=12.5,
                        color=TEXT_MUTED,
                    ),
                    ft.Container(height=4),
                    self._kv_row(
                        "Base URL",
                        _bare_input(
                            url_draft[0],
                            hint_text="https://api.openai.com/v1",
                            on_change=lambda e: url_draft.__setitem__(0, e.control.value or ""),
                            on_blur=lambda _: _persist_ai(),
                            on_submit=lambda _: _persist_ai(),
                        ),
                        trailing=preset_picker,
                    ),
                    self._kv_row(
                        "Model",
                        _bare_input(
                            model_draft[0],
                            hint_text="e.g. gpt-4o-mini, llama3.2",
                            on_change=lambda e: model_draft.__setitem__(0, e.control.value or ""),
                            on_blur=lambda _: _persist_ai(),
                            on_submit=lambda _: _persist_ai(),
                        ),
                    ),
                    self._kv_row(
                        "API Key",
                        _bare_input(
                            key_draft[0],
                            hint_text=key_hint,
                            password=True,
                            can_reveal_password=True,
                            on_change=lambda e: key_draft.__setitem__(0, e.control.value or ""),
                            on_blur=lambda _: _persist_ai(),
                            on_submit=lambda _: _persist_ai(),
                        ),
                    ),
                    ft.Container(
                        padding=ft.Padding.only(top=10),
                        content=ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Row(
                                    spacing=8,
                                    expand=True,
                                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                    controls=[
                                        ft.ProgressRing(width=13, height=13, stroke_width=2, color=BRAND)
                                        if self._ai_testing
                                        else ft.Container(),
                                        ft.Text(
                                            self._ai_test_status,
                                            size=12,
                                            color=(
                                                SUCCESS
                                                if self._ai_test_ok is True
                                                else ("#C0392B" if self._ai_test_ok is False else TEXT_MUTED)
                                            ),
                                            expand=True,
                                            max_lines=2,
                                            overflow=ft.TextOverflow.ELLIPSIS,
                                        ),
                                    ],
                                ),
                                _soft_action_button(
                                    "Testing..." if self._ai_testing else "Test connection",
                                    disabled=self._ai_testing or not self.state.has_api_key(),
                                    on_click=lambda _: (_persist_ai(), self._test_ai_endpoint()),
                                ),
                            ],
                        ),
                    ),
                ],
            ),
        )

        # ---- GitHub Sync ----
        gh_connected, gh_state_label = self.state.github_auth_state()
        last_upd = str(meta_data.get("date_updated", ""))[:19] or "Never"
        gh_items: list[ft.Control] = [
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    _micro_label("GitHub Sync"),
                    pill_badge(
                        gh_state_label,
                        bgcolor=SUCCESS_BG if gh_connected else SURFACE_SOFT,
                        color=SUCCESS if gh_connected else TEXT_MUTED,
                        size=10.5,
                    ),
                ],
            ),
            ft.Text(
                f"Last updated {last_upd} · {'Remote attached' if meta_data.get('attached_remote') else 'Local only'}",
                size=12.5,
                color=TEXT_MUTED,
            ),
            ft.Container(height=4),
        ]
        if self.device_code is not None:
            gh_items.append(
                ft.Container(
                    bgcolor=PEACH_BG,
                    border=ft.Border.all(1, BRAND),
                    border_radius=RADIUS_SM,
                    padding=12,
                    margin=ft.Margin.only(bottom=6),
                    content=ft.Column(
                        spacing=4,
                        controls=[
                            ft.Text("Enter this code on GitHub:", size=12, color=TEXT_SECONDARY),
                            ft.Text(self.device_code.user_code, size=20, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY, selectable=True),
                            ft.Text(self.device_code.verification_uri, size=12, color=BRAND, selectable=True),
                        ],
                    ),
                )
            )
        gh_items.append(
            ft.Row(
                spacing=10,
                controls=[
                    _compact_box(
                        self.github_owner,
                        hint_text="Owner (optional)",
                        expand=1,
                        on_change=lambda e: setattr(self, "github_owner", e.control.value or ""),
                    ),
                    _compact_box(
                        self.github_repo,
                        hint_text="Repository name",
                        expand=1,
                        on_change=lambda e: setattr(self, "github_repo", e.control.value or ""),
                    ),
                ],
            )
        )
        gh_items.append(
            ft.Container(
                padding=ft.Padding.only(top=8),
                content=ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        (
                            outline_button(
                                "Sign in with GitHub",
                                icon=ft.Icons.LOGIN,
                                disabled=self.github_busy or not self.state.has_github_client_id(),
                                on_click=lambda _: self._start_github_auth(),
                            )
                            if not gh_connected
                            else ft.Container()
                        ),
                        ft.Row(
                            spacing=8,
                            tight=True,
                            controls=[
                                _soft_action_button(
                                    "Push",
                                    icon=ft.Icons.CLOUD_UPLOAD_OUTLINED,
                                    disabled=self.github_busy or not gh_connected,
                                    on_click=lambda _: self._sync_github(push=True),
                                ),
                                _soft_action_button(
                                    "Pull",
                                    icon=ft.Icons.CLOUD_DOWNLOAD_OUTLINED,
                                    disabled=self.github_busy or not gh_connected,
                                    on_click=lambda _: self._sync_github(push=False),
                                ),
                            ],
                        ),
                    ],
                ),
            )
        )
        if self.github_status:
            gh_items.append(
                ft.Container(
                    padding=ft.Padding.only(top=6),
                    content=ft.Row(
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.ProgressRing(width=14, height=14, stroke_width=2, color=BRAND) if self.github_busy else ft.Container(),
                            ft.Text(self.github_status, size=12, color=TEXT_SECONDARY, expand=True),
                        ],
                    ),
                )
            )

        gh_sec = ft.Container(
            padding=ft.Padding.symmetric(vertical=22),
            content=ft.Column(spacing=6, horizontal_alignment=ft.CrossAxisAlignment.STRETCH, controls=gh_items),
        )

        body_col = ft.Column(
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                ai_sec,
                ft.Divider(height=1, color=BORDER),
                gh_sec,
                ft.Container(height=28),
            ],
        )

        self.root.content = ft.Container(
            expand=True,
            bgcolor=BG_CARD,
            content=ft.Column(
                expand=True,
                spacing=0,
                controls=[
                    page_header,
                    ft.Divider(height=1, color=BORDER),
                    ft.Container(
                        expand=True,
                        padding=ft.Padding.symmetric(horizontal=36, vertical=4),
                        content=ft.Column(
                            expand=True,
                            scroll=ft.ScrollMode.AUTO,
                            horizontal_alignment=ft.CrossAxisAlignment.START,
                            controls=[ft.Container(width=680, content=body_col)],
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

        def _worker():
            try:
                gen = self.state.mem.authenticate_github()
                for event in gen:
                    if isinstance(event, DeviceCodeRes):
                        self.device_code = event
                        self.github_status = "Waiting for you to authorize in your browser..."
                    else:
                        self.github_status = str(event)
                    self.refresh()
                    self.safe_update()
                self.device_code = None
                self.github_busy = False
                self.github_status = "GitHub connected."
                self.show_snack("GitHub authentication complete.", False)
            except Exception as exc:
                self.device_code = None
                self.github_busy = False
                self.github_status = f"Auth failed: {exc}"
                self.show_snack(self.github_status, True)
            self.refresh()
            self.safe_update()

        threading.Thread(target=_worker, daemon=True).start()

    def _sync_github(self, push: bool) -> None:
        repo = self.github_repo.strip()
        owner = self.github_owner.strip() or None
        if not repo:
            self.show_snack("Enter a GitHub repository name.", True)
            return
        self.github_busy = True
        self.github_status = "Pushing experiences to GitHub..." if push else "Pulling experiences from GitHub..."
        self.refresh()
        self.safe_update()

        def _worker():
            try:
                if push:
                    res = self.state.mem.sync_to_github(repo=repo, owner=owner)
                    if res.up_to_date:
                        self.github_status = f"{res.owner}/{res.repo} ({res.branch}) is already up to date."
                    else:
                        self.github_status = (
                            f"Synced to {res.owner}/{res.repo} ({res.branch}): "
                            f"{len(res.updated_files)} updated, {len(res.deleted_files)} deleted."
                        )
                else:
                    self.state.mem.pull_from_github(repo=repo, owner=owner)
                    self.github_status = f"Pulled {len(self.state.mem.docs)} experiences from {repo}."
                    self._notify()
                self.show_snack(self.github_status, False)
            except Exception as exc:
                self.github_status = f"GitHub sync failed: {exc}"
                self.show_snack(self.github_status, True)
            self.github_busy = False
            self.refresh()
            self.safe_update()

        threading.Thread(target=_worker, daemon=True).start()
