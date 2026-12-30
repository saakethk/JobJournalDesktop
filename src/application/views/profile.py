"""Minimalist Profile view for Name, Links, and Skills."""

from __future__ import annotations

from typing import Callable, Optional

import flet as ft

from ...backend import JobJournalAPI
from ..ui.components import (
    bare_input,
    compact_box,
    icon_action,
    kv_row,
    micro_label,
    soft_action_button,
)
from ..ui.tokens import (
    BG_CARD,
    BORDER,
    TEXT_MUTED,
    TEXT_PRIMARY,
)


class ProfileView:
    """Minimalist profile page backed by profile.json, links.json, and skills.json."""

    def __init__(
        self,
        page: ft.Page,
        state: JobJournalAPI,
        show_snack: Callable[..., None],
        safe_update: Callable[[], None],
        on_state_changed: Optional[Callable[[], None]] = None,
    ):
        self.page = page
        self.state = state
        self.show_snack = show_snack
        self.safe_update = safe_update
        self.on_state_changed = on_state_changed

        self._status_label = ft.Text("", size=12, color=TEXT_MUTED)
        self._header_host = ft.Container()
        self._body_col = ft.Column(spacing=0, horizontal_alignment=ft.CrossAxisAlignment.STRETCH, controls=[])
        self._scroll_col = ft.Column(
            key="profile_scroll",
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[ft.Container(width=680, content=self._body_col)],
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
                    ft.Container(
                        expand=True,
                        padding=ft.Padding.symmetric(horizontal=36, vertical=10),
                        content=self._scroll_col,
                    ),
                ],
            ),
        )
        self.refresh()

    def build(self) -> ft.Control:
        self.refresh()
        return self.root

    def _set_status(self, text: str) -> None:
        self._status_label.value = text
        self.safe_update()

    def _build_name_section(self) -> ft.Control:
        profile_data = self.state.get_profile()
        first_draft = [profile_data.get("first_name", "")]
        last_draft = [profile_data.get("last_name", "")]

        def _save_profile() -> None:
            self.state.update_profile(first_draft[0], last_draft[0])
            self._set_status("Saved")

        return ft.Container(
            padding=ft.Padding.only(top=22, bottom=20),
            content=ft.Column(
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    micro_label("Name"),
                    ft.Row(
                        spacing=12,
                        controls=[
                            compact_box(
                                first_draft[0],
                                hint_text="First name",
                                expand=1,
                                on_change=lambda e: first_draft.__setitem__(0, e.control.value or ""),
                                on_blur=lambda _: _save_profile(),
                                on_submit=lambda _: _save_profile(),
                            ),
                            compact_box(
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

    def _build_links_section(self) -> ft.Control:
        links_data = self.state.get_links()
        link_drafts: dict[str, str] = dict(links_data)

        def _persist_links() -> None:
            self.state.update_links(link_drafts)
            self._set_status("Saved")

        def _delete_link(key: str) -> None:
            link_drafts.pop(key, None)
            self.state.update_links(link_drafts)
            self.refresh()
            self.safe_update()

        rows = [
            kv_row(
                k,
                bare_input(
                    str(v),
                    hint_text="https://...",
                    on_change=lambda e, lk=k: link_drafts.__setitem__(lk, e.control.value or ""),
                    on_blur=lambda _: _persist_links(),
                    on_submit=lambda _: _persist_links(),
                ),
                trailing=icon_action(
                    ft.Icons.CLOSE,
                    f"Remove {k}",
                    lambda _, lk=k: _delete_link(lk),
                    size=14,
                    box_width=26,
                    box_height=26,
                    radius=4,
                ),
                label_width=120,
            )
            for k, v in links_data.items()
        ]

        new_key = [""]
        new_val = [""]

        def _add_link(_) -> None:
            nk, nv = new_key[0].strip(), new_val[0].strip()
            if not nk or not nv:
                return
            link_drafts[nk] = nv
            self.state.update_links(link_drafts)
            self.refresh()
            self.safe_update()

        return ft.Container(
            padding=ft.Padding.symmetric(vertical=20),
            content=ft.Column(
                spacing=4,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Container(padding=ft.Padding.only(bottom=6), content=micro_label("Links")),
                    *rows,
                    ft.Container(
                        padding=ft.Padding.only(top=10),
                        content=ft.Row(
                            spacing=8,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                compact_box(
                                    hint_text="New label",
                                    width=155,
                                    height=34,
                                    on_change=lambda e: new_key.__setitem__(0, e.control.value or ""),
                                    on_submit=_add_link,
                                ),
                                compact_box(
                                    hint_text="https://...",
                                    expand=1,
                                    height=34,
                                    on_change=lambda e: new_val.__setitem__(0, e.control.value or ""),
                                    on_submit=_add_link,
                                ),
                                soft_action_button("Add", on_click=_add_link),
                            ],
                        ),
                    ),
                ],
            ),
        )

    def _build_skills_section(self) -> ft.Control:
        skills_data = self.state.get_skills()
        skill_drafts: dict[str, list[str]] = {k: list(v) for k, v in skills_data.items()}

        def _persist_skills() -> None:
            self.state.update_skills(skill_drafts)
            self._set_status("Saved")

        def _set_draft(key: str, raw: str) -> None:
            skill_drafts[key] = [item.strip() for item in raw.split(",") if item.strip()]

        def _delete_skill(key: str) -> None:
            skill_drafts.pop(key, None)
            self.state.update_skills(skill_drafts)
            self.refresh()
            self.safe_update()

        rows = [
            kv_row(
                k,
                bare_input(
                    ", ".join(v) if isinstance(v, list) else str(v),
                    hint_text="Comma-separated skills",
                    multiline=True,
                    min_lines=1,
                    max_lines=6,
                    on_change=lambda e, sc=k: _set_draft(sc, e.control.value or ""),
                    on_blur=lambda _: _persist_skills(),
                    on_submit=lambda _: _persist_skills(),
                ),
                trailing=icon_action(
                    ft.Icons.CLOSE,
                    f"Remove {k}",
                    lambda _, sc=k: _delete_skill(sc),
                    size=14,
                    box_width=26,
                    box_height=26,
                    radius=4,
                ),
                label_width=155,
                align_top=True,
            )
            for k, v in skills_data.items()
        ]

        new_cat = [""]
        new_vals = [""]

        def _add_skill(_) -> None:
            nc = new_cat[0].strip()
            nv = [item.strip() for item in new_vals[0].split(",") if item.strip()]
            if not nc or not nv:
                return
            skill_drafts[nc] = nv
            self.state.update_skills(skill_drafts)
            self.refresh()
            self.safe_update()

        return ft.Container(
            padding=ft.Padding.symmetric(vertical=20),
            content=ft.Column(
                spacing=4,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Container(padding=ft.Padding.only(bottom=6), content=micro_label("Skills")),
                    *rows,
                    ft.Container(
                        padding=ft.Padding.only(top=10),
                        content=ft.Row(
                            spacing=8,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                compact_box(
                                    hint_text="New category",
                                    width=155,
                                    height=34,
                                    on_change=lambda e: new_cat.__setitem__(0, e.control.value or ""),
                                    on_submit=_add_skill,
                                ),
                                compact_box(
                                    hint_text="Comma-separated skills",
                                    expand=1,
                                    height=34,
                                    on_change=lambda e: new_vals.__setitem__(0, e.control.value or ""),
                                    on_submit=_add_skill,
                                ),
                                soft_action_button("Add", on_click=_add_skill),
                            ],
                        ),
                    ),
                ],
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
                    ft.Text("Profile", size=26, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    self._status_label,
                ],
            ),
        )

        self._header_host.content = header
        self._body_col.controls = [
            self._build_name_section(),
            ft.Divider(height=1, color=BORDER),
            self._build_links_section(),
            ft.Divider(height=1, color=BORDER),
            self._build_skills_section(),
            ft.Container(height=28),
        ]
