"""Minimalist Profile view for Name, Links, Skills, and Experiences Folder."""

from __future__ import annotations

from typing import Callable, Optional

import flet as ft

from ..state import AppState
from ..theme import (
    BG_CARD,
    BORDER,
    RADIUS_SM,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    outline_button,
)

# Shared visual tokens matching Applications, Experiences, and Settings pages
SURFACE_SOFT = "#FBF8F3"
PEACH_BG = "#FCECD9"
PEACH_FG = "#9A4510"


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
                ft.Icon(icon, size=14, color=PEACH_FG),
                ft.Text(text, size=12, weight=ft.FontWeight.W_600, color=PEACH_FG),
            ],
        )
    else:
        content = text
    return ft.Button(
        content=content,
        height=height,
        on_click=on_click,
        style=ft.ButtonStyle(
            bgcolor={
                ft.ControlState.DEFAULT: PEACH_BG,
                ft.ControlState.HOVERED: "#F5DEC3",
            },
            color=PEACH_FG,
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
    multiline: bool = False,
    min_lines: int = 1,
    max_lines: int = 1,
) -> ft.TextField:
    return ft.TextField(
        value=value,
        hint_text=hint_text,
        expand=True,
        dense=True,
        multiline=multiline,
        min_lines=min_lines,
        max_lines=max_lines,
        shift_enter=multiline,
        border=ft.InputBorder.NONE,
        filled=False,
        content_padding=0,
        color=TEXT_PRIMARY,
        text_size=13.5,
        text_style=ft.TextStyle(color=TEXT_PRIMARY, size=13.5, height=1.42 if multiline else None),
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
    on_blur=None,
    on_submit=None,
    height: int = 38,
    expand: Optional[int | bool] = None,
    width: Optional[int] = None,
) -> ft.Container:
    return ft.Container(
        width=width,
        height=height,
        expand=expand,
        bgcolor=SURFACE_SOFT,
        border=ft.Border.all(1, BORDER),
        border_radius=RADIUS_SM,
        padding=ft.Padding.symmetric(horizontal=11),
        alignment=ft.Alignment(-1, 0),
        content=_bare_input(
            value=value,
            hint_text=hint_text,
            on_change=on_change,
            on_blur=on_blur,
            on_submit=on_submit,
        ),
    )


def _remove_icon(tooltip: str, on_click) -> ft.Container:
    return ft.Container(
        width=26,
        height=26,
        border_radius=4,
        alignment=ft.Alignment(0, 0),
        tooltip=tooltip,
        on_click=on_click,
        content=ft.Icon(ft.Icons.CLOSE, size=14, color=TEXT_MUTED),
    )


class ProfileView:
    """Minimalist profile page backed by profile.json, links.json, skills.json, and experiences dir."""

    def __init__(
        self,
        page: ft.Page,
        state: AppState,
        show_snack: Callable[..., None],
        safe_update: Callable[[], None],
        on_state_changed: Optional[Callable[[], None]] = None,
        on_choose_dir: Optional[Callable[[], None]] = None,
        on_reset_dir: Optional[Callable[[], None]] = None,
    ):
        self.page = page
        self.state = state
        self.show_snack = show_snack
        self.safe_update = safe_update
        self.on_state_changed = on_state_changed
        self.on_choose_dir = on_choose_dir
        self.on_reset_dir = on_reset_dir

        self._status_label = ft.Text("", size=12, color=TEXT_MUTED)
        self.root = ft.Container(expand=True, bgcolor=BG_CARD)
        self.refresh()

    def build(self) -> ft.Control:
        self.refresh()
        return self.root

    def _set_status(self, text: str) -> None:
        self._status_label.value = text
        self.safe_update()

    def _kv_row(
        self,
        label: str,
        value_ctrl: ft.Control,
        *,
        trailing: Optional[ft.Control] = None,
        label_width: int = 140,
        align_top: bool = False,
    ) -> ft.Container:
        controls: list[ft.Control] = [
            ft.Container(
                width=label_width,
                padding=ft.Padding.only(top=2 if align_top else 0),
                content=ft.Text(
                    label,
                    size=13,
                    weight=ft.FontWeight.W_500,
                    color=TEXT_SECONDARY,
                    max_lines=1,
                    overflow=ft.TextOverflow.ELLIPSIS,
                ),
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
                vertical_alignment=ft.CrossAxisAlignment.START if align_top else ft.CrossAxisAlignment.CENTER,
                controls=controls,
            ),
        )

    def refresh(self) -> None:
        profile_data = dict(self.state.mem.reserved_file_info.get("profile.json", {}))
        links_data = {k: v for k, v in self.state.mem.reserved_file_info.get("links.json", {}).items() if k != "type"}
        skills_data = {k: v for k, v in self.state.mem.reserved_file_info.get("skills.json", {}).items() if k != "type"}

        page_header = ft.Container(
            bgcolor=BG_CARD,
            padding=ft.Padding.symmetric(horizontal=22, vertical=20),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text("Profile", size=26, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    self._status_label,
                ],
            ),
        )

        # ---- Name ----
        first_draft = [profile_data.get("first_name", "")]
        last_draft = [profile_data.get("last_name", "")]

        def _save_profile() -> None:
            self.state.mem.update_reserved(
                "profile",
                {"first_name": first_draft[0].strip(), "last_name": last_draft[0].strip()},
            )
            self._set_status("Saved")

        profile_sec = ft.Container(
            padding=ft.Padding.only(top=22, bottom=20),
            content=ft.Column(
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    _micro_label("Name"),
                    ft.Row(
                        spacing=12,
                        controls=[
                            _compact_box(
                                first_draft[0],
                                hint_text="First name",
                                expand=1,
                                on_change=lambda e: first_draft.__setitem__(0, e.control.value or ""),
                                on_blur=lambda _: _save_profile(),
                                on_submit=lambda _: _save_profile(),
                            ),
                            _compact_box(
                                last_draft[0],
                                hint_text="Last name",
                                expand=1,
                                on_change=lambda e: last_draft.__setitem__(0, e.control.value or ""),
                                on_blur=lambda _: _save_profile(),
                                on_submit=lambda _: _save_profile(),
                            ),
                        ],
                    ),
                ],
            ),
        )

        # ---- Links ----
        link_drafts: dict[str, str] = {k: str(v) for k, v in links_data.items()}

        def _persist_links() -> None:
            payload = {k: v.strip() for k, v in link_drafts.items() if v.strip()}
            self.state.mem.update_reserved("links", payload, merge=False)
            self._set_status("Saved")

        def _delete_link(key: str) -> None:
            link_drafts.pop(key, None)
            self.state.mem.update_reserved("links", {k: v for k, v in link_drafts.items() if v.strip()}, merge=False)
            self.refresh()
            self.safe_update()

        link_rows = [
            self._kv_row(
                k,
                _bare_input(
                    str(v),
                    hint_text="https://...",
                    on_change=lambda e, lk=k: link_drafts.__setitem__(lk, e.control.value or ""),
                    on_blur=lambda _: _persist_links(),
                    on_submit=lambda _: _persist_links(),
                ),
                trailing=_remove_icon(f"Remove {k}", lambda _, lk=k: _delete_link(lk)),
                label_width=120,
            )
            for k, v in links_data.items()
        ]

        new_link_k = [""]
        new_link_v = [""]

        def _add_link(_) -> None:
            nk = new_link_k[0].strip()
            nv = new_link_v[0].strip()
            if not nk or not nv:
                return
            link_drafts[nk] = nv
            self.state.mem.update_reserved("links", link_drafts, merge=False)
            self.refresh()
            self.safe_update()

        links_sec = ft.Container(
            padding=ft.Padding.symmetric(vertical=20),
            content=ft.Column(
                spacing=4,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Container(padding=ft.Padding.only(bottom=6), content=_micro_label("Links")),
                    *link_rows,
                    ft.Container(
                        padding=ft.Padding.only(top=10),
                        content=ft.Row(
                            spacing=8,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                _compact_box(
                                    hint_text="New label",
                                    width=155,
                                    height=34,
                                    on_change=lambda e: new_link_k.__setitem__(0, e.control.value or ""),
                                    on_submit=_add_link,
                                ),
                                _compact_box(
                                    hint_text="https://...",
                                    expand=1,
                                    height=34,
                                    on_change=lambda e: new_link_v.__setitem__(0, e.control.value or ""),
                                    on_submit=_add_link,
                                ),
                                _soft_action_button("Add", on_click=_add_link),
                            ],
                        ),
                    ),
                ],
            ),
        )

        # ---- Skills ----
        skill_drafts: dict[str, list[str]] = {
            k: list(v) if isinstance(v, list) else [str(v)]
            for k, v in skills_data.items()
        }

        def _persist_skills() -> None:
            self.state.mem.update_reserved("skills", skill_drafts, merge=False)
            self._set_status("Saved")

        def _set_skill_draft(key: str, raw: str) -> None:
            skill_drafts[key] = [item.strip() for item in raw.split(",") if item.strip()]

        def _delete_skill(key: str) -> None:
            skill_drafts.pop(key, None)
            self.state.mem.update_reserved("skills", skill_drafts, merge=False)
            self.refresh()
            self.safe_update()

        skill_rows = [
            self._kv_row(
                k,
                _bare_input(
                    ", ".join(v) if isinstance(v, list) else str(v),
                    hint_text="Comma-separated skills",
                    multiline=True,
                    min_lines=1,
                    max_lines=6,
                    on_change=lambda e, sc=k: _set_skill_draft(sc, e.control.value or ""),
                    on_blur=lambda _: _persist_skills(),
                    on_submit=lambda _: _persist_skills(),
                ),
                trailing=_remove_icon(f"Remove {k}", lambda _, sc=k: _delete_skill(sc)),
                label_width=155,
                align_top=True,
            )
            for k, v in skills_data.items()
        ]

        new_cat_k = [""]
        new_cat_v = [""]

        def _add_skill(_) -> None:
            nc = new_cat_k[0].strip()
            nv = [item.strip() for item in new_cat_v[0].split(",") if item.strip()]
            if not nc or not nv:
                return
            skill_drafts[nc] = nv
            self.state.mem.update_reserved("skills", skill_drafts, merge=False)
            self.refresh()
            self.safe_update()

        skills_sec = ft.Container(
            padding=ft.Padding.symmetric(vertical=20),
            content=ft.Column(
                spacing=4,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Container(padding=ft.Padding.only(bottom=6), content=_micro_label("Skills")),
                    *skill_rows,
                    ft.Container(
                        padding=ft.Padding.only(top=10),
                        content=ft.Row(
                            spacing=8,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                _compact_box(
                                    hint_text="New category",
                                    width=155,
                                    height=34,
                                    on_change=lambda e: new_cat_k.__setitem__(0, e.control.value or ""),
                                    on_submit=_add_skill,
                                ),
                                _compact_box(
                                    hint_text="Comma-separated skills",
                                    expand=1,
                                    height=34,
                                    on_change=lambda e: new_cat_v.__setitem__(0, e.control.value or ""),
                                    on_submit=_add_skill,
                                ),
                                _soft_action_button("Add", on_click=_add_skill),
                            ],
                        ),
                    ),
                ],
            ),
        )

        # ---- Experiences Folder ----
        _, exp_display_path = self.state.experiences_dir_display()
        is_default_dir = self.state.is_default_experiences_dir()
        folder_actions: list[ft.Control] = []
        if self.on_reset_dir and not is_default_dir:
            folder_actions.append(outline_button("Reset", on_click=lambda _: self.on_reset_dir()))
        if self.on_choose_dir:
            folder_actions.append(
                _soft_action_button("Change", icon=ft.Icons.FOLDER_OPEN_OUTLINED, on_click=lambda _: self.on_choose_dir())
            )

        folder_sec = ft.Container(
            padding=ft.Padding.symmetric(vertical=18),
            content=ft.Column(
                spacing=8,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    _micro_label("Experiences Folder"),
                    ft.Row(
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Icon(ft.Icons.FOLDER_OUTLINED, size=16, color=TEXT_MUTED),
                            ft.Text(
                                exp_display_path,
                                size=13,
                                color=TEXT_PRIMARY,
                                selectable=True,
                                expand=True,
                                max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS,
                            ),
                            *folder_actions,
                        ],
                    ),
                ],
            ),
        )

        body_col = ft.Column(
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                profile_sec,
                ft.Divider(height=1, color=BORDER),
                links_sec,
                ft.Divider(height=1, color=BORDER),
                skills_sec,
                ft.Divider(height=1, color=BORDER),
                folder_sec,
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
