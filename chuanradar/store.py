"""SQLite-backed local cache and feedback store."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any


class Store:
    def __init__(self, path: str) -> None:
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False, timeout=10)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS cache (
                    key TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    engine TEXT NOT NULL,
                    created REAL NOT NULL,
                    hits INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS feedback (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    comment_hash TEXT NOT NULL,
                    label TEXT NOT NULL,
                    score INTEGER NOT NULL,
                    verdict TEXT NOT NULL,
                    engine TEXT NOT NULL,
                    created REAL NOT NULL
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_feedback_hash ON feedback(comment_hash)"
            )

    def get_cache(self, key: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT payload FROM cache WHERE key = ?", (key,)
            ).fetchone()
            if row is None:
                return None
            self._conn.execute(
                "UPDATE cache SET hits = hits + 1 WHERE key = ?", (key,)
            )
            self._conn.commit()
            try:
                return json.loads(row["payload"])
            except (TypeError, ValueError):
                return None

    def put_cache(self, key: str, payload: dict[str, Any], engine: str) -> None:
        blob = json.dumps(payload, ensure_ascii=False)
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO cache(key, payload, engine, created, hits)
                VALUES (?, ?, ?, ?, 0)
                ON CONFLICT(key) DO UPDATE SET
                    payload = excluded.payload,
                    engine = excluded.engine,
                    created = excluded.created
                """,
                (key, blob, engine, time.time()),
            )

    def add_feedback(
        self,
        comment_hash: str,
        label: str,
        score: int,
        verdict: str,
        engine: str,
    ) -> int:
        with self._lock, self._conn:
            cur = self._conn.execute(
                """
                INSERT INTO feedback(comment_hash, label, score, verdict, engine, created)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (comment_hash, label, int(score), verdict, engine, time.time()),
            )
            return int(cur.lastrowid)

    def stats(self) -> dict[str, Any]:
        with self._lock:
            cache_entries, cache_hits = self._conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(hits), 0) FROM cache"
            ).fetchone()
            fb_total, fb_up, fb_down = self._conn.execute(
                """
                SELECT COUNT(*),
                       COALESCE(SUM(CASE WHEN verdict = 'up' THEN 1 ELSE 0 END), 0),
                       COALESCE(SUM(CASE WHEN verdict = 'down' THEN 1 ELSE 0 END), 0)
                FROM feedback
                """
            ).fetchone()
            by_label = {
                row["label"]: row["n"]
                for row in self._conn.execute(
                    "SELECT label, COUNT(*) AS n FROM feedback GROUP BY label"
                ).fetchall()
            }
        return {
            "cache_entries": int(cache_entries or 0),
            "cache_hits": int(cache_hits or 0),
            "feedback_total": int(fb_total or 0),
            "feedback_up": int(fb_up or 0),
            "feedback_down": int(fb_down or 0),
            "feedback_by_label": by_label,
        }

    def export_feedback(self, limit: int = 5000) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, comment_hash, label, score, verdict, engine, created
                FROM feedback ORDER BY id DESC LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
        return [dict(row) for row in rows]

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.close()
            except sqlite3.Error:
                pass

