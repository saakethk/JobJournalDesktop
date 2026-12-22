"""JSON persistence for tracked job applications."""

from __future__ import annotations

from dataclasses import asdict
import json
import logging
from pathlib import Path
from typing import Optional

from ..types import ApplicationRecord
from .settings import DEFAULT_APPS_PATH, atomic_write_text

logger = logging.getLogger(__name__)


class ApplicationStore:
    """Persists job applications to a local JSON file using atomic writes."""

    def __init__(self, path: str | Path = DEFAULT_APPS_PATH):
        self.path = Path(path)
        self.applications: list[ApplicationRecord] = []
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self.applications = []
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            valid_fields = set(ApplicationRecord.__dataclass_fields__.keys())
            self.applications = [
                ApplicationRecord(**{k: v for k, v in item.items() if k in valid_fields})
                for item in raw
            ]
        except Exception as exc:
            logger.warning("Failed to load applications from %s: %s", self.path, exc)
            self.applications = []

    def save(self) -> None:
        payload = [asdict(app) for app in self.applications]
        atomic_write_text(self.path, json.dumps(payload, indent=2))

    def get(self, app_id: str) -> Optional[ApplicationRecord]:
        for app in self.applications:
            if app.id == app_id:
                return app
        return None

    def add(self, record: ApplicationRecord) -> ApplicationRecord:
        self.applications.insert(0, record)
        self.save()
        return record

    def update(self, record: ApplicationRecord) -> None:
        for i, item in enumerate(self.applications):
            if item.id == record.id:
                self.applications[i] = record
                break
        self.save()

    def delete(self, app_id: str) -> None:
        self.applications = [a for a in self.applications if a.id != app_id]
        self.save()
