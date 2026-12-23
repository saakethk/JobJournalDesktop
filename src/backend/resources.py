"""Resource path resolution for dev mode and packaged desktop builds."""

from __future__ import annotations

import os
from pathlib import Path
import sys

APP_DIR_NAME = "JobJournal"


def is_packaged() -> bool:
    """Returns True when running from a frozen binary or packaged app bundle."""
    if os.getenv("JOB_JOURNAL_PACKAGED"):
        return True
    if getattr(sys, "frozen", False):
        return True
    if os.getenv("FLET_APP_STORAGE_DATA"):
        return True
    exe_str = str(Path(sys.executable).resolve())
    return ".app/Contents/" in exe_str


def app_root() -> Path:
    """Returns the base directory containing bundled read-only resources (assets, prompts)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parents[2]


def resource_path(*parts: str) -> Path:
    return app_root().joinpath(*parts)


def prompts_dir() -> Path:
    """Returns the prompts directory (prefers src/backend/prompts, falls back to repo prompts/)."""
    bundled = Path(__file__).resolve().parent / "prompts"
    if bundled.exists():
        return bundled
    return resource_path("prompts")


def user_data_dir() -> Path:
    """Returns the writable OS-standard app data directory for packaged builds."""
    flet_storage = os.getenv("FLET_APP_STORAGE_DATA")
    if flet_storage:
        return Path(flet_storage)
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIR_NAME
    if sys.platform.startswith("win"):
        base = os.getenv("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / APP_DIR_NAME
    xdg = os.getenv("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(xdg) / APP_DIR_NAME


def default_paths() -> dict[str, Path]:
    """Resolves default storage/export paths for the active runtime mode."""
    if is_packaged():
        data_dir = user_data_dir()
        return {
            "experiences_dir": data_dir / "experiences",
            "settings_path": data_dir / "settings.json",
            "apps_path": data_dir / "applications.json",
            "auth_path": data_dir / "auth.json",
            "output_dir": Path.home() / "Documents" / APP_DIR_NAME,
        }
    return {
        "experiences_dir": Path("experiences"),
        "settings_path": Path("data/settings.json"),
        "apps_path": Path("data/applications.json"),
        "auth_path": Path("auth.json"),
        "output_dir": Path("output"),
    }
