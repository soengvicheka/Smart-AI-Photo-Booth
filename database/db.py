from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any


class Database:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS photos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT NOT NULL UNIQUE,
                    original_path TEXT,
                    captured_at TEXT NOT NULL,
                    filter_name TEXT NOT NULL DEFAULT 'Original',
                    width INTEGER NOT NULL,
                    height INTEGER NOT NULL,
                    file_size INTEGER NOT NULL DEFAULT 0,
                    sequence_id TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_photos_captured_at
                    ON photos(captured_at DESC);
                CREATE TABLE IF NOT EXISTS photo_strips (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    layout TEXT NOT NULL,
                    photo_ids TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            photo_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(photos)")
            }
            if "original_path" not in photo_columns:
                connection.execute("ALTER TABLE photos ADD COLUMN original_path TEXT")

    def add_photo(
        self,
        path: str | Path,
        width: int,
        height: int,
        filter_name: str = "Original",
        sequence_id: str | None = None,
        captured_at: str | None = None,
        original_path: str | Path | None = None,
    ) -> int:
        photo_path = Path(path)
        with self._connect() as connection:
            cursor = connection.execute(
                """INSERT INTO photos
                   (path, original_path, captured_at, filter_name, width, height, file_size, sequence_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    str(photo_path),
                    str(original_path) if original_path else None,
                    captured_at or datetime.now().isoformat(timespec="seconds"),
                    filter_name,
                    int(width),
                    int(height),
                    photo_path.stat().st_size if photo_path.exists() else 0,
                    sequence_id,
                ),
            )
            return int(cursor.lastrowid)

    def list_photos(self, date_query: str | None = None) -> list[dict[str, Any]]:
        query = "SELECT * FROM photos"
        params: tuple[str, ...] = ()
        if date_query:
            query += " WHERE captured_at LIKE ?"
            params = (f"{date_query}%",)
        query += " ORDER BY captured_at DESC, id DESC"
        with self._connect() as connection:
            return [dict(row) for row in connection.execute(query, params).fetchall()]

    def get_photo(self, photo_id: int) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM photos WHERE id = ?", (photo_id,)).fetchone()
            return dict(row) if row else None

    def delete_photo(self, photo_id: int) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM photos WHERE id = ?", (photo_id,)).fetchone()
            if row is None:
                return None
            connection.execute("DELETE FROM photos WHERE id = ?", (photo_id,))
            return dict(row)

    def add_strip(self, path: str | Path, layout: str, photo_ids: list[int]) -> int:
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO photo_strips (path, created_at, layout, photo_ids) VALUES (?, ?, ?, ?)",
                (
                    str(path),
                    datetime.now().isoformat(timespec="seconds"),
                    layout,
                    ",".join(str(photo_id) for photo_id in photo_ids),
                ),
            )
            return int(cursor.lastrowid)

    def list_strips(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            return [
                dict(row)
                for row in connection.execute(
                    "SELECT * FROM photo_strips ORDER BY created_at DESC, id DESC"
                ).fetchall()
            ]

    def delete_strip(self, strip_id: int) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM photo_strips WHERE id = ?", (strip_id,)
            ).fetchone()
            if row is None:
                return None
            connection.execute("DELETE FROM photo_strips WHERE id = ?", (strip_id,))
            return dict(row)

    def get_settings(self) -> dict[str, str]:
        with self._connect() as connection:
            return {row["key"]: row["value"] for row in connection.execute("SELECT * FROM settings")}

    def set_setting(self, key: str, value: str) -> None:
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

    def set_settings(self, values: dict[str, str]) -> None:
        with self._connect() as connection:
            connection.executemany(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                list(values.items()),
            )
