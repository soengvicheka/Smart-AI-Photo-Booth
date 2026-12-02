import sqlite3

from database.db import Database


def test_photo_crud_and_date_filter(tmp_path):
    database = Database(tmp_path / "test.sqlite3")
    first = database.add_photo(tmp_path / "first.jpg", 640, 480, captured_at="2025-03-01T12:00:00")
    database.add_photo(tmp_path / "second.jpg", 320, 240, captured_at="2025-03-02T12:00:00")
    assert len(database.list_photos()) == 2
    assert [row["id"] for row in database.list_photos("2025-03-01")] == [first]
    removed = database.delete_photo(first)
    assert removed is not None
    assert database.get_photo(first) is None


def test_settings_upsert_and_strip_metadata(tmp_path):
    database = Database(tmp_path / "test.sqlite3")
    database.set_settings({"theme": "dark", "countdown": "5"})
    database.set_setting("theme", "light")
    assert database.get_settings() == {"theme": "light", "countdown": "5"}
    strip_id = database.add_strip(tmp_path / "strip.png", "4-vertical", [1, 2, 3, 4])
    strip = database.list_strips()[0]
    assert strip["id"] == strip_id
    assert strip["photo_ids"] == "1,2,3,4"
    assert database.delete_strip(strip_id)["layout"] == "4-vertical"


def test_photo_original_path_and_existing_database_migration(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.execute(
            """CREATE TABLE photos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                path TEXT NOT NULL UNIQUE,
                captured_at TEXT NOT NULL,
                filter_name TEXT NOT NULL DEFAULT 'Original',
                width INTEGER NOT NULL,
                height INTEGER NOT NULL,
                file_size INTEGER NOT NULL DEFAULT 0,
                sequence_id TEXT
            )"""
        )
    database = Database(path)
    original_path = tmp_path / "original.jpg"
    photo_id = database.add_photo(
        tmp_path / "edited.jpg", 100, 80, original_path=original_path
    )
    assert database.get_photo(photo_id)["original_path"] == str(original_path)
