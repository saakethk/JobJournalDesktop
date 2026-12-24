"""Main Flet application shell for Job Journal."""

from __future__ import annotations

import logging
from pathlib import Path
import sys
import threading
from typing import Any, Callable, Literal, Optional
import uuid

import flet as ft

from ..backend import ApplicationRecord, JobJournalAPI, create_api
from .ui.components import show_ai_required_dialog, show_error_dialog
from .ui.tokens import (
    ACCENT,
    ACCENT_DARK,
    BG_CANVAS,
    BG_CARD,
    BG_SIDEBAR,
    BORDER,
    DANGER,
    RADIUS_MD,
    RADIUS_SM,
    SUCCESS,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)
from .views.applications import ApplicationsView
from .views.builder import DocumentBuilderView
from .views.experiences import ExperiencesView
from .views.profile import ProfileView
from .views.settings import SettingsView

logger = logging.getLogger(__name__)

TabKey = Literal["applications", "experiences", "profile", "settings"]
_MAX_BG_QUEUE = 3
def _resolve_assets_dir() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass) / "assets"
    return Path(__file__).resolve().parents[2] / "assets"


ASSETS_DIR = _resolve_assets_dir()


class JobJournalApp:
    """Top-level controller managing sidebar navigation, native file pickers, and overlays."""

    def __init__(self, page: ft.Page, backend: Optional[JobJournalAPI] = None):
        self.page = page
        self.page.title = "Job Journal"
        self.page.theme_mode = ft.ThemeMode.LIGHT
        self.page.bgcolor = BG_CANVAS
        self.page.padding = 0
        self.page.window.width = 1320
        self.page.window.height = 840
        self.page.window.min_width = 980
        self.page.window.min_height = 660

        self.state: JobJournalAPI = backend if backend is not None else create_api()
        self.active_tab: TabKey = "applications"
        self.builder_view: Optional[DocumentBuilderView] = None
        self._bg_tasks: list[dict[str, Any]] = []
        self._queue_lock = threading.Lock()
        self._queue_running: bool = False
        self._task_box_host = ft.Container(visible=False)

        self._folder_picker = self._register_file_picker()
        self._apps_folder_picker = self._register_file_picker()
        self._image_picker = self._register_file_picker()
        self._save_picker = self._register_file_picker()

        self.applications_view = ApplicationsView(
            page=self.page,
            state=self.state,
            on_open_builder=self.open_builder,
            show_snack=self.show_snack,
            safe_update=self.safe_update,
            on_state_changed=self.refresh_sidebar_status,
            on_require_ai=self.show_ai_required_dialog,
            on_export_doc=self.export_document,
            on_generate_doc=self.start_generation_task,
            is_generating_doc=self.is_generating_doc,
        )
        self.experiences_view = ExperiencesView(
            page=self.page,
            state=self.state,
            show_snack=self.show_snack,
            on_memory_changed=self.refresh_sidebar_status,
            on_choose_dir=self.choose_experiences_dir,
            on_pick_image=self.pick_experience_images,
        )
        self.profile_view = ProfileView(
            page=self.page,
            state=self.state,
            show_snack=self.show_snack,
            safe_update=self.safe_update,
            on_state_changed=self.refresh_sidebar_status,
        )
        self.settings_view = SettingsView(
            page=self.page,
            state=self.state,
            show_snack=self.show_snack,
            safe_update=self.safe_update,
            on_state_changed=self.refresh_sidebar_status,
            on_choose_dir=self.choose_experiences_dir,
            on_reset_dir=self.reset_experiences_dir,
            on_choose_apps_dir=self.choose_apps_dir,
            on_reset_apps_dir=self.reset_apps_dir,
        )

        self.root = ft.Container(expand=True, bgcolor=BG_CANVAS)
        self.page.add(self.root)
        self.render()

    def _register_file_picker(self) -> Optional[ft.FilePicker]:
        try:
            picker = ft.FilePicker()
            if hasattr(self.page, "services") and picker not in self.page.services:
                self.page.services.append(picker)
            return picker
        except Exception as exc:
            logger.debug("FilePicker registration unavailable: %s", exc)
            return None

    def safe_update(self) -> None:
        try:
            self.page.update()
        except Exception as exc:
            logger.warning("page.update failed: %s", exc)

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

    def pick_experience_images(self) -> None:
        if self._image_picker is None or not hasattr(self.page, "run_task"):
            self.show_snack("Image picker is unavailable in this environment.", True)
            return
        self.page.run_task(self._pick_experience_images_async)

    async def _pick_experience_images_async(self) -> None:
        if self._image_picker is None:
            return
        try:
            files = await self._image_picker.pick_files(
                dialog_title="Add image",
                file_type=ft.FilePickerFileType.IMAGE,
                allow_multiple=True,
            )
            if not files:
                return
            paths = [f.path for f in files if getattr(f, "path", None)]
            if paths:
                self.experiences_view.add_images_from_paths(paths)
        except Exception as exc:
            logger.warning("Image picker failed: %s", exc)
            self.show_snack(f"Could not open image picker: {exc}", True)

    def choose_experiences_dir(self) -> None:
        if self._folder_picker is None or not hasattr(self.page, "run_task"):
            self.show_snack("Folder picker is unavailable in this environment.", True)
            return
        self.page.run_task(self._choose_experiences_dir_async)

    async def _choose_experiences_dir_async(self) -> None:
        if self._folder_picker is None:
            return
        try:
            exp_dir = self.state.get_experiences_dir()
            initial = str(exp_dir) if exp_dir.exists() else None
            selected = await self._folder_picker.get_directory_path(
                dialog_title="Choose experiences folder",
                initial_directory=initial,
            )
            if selected:
                self.apply_experiences_dir(selected)
        except Exception as exc:
            logger.warning("Folder picker failed: %s", exc)
            self.show_snack(f"Could not open folder picker: {exc}", True)

    def _reload_memory_views(self) -> None:
        self.experiences_view.on_memory_dir_changed()
        self.profile_view.refresh()
        self.settings_view.refresh()
        self.render()
        self.safe_update()

    def apply_experiences_dir(self, new_dir: str) -> None:
        try:
            count, created = self.state.set_experiences_dir(new_dir, persist=True, init_if_missing=True)
            short_name, _ = self.state.get_experiences_dir_display()
            self._reload_memory_views()
            if created and count == 0:
                self.show_snack(f"Initialized empty experiences folder '{short_name}'.", False)
            elif created:
                self.show_snack(
                    f"Loaded {count} experience{'s' if count != 1 else ''} from '{short_name}' (added missing setup files).",
                    False,
                )
            else:
                self.show_snack(
                    f"Loaded {count} experience{'s' if count != 1 else ''} from '{short_name}'.",
                    False,
                )
        except Exception as exc:
            self.show_snack(f"Could not load folder: {exc}", True)

    def reset_experiences_dir(self) -> None:
        try:
            count = self.state.reset_experiences_dir(persist=True)
            self._reload_memory_views()
            self.show_snack(
                f"Reset to default folder ({count} experience{'s' if count != 1 else ''}).",
                False,
            )
        except Exception as exc:
            self.show_snack(f"Could not reset folder: {exc}", True)

    def choose_apps_dir(self) -> None:
        if self._apps_folder_picker is None or not hasattr(self.page, "run_task"):
            self.show_snack("Folder picker is unavailable in this environment.", True)
            return
        self.page.run_task(self._choose_apps_dir_async)

    async def _choose_apps_dir_async(self) -> None:
        if self._apps_folder_picker is None:
            return
        try:
            apps_dir = self.state.get_apps_dir()
            initial = str(apps_dir) if apps_dir.exists() else None
            selected = await self._apps_folder_picker.get_directory_path(
                dialog_title="Choose applications database folder",
                initial_directory=initial,
            )
            if selected:
                self.apply_apps_dir(selected)
        except Exception as exc:
            logger.warning("Applications folder picker failed: %s", exc)
            self.show_snack(f"Could not open folder picker: {exc}", True)

    def apply_apps_dir(self, new_dir: str) -> None:
        try:
            count = self.state.set_apps_dir(new_dir, persist=True)
            short_name, _ = self.state.get_apps_dir_display()
            self.applications_view.refresh()
            self.settings_view.refresh()
            self.render()
            self.safe_update()
            self.show_snack(
                f"Using applications.db in '{short_name}' ({count} application{'s' if count != 1 else ''}).",
                False,
            )
        except Exception as exc:
            self.show_snack(f"Could not switch applications folder: {exc}", True)

    def reset_apps_dir(self) -> None:
        try:
            count = self.state.reset_apps_dir(persist=True)
            self.applications_view.refresh()
            self.settings_view.refresh()
            self.render()
            self.safe_update()
            self.show_snack(
                f"Reset applications.db to default folder ({count} application{'s' if count != 1 else ''}).",
                False,
            )
        except Exception as exc:
            self.show_snack(f"Could not reset applications folder: {exc}", True)

    def export_document(
        self,
        app: ApplicationRecord,
        mode: Literal["resume", "cover_letter"],
        fmt: Literal["pdf", "docx"],
    ) -> None:
        if self._save_picker is None or not hasattr(self.page, "run_task"):
            self.show_snack("Save dialog is unavailable in this environment.", True)
            return
        self.page.run_task(self._export_document_async, app, mode, fmt)

    async def _export_document_async(
        self,
        app: ApplicationRecord,
        mode: Literal["resume", "cover_letter"],
        fmt: Literal["pdf", "docx"],
    ) -> None:
        if self._save_picker is None:
            return
        try:
            suggested = self.state.suggested_export_filename(app, mode, fmt)
            initial_dir = str(self.state.output_dir) if self.state.output_dir.exists() else None
            selected = await self._save_picker.save_file(
                dialog_title=f"Export {mode.replace('_', ' ')} as {fmt.upper()}",
                file_name=suggested,
                initial_directory=initial_dir,
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=[fmt],
            )
            if not selected:
                return
            out_path = (
                self.state.export_pdf(app, mode, output_path=selected)
                if fmt == "pdf"
                else self.state.export_docx(app, mode, output_path=selected)
            )
            self.show_snack(
                f"Exported {out_path.name}",
                False,
                action_label="Show in Finder",
                on_action=lambda p=out_path: self.state.reveal_in_finder(p),
            )
        except Exception as exc:
            logger.warning("Export failed: %s", exc)
            self.show_snack(f"Export failed: {exc}", True)

    def show_ai_required_dialog(self) -> None:
        show_ai_required_dialog(self.page, on_open_settings=lambda: self._switch_tab("settings"))

    def is_generating_doc(self, app_id: str, mode: Literal["resume", "cover_letter"]) -> bool:
        return any(
            t["status"] in ("queued", "running") and t["app"].id == app_id and t["mode"] == mode
            for t in self._bg_tasks
        )

    def start_generation_task(
        self,
        app: ApplicationRecord,
        mode: Literal["resume", "cover_letter"],
    ) -> None:
        if not self.state.has_api_key():
            self.show_ai_required_dialog()
            return
        if self.is_generating_doc(app.id, mode):
            return

        doc_label = "Resume" if mode == "resume" else "Cover letter"
        with self._queue_lock:
            active_count = sum(1 for t in self._bg_tasks if t["status"] in ("queued", "running"))
            if active_count >= _MAX_BG_QUEUE:
                show_error_dialog(
                    self.page,
                    "Generation queue is full",
                    f"You can have at most {_MAX_BG_QUEUE} documents queued or generating at once. Wait for one to finish before adding another.",
                )
                return

            task: dict[str, Any] = {
                "id": uuid.uuid4().hex[:8],
                "app": app,
                "mode": mode,
                "doc_label": doc_label,
                "title": app.company or app.role or "Application",
                "status": "queued",
                "message": "Queued",
            }
            self._bg_tasks.append(task)
            should_start = not self._queue_running
            if should_start:
                self._queue_running = True

        self._refresh_task_box()
        if should_start:
            if hasattr(self.page, "run_thread"):
                self.page.run_thread(self._drain_generation_queue)
            else:
                threading.Thread(target=self._drain_generation_queue, daemon=True).start()

    def _drain_generation_queue(self) -> None:
        while True:
            with self._queue_lock:
                next_task = next((t for t in self._bg_tasks if t["status"] == "queued"), None)
                if next_task is None:
                    self._queue_running = False
                    return
                next_task["status"] = "running"
                next_task["message"] = "Starting..."

            self._refresh_task_box()
            app: ApplicationRecord = next_task["app"]
            mode: Literal["resume", "cover_letter"] = next_task["mode"]
            doc_label = "Resume" if mode == "resume" else "Cover letter"

            def _on_progress(msg: str, t=next_task) -> None:
                t["message"] = msg
                self._refresh_task_box()

            try:
                if mode == "resume":
                    _, msg, _ = self.state.generate_resume(app, on_progress=_on_progress)
                else:
                    _, msg, _ = self.state.generate_cover_letter(app, on_progress=_on_progress)
                next_task["status"] = "done"
                next_task["message"] = f"{doc_label} ready."
                self._refresh_task_box()
                if self.builder_view is None and self.active_tab == "applications":
                    self.render()
                    self.safe_update()
                self.show_snack(
                    msg,
                    False,
                    action_label="Open",
                    on_action=lambda a=app, m=mode, tid=next_task["id"]: self._open_task_result(tid, a, m),
                )
            except Exception as exc:
                next_task["status"] = "error"
                next_task["message"] = str(exc)[:90]
                self._refresh_task_box()
                if self.builder_view is None and self.active_tab == "applications":
                    self.render()
                    self.safe_update()
                show_error_dialog(
                    self.page,
                    f"Could not generate {doc_label.lower()}",
                    str(exc),
                )

    def _open_task_result(
        self,
        task_id: str,
        app: ApplicationRecord,
        mode: Literal["resume", "cover_letter"],
    ) -> None:
        self._dismiss_task(task_id)
        self.open_builder(app, mode)

    def _dismiss_task(self, task_id: str) -> None:
        self._bg_tasks = [t for t in self._bg_tasks if t["id"] != task_id]
        self._refresh_task_box()

    def _refresh_task_box(self) -> None:
        if not self._bg_tasks:
            self._task_box_host.visible = False
            self._task_box_host.content = None
            self.safe_update()
            return

        cards: list[ft.Control] = []
        for task in self._bg_tasks[-3:]:
            status = task["status"]
            tid = task["id"]
            if status == "running":
                lead: ft.Control = ft.Container(
                    width=16,
                    height=16,
                    alignment=ft.Alignment(0, 0),
                    content=ft.ProgressRing(width=14, height=14, stroke_width=2, color=ACCENT),
                )
                border_col = BORDER
                msg_color = TEXT_SECONDARY
            elif status == "queued":
                lead = ft.Icon(ft.Icons.SCHEDULE, size=14, color=TEXT_MUTED)
                border_col = BORDER
                msg_color = TEXT_MUTED
            elif status == "done":
                lead = ft.Icon(ft.Icons.CHECK_CIRCLE_OUTLINE, size=15, color=SUCCESS)
                border_col = SUCCESS
                msg_color = TEXT_SECONDARY
            else:
                lead = ft.Icon(ft.Icons.ERROR_OUTLINE, size=15, color=DANGER)
                border_col = DANGER
                msg_color = DANGER

            header_controls: list[ft.Control] = [
                lead,
                ft.Text(
                    task["title"],
                    size=11.5,
                    weight=ft.FontWeight.W_600,
                    color=TEXT_PRIMARY,
                    max_lines=1,
                    overflow=ft.TextOverflow.ELLIPSIS,
                    expand=True,
                ),
            ]
            if status != "running":
                header_controls.append(
                    ft.IconButton(
                        icon=ft.Icons.CLOSE,
                        icon_size=13,
                        icon_color=TEXT_MUTED,
                        padding=0,
                        width=20,
                        height=20,
                        tooltip="Dismiss",
                        on_click=lambda _, i=tid: self._dismiss_task(i),
                    )
                )

            subtitle_text = (
                task["message"]
                if status == "done"
                else f"{task['doc_label']} · {task['message']}"
            )
            body_controls: list[ft.Control] = [
                ft.Row(
                    spacing=6,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=header_controls,
                ),
                ft.Text(
                    subtitle_text,
                    size=11,
                    color=msg_color,
                    max_lines=2,
                    overflow=ft.TextOverflow.ELLIPSIS,
                ),
            ]
            if status == "done":
                body_controls.append(
                    ft.Container(
                        padding=ft.Padding.only(top=2),
                        on_click=lambda _, i=tid, a=task["app"], m=task["mode"]: self._open_task_result(i, a, m),
                        content=ft.Text(
                            "Open →",
                            size=11.5,
                            weight=ft.FontWeight.W_600,
                            color=ACCENT_DARK,
                        ),
                    )
                )

            cards.append(
                ft.Container(
                    bgcolor=BG_CARD,
                    border=ft.Border.all(1, border_col),
                    border_radius=RADIUS_MD,
                    padding=ft.Padding.symmetric(horizontal=10, vertical=9),
                    content=ft.Column(spacing=4, tight=True, controls=body_controls),
                )
            )

        self._task_box_host.visible = True
        self._task_box_host.content = ft.Column(spacing=8, tight=True, controls=cards)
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
            on_require_ai=self.show_ai_required_dialog,
            on_export_doc=self.export_document,
        )
        self.render()
        self.safe_update()

    def close_builder(self) -> None:
        self.builder_view = None
        self.active_tab = "applications"
        self.render()
        self.safe_update()

    def _switch_tab(self, tab: TabKey) -> None:
        self.active_tab = tab
        self.builder_view = None
        self.render()
        self.safe_update()

    def _build_sidebar(self) -> ft.Control:
        logo = ft.Image(
            src="full_logo.png",
            width=116,
            fit=ft.BoxFit.CONTAIN,
        )

        def _nav_item(label: str, icon: str, key: TabKey) -> ft.Container:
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

        return ft.Container(
            width=215,
            bgcolor=BG_SIDEBAR,
            border=ft.Border.only(right=ft.BorderSide(1, BORDER)),
            padding=ft.Padding.symmetric(horizontal=14, vertical=22),
            content=ft.Column(
                expand=True,
                spacing=24,
                controls=[
                    ft.Container(padding=ft.Padding.only(left=6), content=logo),
                    ft.Column(
                        spacing=6,
                        controls=[
                            _nav_item("Applications", ft.Icons.VIEW_KANBAN_OUTLINED, "applications"),
                            _nav_item("Experiences", ft.Icons.WORK_OUTLINE, "experiences"),
                            _nav_item("Profile", ft.Icons.PERSON_OUTLINE, "profile"),
                            _nav_item("Settings", ft.Icons.SETTINGS_OUTLINED, "settings"),
                        ],
                    ),
                    ft.Container(expand=True),
                    self._task_box_host,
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
            if self.experiences_view.fullscreen and not overlays:
                self.root.content = content
                return
        elif self.active_tab == "profile":
            content = self.profile_view.build()
            overlays = []
        else:
            content = self.settings_view.build()
            overlays = []

        main_row = ft.Row(
            expand=True,
            spacing=0,
            controls=[self._build_sidebar(), content],
        )
        self.root.content = ft.Stack(expand=True, controls=[main_row, *overlays]) if overlays else main_row


def main(page: ft.Page) -> None:
    JobJournalApp(page)


def run() -> None:
    ft.run(main, assets_dir=str(ASSETS_DIR))
