from __future__ import annotations

import os
from pathlib import Path


APP_NAME = "Smart AI Photo Booth"
APP_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "SmartAIPhotoBooth"
DB_PATH = APP_DIR / "photo_booth.sqlite3"

DEFAULT_SETTINGS = {
    "save_location": str(APP_DIR / "storage"),
    "camera_index": "0",
    "countdown": "3",
    "default_filter": "Original",
    "photo_resolution": "1280x720",
    "theme": "dark",
}


def ensure_directories(save_location: str | Path | None = None) -> Path:
    """Create the database and photo storage directories and return storage root."""
    if save_location is None:
        APP_DIR.mkdir(parents=True, exist_ok=True)
    root = Path(save_location or DEFAULT_SETTINGS["save_location"]).expanduser()
    for folder in ("photos", "photos/originals", "photos/edited"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    (root / "strips").mkdir(parents=True, exist_ok=True)
    return root
