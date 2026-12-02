from config.app_config import DEFAULT_SETTINGS, ensure_directories


def test_default_settings_are_complete():
    assert {"save_location", "camera_index", "countdown", "default_filter", "photo_resolution", "theme"} <= set(DEFAULT_SETTINGS)


def test_ensure_directories_creates_photo_and_strip_folders(tmp_path):
    root = ensure_directories(tmp_path / "booth")
    assert (root / "photos").is_dir()
    assert (root / "photos" / "originals").is_dir()
    assert (root / "photos" / "edited").is_dir()
    assert (root / "strips").is_dir()
