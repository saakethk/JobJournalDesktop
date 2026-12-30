"""Applications Kanban board, detail drawer, and new-application wizard."""

from __future__ import annotations

from typing import Any, Callable, Literal, Optional

import flet as ft

from ....backend import (
    STAGES,
    ApplicationRecord,
    JobJournalAPI,
    StageType,
)
from ...ui.components import SearchBar
from ...ui.tokens import (
    BG_CANVAS,
    BG_CARD,
    BORDER,
    BRAND,
    BRAND_HOVER,
    CARD_SHADOW,
    PEACH_BG,
    PEACH_FG,
    RADIUS_LG,
    RADIUS_SM,
    SURFACE_SOFT,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)

from .board import BoardMixin
from .detail_drawer import DetailDrawerMixin
from .wizard import WizardMixin


class ApplicationsView(BoardMixin, DetailDrawerMixin, WizardMixin):
    """Renders the Applications Kanban board, slide-over drawers, and live generation progress."""

    def __init__(
        self,
        page: ft.Page,
        state: JobJournalAPI,
        on_open_builder: Callable[[ApplicationRecord, Literal["resume", "cover_letter"]], None],
        show_snack: Callable[..., None],
        safe_update: Callable[[], None],
        on_state_changed: Optional[Callable[[], None]] = None,
        on_require_ai: Optional[Callable[[], None]] = None,
        on_export_doc: Optional[Callable[[ApplicationRecord, Literal["resume", "cover_letter"], Literal["pdf", "docx"]], None]] = None,
        on_generate_doc: Optional[Callable[[ApplicationRecord, Literal["resume", "cover_letter"]], None]] = None,
        is_generating_doc: Optional[Callable[[str, Literal["resume", "cover_letter"]], bool]] = None,
    ):
        self.page = page
        self.state = state
        self.on_open_builder = on_open_builder
        self.show_snack = show_snack
        self.safe_update = safe_update
        self.on_state_changed = on_state_changed
        self.on_require_ai = on_require_ai
        self.on_export_doc = on_export_doc
        self.on_generate_doc = on_generate_doc
        self.is_generating_doc = is_generating_doc

        self.search_query: str = ""
        self._search_bar = SearchBar("Search company or role", on_change=self._apply_search_query)
        self._search_field = self._search_bar.field
        self._search_clear_btn = self._search_bar.clear_btn
        self._search_box = self._search_bar.control
        self._board_container = ft.Container(expand=True, padding=0)
        self._col_scrolls: dict[StageType, ft.Column] = {
            st: ft.Column(
                key=f"app_col_scroll_{st}",
                spacing=10,
                scroll=ft.ScrollMode.AUTO,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                expand=True,
                controls=[],
            )
            for st in STAGES
        }
        self._rejected_scroll = ft.Column(
            key="app_rejected_scroll",
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[],
        )
        self._detail_scroll = ft.Column(
            key="app_detail_scroll",
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            spacing=18,
            controls=[],
        )
        self._last_detail_app_id: Optional[str] = None
        self.selected_app_id: Optional[str] = None
        self.wizard_step: Optional[int] = None
        self.busy_message: Optional[str] = None
        self._dragging_app_id: Optional[str] = None
        self._hover_stage: Optional[StageType] = None
        self._show_rejected: bool = False
        self._reqs_expanded: bool = False
        self._jd_expanded: bool = False

        # Wizard draft state
        self.wiz_jd: str = ""
        self.wiz_company: str = ""
        self.wiz_role: str = ""
        self.wiz_deadline: str = ""
        self.wiz_stage: StageType = "Saved"
        self.wiz_parsed_from_posting: bool = False
        self.wiz_used_ai: bool = False
        self.wiz_parsed_desc: Optional[dict[str, Any]] = None
        self._last_parsed_jd: str = ""
        self._progress_text = ft.Text("", size=13, color=TEXT_SECONDARY, text_align=ft.TextAlign.CENTER)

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
        was_busy = self.busy_message is not None
        self.busy_message = msg
        if was_busy and msg is not None:
            self._progress_text.value = msg
            self.safe_update()
            return
        self._notify_shell()

    def refresh(self) -> None:
        self._search_bar.sync(self.search_query)

        new_btn = ft.Button(
            content="+ New application",
            height=40,
            on_click=lambda _: self._open_wizard(1),
            style=ft.ButtonStyle(
                bgcolor={
                    ft.ControlState.DEFAULT: BRAND,
                    ft.ControlState.HOVERED: BRAND_HOVER,
                },
                color="#FFFFFF",
                text_style=ft.TextStyle(size=13.5, weight=ft.FontWeight.W_600),
                shape=ft.RoundedRectangleBorder(radius=RADIUS_SM),
                padding=ft.Padding.symmetric(horizontal=16),
                elevation=0,
            ),
        )

        rejected_count = sum(1 for a in self.state.list_applications() if a.stage == "Rejected")
        rejected_toggle = ft.Container(
            height=40,
            padding=ft.Padding.symmetric(horizontal=14),
            border_radius=RADIUS_SM,
            bgcolor=PEACH_BG if self._show_rejected else SURFACE_SOFT,
            border=ft.Border.all(1, BRAND if self._show_rejected else BORDER),
            alignment=ft.Alignment(0, 0),
            on_click=lambda _: self._toggle_rejected(),
            content=ft.Row(
                tight=True,
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(
                        ft.Icons.ARCHIVE_OUTLINED,
                        size=15,
                        color=PEACH_FG if self._show_rejected else TEXT_SECONDARY,
                    ),
                    ft.Text(
                        f"Rejected ({rejected_count})",
                        size=13,
                        weight=ft.FontWeight.W_600 if self._show_rejected else ft.FontWeight.W_500,
                        color=PEACH_FG if self._show_rejected else TEXT_SECONDARY,
                    ),
                ],
            ),
        )

        header = ft.Container(
            bgcolor=BG_CARD,
            padding=ft.Padding.symmetric(horizontal=22, vertical=20),
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text("Applications", size=26, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                    ft.Row(
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[self._search_box, rejected_toggle, new_btn],
                    ),
                ],
            ),
        )

        self._board_container.content = (
            self._build_rejected_view() if self._show_rejected else self._build_columns_row()
        )

        board = ft.Container(
            expand=True,
            bgcolor=BG_CARD,
            content=ft.Column(
                spacing=0,
                expand=True,
                controls=[
                    header,
                    ft.Divider(height=1, color=BORDER),
                    self._board_container,
                ],
            ),
        )

        self.root.content = board

    def get_overlays(self) -> list[ft.Control]:
        """Returns full-window overlays (drawers and progress modal) to render above the sidebar."""
        layers: list[ft.Control] = []
        if self.selected_app_id is not None:
            app = self.state.get_application(self.selected_app_id)
            if app is not None:
                layers.append(
                    self._wrap_drawer(
                        self._build_detail_drawer(app),
                        on_dismiss=self._close_drawers,
                        bgcolor=BG_CARD,
                        padding=0,
                    )
                )
        if self.wizard_step is not None:
            content = self._build_wizard_step1() if self.wizard_step == 1 else self._build_wizard_step2()
            layers.append(self._wrap_drawer(content, on_dismiss=self._close_drawers, bgcolor=BG_CARD, padding=0))
        if self.busy_message:
            layers.append(self._build_progress_overlay(self.busy_message))
        return layers

    def _build_progress_overlay(self, message: str) -> ft.Control:
        self._progress_text.value = message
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
                        ft.ProgressRing(color=BRAND, stroke_width=3, width=34, height=34),
                        ft.Text("Working on it...", size=16, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                        self._progress_text,
                    ],
                ),
            ),
        )

__all__ = ["ApplicationsView"]
