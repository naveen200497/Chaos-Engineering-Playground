"""Optional SQLite persistence for Chaos Playground experiments and config."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from pathlib import Path

from .models import ExperimentRecord, ResilienceConfig


class ExperimentStore:
    def __init__(self, db_path: str | None = None) -> None:
        default_path = os.getenv("CHAOS_DB_PATH", "/tmp/chaos_playground.db")
        self.db_path = db_path or default_path
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, self._conn() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS experiments (
                    id TEXT PRIMARY KEY,
                    started_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )

    def save_experiment(self, record: ExperimentRecord) -> None:
        with self._lock, self._conn() as conn:
            conn.execute(
                """
                INSERT INTO experiments (id, started_at, payload)
                VALUES (?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET payload = excluded.payload
                """,
                (record.id, record.started_at, record.model_dump_json()),
            )

    def list_experiments(self, limit: int = 50) -> list[ExperimentRecord]:
        with self._lock, self._conn() as conn:
            rows = conn.execute(
                "SELECT payload FROM experiments ORDER BY started_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [ExperimentRecord.model_validate_json(r["payload"]) for r in rows]

    def get_experiment(self, experiment_id: str) -> ExperimentRecord | None:
        with self._lock, self._conn() as conn:
            row = conn.execute(
                "SELECT payload FROM experiments WHERE id = ?",
                (experiment_id,),
            ).fetchone()
        return ExperimentRecord.model_validate_json(row["payload"]) if row else None

    def delete_experiment(self, experiment_id: str) -> bool:
        with self._lock, self._conn() as conn:
            cur = conn.execute("DELETE FROM experiments WHERE id = ?", (experiment_id,))
            return cur.rowcount > 0

    def clear_all_experiments(self) -> None:
        with self._lock, self._conn() as conn:
            conn.execute("DELETE FROM experiments")

    def save_active_config(self, cfg: ResilienceConfig) -> None:
        with self._lock, self._conn() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value)
                VALUES ('active_config', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (cfg.model_dump_json(),),
            )

    def load_active_config(self) -> ResilienceConfig | None:
        with self._lock, self._conn() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = 'active_config'").fetchone()
        return ResilienceConfig.model_validate(json.loads(row["value"])) if row else None
