"""Settings JSON persistence and atomic file writes."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import tempfile
from typing import Any

from .paths import default_paths

logger = logging.getLogger(__name__)

_DEFAULTS = default_paths()
DEFAULT_EXPERIENCES_DIR = _DEFAULTS["experiences_dir"]
DEFAULT_SETTINGS_PATH = _DEFAULTS["settings_path"]
DEFAULT_APPS_PATH = _DEFAULTS["apps_path"]
DEFAULT_AUTH_PATH = _DEFAULTS["auth_path"]
DEFAULT_OUTPUT_DIR = _DEFAULTS["output_dir"]


def atomic_write_text(path: Path, content: str, *, encoding: str = "utf-8") -> None:
    """Atomically writes text to disk using a sibling temp file and os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding=encoding) as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


class SettingsStore:
    """Reads and writes application settings stored in data/settings.json."""

    def __init__(self, path: str | Path = DEFAULT_SETTINGS_PATH):
        self.path = Path(path)

    def load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception as exc:
            logger.warning("Failed to load settings from %s: %s", self.path, exc)
            return {}

    def update(self, updates: dict[str, Any]) -> None:
        data = self.load()
        for key, value in updates.items():
            if value is None:
                data.pop(key, None)
            else:
                data[key] = value
        atomic_write_text(self.path, json.dumps(data, indent=2))
