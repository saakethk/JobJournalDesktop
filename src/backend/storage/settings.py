"""Settings JSON persistence (non-secret config) plus OS keychain secret helpers."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import tempfile
from typing import Any, Optional

from .paths import default_paths
from .secrets import SecretStore

logger = logging.getLogger(__name__)

_DEFAULTS = default_paths()
DEFAULT_EXPERIENCES_DIR = _DEFAULTS["experiences_dir"]
DEFAULT_SETTINGS_PATH = _DEFAULTS["settings_path"]
DEFAULT_APPS_PATH = _DEFAULTS["apps_path"]
DEFAULT_AUTH_PATH = _DEFAULTS["auth_path"]
DEFAULT_OUTPUT_DIR = _DEFAULTS["output_dir"]

SECRET_KEYS: tuple[str, ...] = ("llm_api_key",)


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
    """Reads/writes non-secret preferences in settings.json and secrets in OS keychain."""

    def __init__(
        self,
        path: str | Path = DEFAULT_SETTINGS_PATH,
        *,
        secrets: Optional[SecretStore] = None,
    ) -> None:
        self.path = Path(path)
        self.secrets = secrets or SecretStore()

    def load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return {}
            # One-time automatic migration: move plaintext secret keys to OS keychain.
            migrated = False
            for key in SECRET_KEYS:
                val = data.get(key)
                if isinstance(val, str) and val.strip():
                    if self.secrets.set(key, val.strip()):
                        data.pop(key, None)
                        migrated = True
                        logger.info("Migrated '%s' from %s into OS keychain.", key, self.path)
            if migrated:
                atomic_write_text(self.path, json.dumps(data, indent=2))
            return data
        except Exception as exc:
            logger.warning("Failed to load settings from %s: %s", self.path, exc)
            return {}

    def update(self, updates: dict[str, Any]) -> None:
        data = self.load()
        for key, value in updates.items():
            if key in SECRET_KEYS:
                if value is None or not str(value).strip():
                    self.secrets.delete(key)
                else:
                    self.secrets.set(key, str(value).strip())
                data.pop(key, None)
                continue
            if value is None:
                data.pop(key, None)
            else:
                data[key] = value
        atomic_write_text(self.path, json.dumps(data, indent=2))

    def get_secret(self, key: str) -> str:
        # Ensure legacy plaintext migration has run before reading.
        legacy = self.load().get(key)
        stored = self.secrets.get(key)
        if stored:
            return stored
        if isinstance(legacy, str) and legacy.strip():
            return legacy.strip()
        return ""

    def set_secret(self, key: str, value: str) -> bool:
        persisted = self.secrets.set(key, value)
        # Ensure plaintext key is stripped from settings.json if present.
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and key in raw:
                    raw.pop(key, None)
                    atomic_write_text(self.path, json.dumps(raw, indent=2))
            except Exception:
                pass
        return persisted
