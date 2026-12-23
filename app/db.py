"""SQLite history database: one row for every item processed by the bin.

SQLite is part of Python's standard library, so no extra dependency is needed.
By default the database file is created at app/recycling.db (ignored by git).
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "recycling.db"
BIN_CLASSES = ("paper", "plastic", "glass", "metal")

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    photo           TEXT,
    predicted_class TEXT,
    confidence      REAL NOT NULL DEFAULT 0.0,
    weight_g        INTEGER,
    metal           INTEGER,
    action          TEXT NOT NULL,
    final_class     TEXT,
    bin             INTEGER,
    reason          TEXT,
    error           TEXT,
    timings_ms      TEXT,
    user_corrected  INTEGER NOT NULL DEFAULT 0
)
"""


def _is_user_correction(predicted_class: str | None, final_class: str | None, reason: str | None) -> int:
    return int(
        reason == "user"
        and predicted_class is not None
        and final_class is not None
        and predicted_class != final_class
    )


def _row_to_dict(row: sqlite3.Row) -> dict:
    raw_timings = row["timings_ms"]
    timings = json.loads(raw_timings) if raw_timings else {}
    return {
        "id": row["id"],
        "created_at": row["created_at"],
        "photo": row["photo"],
        "class": row["predicted_class"],
        "confidence": row["confidence"],
        "weight_g": row["weight_g"],
        "metal": None if row["metal"] is None else bool(row["metal"]),
        "action": row["action"],
        "final_class": row["final_class"],
        "bin": row["bin"],
        "reason": row["reason"],
        "error": row["error"],
        "timings_ms": timings,
        "user_corrected": bool(row["user_corrected"]),
    }


class Database:
    """Thread-safe SQLite store for processed items and summary statistics.

    Writes use "with self._conn": it commits, or rolls back if the write fails. Without the
    rollback, one "database is locked" error could make every later write fail too.
    """

    def __init__(self, path: str | os.PathLike = DB_PATH):
        path_str = str(path)
        if path_str != ":memory:":
            Path(path_str).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path_str, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            if path_str != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute(SCHEMA)
            self._conn.commit()

    def add_item(
        self,
        photo: str | None,
        predicted_class: str | None,
        confidence: float | None,
        weight_g: int | None,
        metal: bool | None,
        action: str = "ask",
        final_class: str | None = None,
        bin_no: int | None = None,
        reason: str | None = None,
        error: str | None = None,
        timings_ms: dict | None = None,
    ) -> int:
        metal_val = None if metal is None else int(bool(metal))
        conf_val = 0.0 if confidence is None else float(confidence)
        timings_json = json.dumps(timings_ms or {})
        corrected = _is_user_correction(predicted_class, final_class, reason)
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO items ("
                "photo, predicted_class, confidence, weight_g, metal, "
                "action, final_class, bin, reason, error, timings_ms, user_corrected"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    photo,
                    predicted_class,
                    conf_val,
                    weight_g,
                    metal_val,
                    action,
                    final_class,
                    bin_no,
                    reason,
                    error,
                    timings_json,
                    corrected,
                ),
            )
            return int(cur.lastrowid)

    def update_final(
        self,
        item_id: int,
        final_class: str | None,
        bin_no: int | None,
        reason: str | None,
        action: str = "sort",
    ) -> bool:
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT predicted_class FROM items WHERE id = ?", (item_id,)
            ).fetchone()
            if row is None:
                return False
            corrected = _is_user_correction(row["predicted_class"], final_class, reason)
            self._conn.execute(
                "UPDATE items SET action = ?, final_class = ?, bin = ?, reason = ?, user_corrected = ? "
                "WHERE id = ?",
                (action, final_class, bin_no, reason, corrected, item_id),
            )
            return True

    def update_capture(
        self,
        item_id: int,
        photo: str | None = None,
        timings_ms: dict | None = None,
    ) -> bool:
        """Attach photo and timing metadata without overwriting a finalized decision."""
        with self._lock, self._conn:
            row = self._conn.execute("SELECT id FROM items WHERE id = ?", (item_id,)).fetchone()
            if row is None:
                return False
            timings_json = json.dumps(timings_ms) if timings_ms is not None else None
            self._conn.execute(
                "UPDATE items SET photo = COALESCE(?, photo), timings_ms = COALESCE(?, timings_ms) "
                "WHERE id = ?",
                (photo, timings_json, item_id),
            )
            return True

    def get_item(self, item_id: int) -> dict | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        return _row_to_dict(row) if row is not None else None

    def latest(self, limit: int = 20) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM items ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [_row_to_dict(row) for row in rows]

    def stats(self) -> dict:
        """Return item counts matching main's /api/stats contract plus 'corrected'."""
        with self._lock:
            total = self._conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
            errors = self._conn.execute(
                "SELECT COUNT(*) FROM items WHERE error IS NOT NULL AND error != ''"
            ).fetchone()[0]
            counts = dict(
                self._conn.execute(
                    "SELECT final_class, COUNT(*) FROM items "
                    "WHERE (error IS NULL OR error = '') AND action = 'sort' "
                    "AND final_class IN ('paper', 'plastic', 'glass', 'metal') "
                    "GROUP BY final_class"
                ).fetchall()
            )
            other = self._conn.execute(
                "SELECT COUNT(*) FROM items "
                "WHERE (error IS NULL OR error = '') AND action = 'hold'"
            ).fetchone()[0]
            corrected = self._conn.execute(
                "SELECT COALESCE(SUM(user_corrected), 0) FROM items "
                "WHERE (error IS NULL OR error = '')"
            ).fetchone()[0]
        return {
            "total": int(total),
            "by_class": {name: int(counts.get(name, 0)) for name in BIN_CLASSES},
            "other": int(other),
            "errors": int(errors),
            "corrected": int(corrected),
        }

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> Database:
        return self

    def __exit__(self, *_exc) -> None:
        self.close()
