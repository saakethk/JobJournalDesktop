"""Main Flet application shell for Job Journal."""

from __future__ import annotations

from typing import Callable, Literal, Optional

import flet as ft

from .state import ApplicationRecord, AppState
from .theme import (
    ACCENT,
    BG_CANVAS,
    BG_SIDEBAR,
    BORDER,
    DANGER,
    RADIUS_SM,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    status_dot,
)
from .views.applications import ApplicationsView
from .views.builder import DocumentBuilderView
from .views.experiences import ExperiencesView
from .views.profile import ProfileView


class JobJournalApp:
    """Top-level controller managing sidebar navigation, status, and Document Builder."""

    def __init__(self, page: ft.Page):
        self.page = page
        self.page.title = "Job Journal"
        self.page.bgcolor = BG_CANVAS
        self.page.padding = 0
        self.page.window.width = 1320
        self.page.window.height = 840
        self.page.window.min_width = 980
        self.page.window.min_height = 660

        self.state = AppState()
        self.active_tab: Literal["applications", "experiences", "profile"] = "applications"
        self.builder_view: Optional[DocumentBuilderView] = None

        self.applications_view = ApplicationsView(
            page=self.page,
            state=self.state,
            on_open_builder=self.open_builder,
            show_snack=self.show_snack,
            safe_update=self.safe_update,
            on_state_changed=self.refresh_sidebar_status,
        )
        self.experiences_view = ExperiencesView(
            page=self.page,
            state=self.state,
            show_snack=self.show_snack,
            on_memory_changed=self.refresh_sidebar_status,
        )
        self.profile_view = ProfileView(
            page=self.page,
            state=self.state,
            show_snack=self.show_snack,
            safe_update=self.safe_update,
            on_state_changed=self.refresh_sidebar_status,
        )

        self.root = ft.Container(expand=True, bgcolor=BG_CANVAS)
        self.page.add(self.root)
        self.render()

    def safe_update(self) -> None:
        try:
            self.page.update()
        except Exception:
            pass

    def show_snack(
        self,
        message: str,
        is_error: bool = False,
        action_label: Optional[str] = None,
        on_action: Optional[Callable[[], None]] = None,
    ) -> None:
        snack = ft.SnackBar(
            content=ft.Text(message, color="#FFFFFF", size=13),
            bgcolor=DANGER if is_error else TEXT_PRIMARY,
            show_close_icon=True,
            close_icon_color="#FFFFFF",
            action=action_label,
            on_action=(lambda _: on_action()) if (action_label and on_action) else None,
            duration=4500 if action_label else 3500,
        )
        self.page.overlay.append(snack)
        snack.open = True
        self.safe_update()

    def refresh_sidebar_status(self) -> None:
        if self.builder_view is None:
            self.render()
            self.safe_update()

    def open_builder(self, app: ApplicationRecord, mode: Literal["resume", "cover_letter"]) -> None:
        self.builder_view = DocumentBuilderView(
            page=self.page,
            state=self.state,
            app=app,
            initial_mode=mode,
            on_back=self.close_builder,
            show_snack=self.show_snack,
            safe_update=self.safe_update,
        )
        self.render()
        self.safe_update()

    def close_builder(self) -> None:
        self.builder_view = None
        self.active_tab = "applications"
        self.render()
        self.safe_update()

    def _switch_tab(self, tab: Literal["applications", "experiences", "profile"]) -> None:
        self.active_tab = tab
        self.builder_view = None
        self.render()
        self.safe_update()

    def _build_sidebar(self) -> ft.Control:
        logo = ft.Row(
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Container(
                    width=34,
                    height=34,
                    border_radius=RADIUS_SM,
                    bgcolor=ACCENT,
                    alignment=ft.Alignment(0, 0),
                    content=ft.Text("J", size=20, weight=ft.FontWeight.BOLD, color="#FFFFFF"),
                ),
                ft.Column(
                    spacing=0,
                    controls=[
                        ft.Text("Job", size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY, height=1.05),
                        ft.Text("Journal", size=14, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY, height=1.05),
                    ],
                ),
            ],
        )

        def _nav_item(label: str, icon: str, key: Literal["applications", "experiences", "profile"]) -> ft.Container:
            active = self.active_tab == key
            return ft.Container(
                bgcolor=ACCENT if active else "transparent",
                border_radius=RADIUS_SM,
                padding=ft.Padding.symmetric(horizontal=14, vertical=11),
                on_click=lambda _, k=key: self._switch_tab(k),
                content=ft.Row(
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Icon(icon, size=18, color="#FFFFFF" if active else TEXT_PRIMARY),
                        ft.Text(
                            label,
                            size=14,
                            weight=ft.FontWeight.W_600 if active else ft.FontWeight.W_500,
                            color="#FFFFFF" if active else TEXT_PRIMARY,
                        ),
                    ],
                ),
            )

        ai_ready = self.state.has_api_key()
        ai_label = f"{'Local' if self.state.llm_provider == 'local' else 'AI'} ready" if ai_ready else "Local only"
        doc_count = len(self.state.mem.docs)
        app_count = len(self.state.store.applications)

        footer = ft.Container(
            border=ft.Border.only(top=ft.BorderSide(1, BORDER)),
            padding=ft.Padding.only(top=14, left=6, right=6),
            content=ft.Column(
                spacing=6,
                controls=[
                    ft.Row(
                        spacing=7,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            status_dot(ai_ready),
                            ft.Text(ai_label, size=11.5, color=TEXT_SECONDARY, weight=ft.FontWeight.W_500),
                        ],
                    ),
                    ft.Text(
                        f"{doc_count} experience{'s' if doc_count != 1 else ''} · {app_count} app{'s' if app_count != 1 else ''}",
                        size=11,
                        color=TEXT_MUTED,
                    ),
                ],
            ),
        )

        return ft.Container(
            width=215,
            bgcolor=BG_SIDEBAR,
            border=ft.Border.only(right=ft.BorderSide(1, BORDER)),
            padding=ft.Padding.symmetric(horizontal=14, vertical=22),
            content=ft.Column(
                expand=True,
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Column(
                        spacing=24,
                        controls=[
                            ft.Container(padding=ft.Padding.only(left=6), content=logo),
                            ft.Column(
                                spacing=6,
                                controls=[
                                    _nav_item("Applications", ft.Icons.VIEW_KANBAN_OUTLINED, "applications"),
                                    _nav_item("Experiences", ft.Icons.WORK_OUTLINE, "experiences"),
                                    _nav_item("Profile", ft.Icons.PERSON_OUTLINE, "profile"),
                                ],
                            ),
                        ],
                    ),
                    footer,
                ],
            ),
        )

    def render(self) -> None:
        if self.builder_view is not None:
            self.root.content = self.builder_view.build()
            return

        if self.active_tab == "applications":
            content = self.applications_view.build()
            overlays = self.applications_view.get_overlays()
        elif self.active_tab == "experiences":
            content = self.experiences_view.build()
            overlays = self.experiences_view.get_overlays()
        else:
            content = self.profile_view.build()
            overlays = []

        main_row = ft.Row(
            expand=True,
            spacing=0,
            controls=[self._build_sidebar(), content],
        )
        if overlays:
            self.root.content = ft.Stack(expand=True, controls=[main_row, *overlays])
        else:
            self.root.content = main_row


def main(page: ft.Page) -> None:
    JobJournalApp(page)


def run() -> None:
    ft.run(main)
