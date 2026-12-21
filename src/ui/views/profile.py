"""Profile, Links, Skills, AI Pipeline config, and GitHub OAuth Sync view."""

from __future__ import annotations

import threading
from typing import Callable, Optional

import flet as ft

from ...memory.github.models import DeviceCodeRes
from ..state import AppState
from ..theme import (
    ACCENT,
    ACCENT_DARK,
    BG_CANVAS,
    BG_CARD,
    BG_SUBTLE,
    BG_TINT,
    BORDER,
    CARD_SHADOW,
    DANGER,
    RADIUS_LG,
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


class ProfileView:
    """Manages profile.json, links.json, skills.json, AI settings, and GitHub OAuth sync."""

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

        self.github_repo: str = "job-journal-experiences"
        self.github_owner: str = ""
        self.github_status: str = ""
        self.github_busy: bool = False
        self.device_code: Optional[DeviceCodeRes] = None

        self.root = ft.Container(expand=True, bgcolor=BG_CANVAS)
        self.refresh()

    def build(self) -> ft.Control:
        self.refresh()
        return self.root

    def _notify(self) -> None:
        if self.on_state_changed:
            self.on_state_changed()

    def refresh(self) -> None:
        profile_data = dict(self.state.mem.reserved_file_info.get("profile.json", {}))
        links_data = {k: v for k, v in self.state.mem.reserved_file_info.get("links.json", {}).items() if k != "type"}
        skills_data = {k: v for k, v in self.state.mem.reserved_file_info.get("skills.json", {}).items() if k != "type"}
        meta_data = dict(self.state.mem.reserved_file_info.get("meta.json", {}))

        # ---- Personal Info ----
        first_name_tf = styled_textfield(label="First name", value=profile_data.get("first_name", ""), expand=True)
        last_name_tf = styled_textfield(label="Last name", value=profile_data.get("last_name", ""), expand=True)

        def _save_profile(_):
            self.state.mem.update_reserved(
                "profile",
                {"first_name": (first_name_tf.value or "").strip(), "last_name": (last_name_tf.value or "").strip()},
            )
            self.show_snack("Profile saved.", False)

        profile_card = self._card(
            "Personal info",
            [
                ft.Row(spacing=12, controls=[first_name_tf, last_name_tf]),
                ft.Row(alignment=ft.MainAxisAlignment.END, controls=[primary_button("Save profile", on_click=_save_profile)]),
            ],
        )

        # ---- Links ----
        link_fields: dict[str, ft.TextField] = {
            k: styled_textfield(label=k, value=str(v), expand=True)
            for k, v in links_data.items()
        }
        new_link_key = styled_textfield(label="New link label (e.g. Portfolio)", expand=True)
        new_link_val = styled_textfield(label="URL", expand=True)

        def _delete_link(key: str) -> None:
            payload = {k: str(v) for k, v in links_data.items() if k != key}
            self.state.mem.update_reserved("links", payload, merge=False)
            self.refresh()
            self.safe_update()
            self.show_snack(f"Removed link '{key}'.", False)

        def _save_links(_):
            payload = {k: (tf.value or "").strip() for k, tf in link_fields.items() if (tf.value or "").strip()}
            nk = (new_link_key.value or "").strip()
            nv = (new_link_val.value or "").strip()
            if nk and nv:
                payload[nk] = nv
            self.state.mem.update_reserved("links", payload, merge=False)
            self.refresh()
            self.safe_update()
            self.show_snack("Links saved.", False)

        link_rows = [
            ft.Row(
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    tf,
                    ft.IconButton(
                        ft.Icons.DELETE_OUTLINE,
                        icon_size=18,
                        icon_color=DANGER,
                        tooltip=f"Remove {k}",
                        on_click=lambda _, lk=k: _delete_link(lk),
                    ),
                ],
            )
            for k, tf in link_fields.items()
        ]

        links_card = self._card(
            "Links",
            [
                *link_rows,
                ft.Row(spacing=10, controls=[new_link_key, new_link_val]),
                ft.Row(alignment=ft.MainAxisAlignment.END, controls=[primary_button("Save links", on_click=_save_links)]),
            ],
        )

        # ---- Skills ----
        skill_fields: dict[str, ft.TextField] = {
            k: styled_textfield(
                label=k,
                value=", ".join(v) if isinstance(v, list) else str(v),
                expand=True,
            )
            for k, v in skills_data.items()
        }
        new_cat_tf = styled_textfield(label="New category (e.g. Databases)", expand=True)
        new_cat_vals_tf = styled_textfield(label="Skills (comma-separated)", expand=True)

        def _delete_skill_cat(cat: str) -> None:
            payload = {k: v for k, v in skills_data.items() if k != cat}
            self.state.mem.update_reserved("skills", payload, merge=False)
            self.refresh()
            self.safe_update()
            self.show_snack(f"Removed category '{cat}'.", False)

        def _save_skills(_):
            payload = {
                k: [item.strip() for item in (tf.value or "").split(",") if item.strip()]
                for k, tf in skill_fields.items()
            }
            nc = (new_cat_tf.value or "").strip()
            nv = [item.strip() for item in (new_cat_vals_tf.value or "").split(",") if item.strip()]
            if nc and nv:
                payload[nc] = nv
            self.state.mem.update_reserved("skills", payload, merge=False)
            self.refresh()
            self.safe_update()
            self.show_snack("Skills saved.", False)

        skill_rows = [
            ft.Row(
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    tf,
                    ft.IconButton(
                        ft.Icons.DELETE_OUTLINE,
                        icon_size=18,
                        icon_color=DANGER,
                        tooltip=f"Remove {k}",
                        on_click=lambda _, sc=k: _delete_skill_cat(sc),
                    ),
                ],
            )
            for k, tf in skill_fields.items()
        ]

        skills_card = self._card(
            "Skills",
            [
                ft.Text("Comma-separated items per category.", size=12, color=TEXT_MUTED),
                *skill_rows,
                ft.Row(spacing=10, controls=[new_cat_tf, new_cat_vals_tf]),
                ft.Row(alignment=ft.MainAxisAlignment.END, controls=[primary_button("Save skills", on_click=_save_skills)]),
            ],
        )

        # ---- AI Pipeline Settings ----
        provider_dd = ft.Dropdown(
            value=self.state.llm_provider,
            options=[
                ft.dropdown.Option("gemini", "Gemini API (GEMINI_API_KEY)"),
                ft.dropdown.Option("local", "Local OpenAI-compatible server"),
            ],
            bgcolor=BG_CARD,
            border_color=BORDER,
            focused_border_color=ACCENT,
            border_radius=RADIUS_SM,
            expand=True,
        )
        model_tf = styled_textfield(label="Model name", value=self.state.llm_model_name, expand=True)
        base_url_tf = styled_textfield(label="Base URL", value=self.state.llm_base_url, expand=True)
        reranker_tf = styled_textfield(label="Reranker model", value=self.state.reranker_model_name, expand=True)

        def _apply_ai_settings(_):
            self.state.llm_provider = provider_dd.value or "gemini"
            self.state.llm_model_name = (model_tf.value or "").strip() or "gemini-2.5-flash"
            default_url = (
                "http://127.0.0.1:8000/v1"
                if self.state.llm_provider == "local"
                else "https://generativelanguage.googleapis.com/v1beta/openai/"
            )
            self.state.llm_base_url = (base_url_tf.value or "").strip() or default_url
            self.state.reranker_model_name = (reranker_tf.value or "").strip() or "Qwen/Qwen3-Reranker-0.6B"
            self.state.reset_ai_clients()
            self.refresh()
            self.safe_update()
            self._notify()
            self.show_snack("AI pipeline settings updated.", False)

        api_ready = self.state.has_api_key()
        ai_card = self._card(
            "AI Pipeline",
            [
                ft.Row(spacing=10, controls=[provider_dd, model_tf]),
                base_url_tf,
                reranker_tf,
                ft.Row(alignment=ft.MainAxisAlignment.END, controls=[primary_button("Apply settings", on_click=_apply_ai_settings)]),
            ],
            badge=pill_badge(
                "Ready" if api_ready else "Missing key",
                bgcolor=SUCCESS_BG if api_ready else BG_SUBTLE,
                color=SUCCESS if api_ready else TEXT_MUTED,
            ),
        )

        # ---- GitHub OAuth & Sync ----
        gh_connected, gh_state_label = self.state.github_auth_state()
        owner_tf = styled_textfield(
            label="Owner (optional)",
            value=self.github_owner,
            expand=True,
            on_change=lambda e: setattr(self, "github_owner", e.control.value or ""),
        )
        repo_tf = styled_textfield(
            label="Repository name",
            value=self.github_repo,
            expand=True,
            on_change=lambda e: setattr(self, "github_repo", e.control.value or ""),
        )

        device_box: ft.Control = ft.Container()
        if self.device_code is not None:
            device_box = ft.Container(
                bgcolor=BG_TINT,
                border=ft.Border.all(1, ACCENT),
                border_radius=RADIUS_SM,
                padding=14,
                content=ft.Column(
                    spacing=6,
                    controls=[
                        ft.Text("Enter this code on GitHub to authorize:", size=12.5, color=TEXT_SECONDARY),
                        ft.Text(self.device_code.user_code, size=22, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY, selectable=True),
                        ft.Text(self.device_code.verification_uri, size=12.5, color=ACCENT_DARK, selectable=True),
                    ],
                ),
            )

        last_upd = str(meta_data.get("date_updated", ""))[:19] or "Never"
        meta_line = ft.Text(
            f"Memory v{meta_data.get('version', '—')} · Last updated {last_upd} · "
            f"Remote: {'Attached' if meta_data.get('attached_remote') else 'Local only'}",
            size=11.5,
            color=TEXT_MUTED,
        )

        sync_actions = ft.Row(
            spacing=10,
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
                    else pill_badge("Authenticated", bgcolor=SUCCESS_BG, color=SUCCESS)
                ),
                ft.Row(
                    spacing=10,
                    tight=True,
                    controls=[
                        soft_button(
                            "Push to GitHub",
                            icon=ft.Icons.CLOUD_UPLOAD_OUTLINED,
                            disabled=self.github_busy or not gh_connected,
                            on_click=lambda _: self._sync_github(push=True),
                        ),
                        soft_button(
                            "Pull from GitHub",
                            icon=ft.Icons.CLOUD_DOWNLOAD_OUTLINED,
                            disabled=self.github_busy or not gh_connected,
                            on_click=lambda _: self._sync_github(push=False),
                        ),
                    ],
                ),
            ],
        )

        sync_controls: list[ft.Control] = [meta_line]
        if self.device_code is not None:
            sync_controls.append(device_box)
        sync_controls.append(ft.Row(spacing=10, controls=[owner_tf, repo_tf]))
        sync_controls.append(sync_actions)
        if self.github_status:
            sync_controls.append(
                ft.Row(
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.ProgressRing(width=14, height=14, stroke_width=2, color=ACCENT) if self.github_busy else ft.Container(),
                        ft.Text(self.github_status, size=12, color=TEXT_SECONDARY, expand=True),
                    ],
                )
            )

        sync_card = self._card(
            "GitHub Sync",
            sync_controls,
            badge=pill_badge(
                gh_state_label,
                bgcolor=SUCCESS_BG if gh_connected else BG_SUBTLE,
                color=SUCCESS if gh_connected else TEXT_MUTED,
            ),
        )

        self.root.content = ft.Container(
            expand=True,
            padding=ft.Padding.symmetric(horizontal=32, vertical=26),
            content=ft.Column(
                expand=True,
                scroll=ft.ScrollMode.AUTO,
                spacing=20,
                controls=[
                    ft.Text("Profile", size=28, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ft.Container(
                        width=800,
                        content=ft.Column(
                            spacing=18,
                            controls=[profile_card, links_card, skills_card, ai_card, sync_card, ft.Container(height=16)],
                        ),
                    ),
                ],
            ),
        )

    def _card(self, title: str, controls: list[ft.Control], badge: Optional[ft.Control] = None) -> ft.Container:
        header = ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Text(title, size=17, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                badge if badge is not None else ft.Container(),
            ],
        )
        return ft.Container(
            bgcolor=BG_CARD,
            border=ft.Border.all(1, BORDER),
            border_radius=RADIUS_LG,
            padding=22,
            shadow=CARD_SHADOW,
            content=ft.Column(spacing=12, controls=[header, *controls]),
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
