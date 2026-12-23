"""SQLite persistence for tracked job applications with automatic JSON migration."""

from __future__ import annotations

import json
import logging
from pathlib import Path
import sqlite3
from typing import Optional

from ..models import ApplicationRecord
from .settings import DEFAULT_APPS_PATH

logger = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS applications (
    id TEXT PRIMARY KEY,
    sort_order INTEGER NOT NULL DEFAULT 0,
    company TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL DEFAULT '',
    stage TEXT NOT NULL DEFAULT 'Saved',
    date_applied TEXT NOT NULL DEFAULT '',
    deadline TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    payload TEXT NOT NULL
);
"""


class ApplicationStore:
    """Persists job applications in SQLite using atomic row-level updates."""

    def __init__(self, path: str | Path = DEFAULT_APPS_PATH) -> None:
        raw_path = Path(path)
        if raw_path.suffix.lower() == ".json":
            self._legacy_json_path: Optional[Path] = raw_path
            self.path = raw_path.with_suffix(".db")
        else:
            self.path = raw_path
            sibling = raw_path.with_suffix(".json")
            self._legacy_json_path = sibling if sibling.exists() else None

        self.applications: list[ApplicationRecord] = []
        self._init_db()
        self._maybe_migrate_json()
        self.load()

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=10.0)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(_SCHEMA)
            conn.commit()

    def _maybe_migrate_json(self) -> None:
        legacy = self._legacy_json_path
        if legacy is None or not legacy.exists():
            return
        with self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM applications").fetchone()[0]
            if count > 0:
                return
            try:
                raw = json.loads(legacy.read_text(encoding="utf-8"))
                if not isinstance(raw, list) or not raw:
                    return
                records = [ApplicationRecord.model_validate(item) for item in raw]
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO applications
                        (id, sort_order, company, role, stage, date_applied, deadline, created_at, payload)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            rec.id,
                            idx,
                            rec.company,
                            rec.role,
                            rec.stage,
                            rec.date_applied,
                            rec.deadline,
                            rec.created_at,
                            json.dumps(rec.model_dump(mode="json")),
                        )
                        for idx, rec in enumerate(records)
                    ],
                )
                conn.commit()
                logger.info("Migrated %d applications from %s into %s.", len(records), legacy, self.path)
            except Exception as exc:
                logger.warning("Failed to migrate legacy applications from %s: %s", legacy, exc)

    def _upsert_row(self, conn: sqlite3.Connection, rec: ApplicationRecord, sort_order: int) -> None:
        conn.execute(
            """
            INSERT OR REPLACE INTO applications
                (id, sort_order, company, role, stage, date_applied, deadline, created_at, payload)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rec.id,
                sort_order,
                rec.company,
                rec.role,
                rec.stage,
                rec.date_applied,
                rec.deadline,
                rec.created_at,
                json.dumps(rec.model_dump(mode="json")),
            ),
        )

    def load(self) -> None:
        try:
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT payload FROM applications ORDER BY sort_order ASC, rowid ASC"
                ).fetchall()
            self.applications = [
                ApplicationRecord.model_validate(json.loads(payload))
                for (payload,) in rows
            ]
        except Exception as exc:
            logger.warning("Failed to load applications from %s: %s", self.path, exc)
            self.applications = []

    def save(self) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM applications")
            conn.executemany(
                """
                INSERT INTO applications
                    (id, sort_order, company, role, stage, date_applied, deadline, created_at, payload)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        rec.id,
                        idx,
                        rec.company,
                        rec.role,
                        rec.stage,
                        rec.date_applied,
                        rec.deadline,
                        rec.created_at,
                        json.dumps(rec.model_dump(mode="json")),
                    )
                    for idx, rec in enumerate(self.applications)
                ],
            )
            conn.commit()

    def get(self, app_id: str) -> Optional[ApplicationRecord]:
        for app in self.applications:
            if app.id == app_id:
                return app
        return None

    def add(self, record: ApplicationRecord) -> ApplicationRecord:
        self.applications.insert(0, record)
        with self._connect() as conn:
            conn.execute("UPDATE applications SET sort_order = sort_order + 1")
            self._upsert_row(conn, record, 0)
            conn.commit()
        return record

    def update(self, record: ApplicationRecord) -> None:
        idx = -1
        for i, item in enumerate(self.applications):
            if item.id == record.id:
                self.applications[i] = record
                idx = i
                break
        if idx == -1:
            self.applications.append(record)
            idx = len(self.applications) - 1
        with self._connect() as conn:
            self._upsert_row(conn, record, idx)
            conn.commit()

    def delete(self, app_id: str) -> None:
        self.applications = [a for a in self.applications if a.id != app_id]
        with self._connect() as conn:
            conn.execute("DELETE FROM applications WHERE id = ?", (app_id,))
            conn.commit()
