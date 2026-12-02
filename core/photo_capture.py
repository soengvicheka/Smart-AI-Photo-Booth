from __future__ import annotations

from datetime import datetime
from pathlib import Path
import re
import uuid
from collections.abc import Iterable

from PIL import Image

from core.filters import adjust_image, apply_filters


def process_photo(
    image: Image.Image,
    filter_name: str | Iterable[str],
    brightness: float = 1.0,
    contrast: float = 1.0,
    intensity: float = 1.0,
) -> Image.Image:
    return adjust_image(apply_filters(image, filter_name, intensity), brightness, contrast)


def save_photo(
    image: Image.Image,
    directory: str | Path,
    filter_name: str = "Original",
    format_name: str = "JPEG",
) -> Path:
    target_dir = Path(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    filter_slug = re.sub(r"[^a-z0-9]+", "_", filter_name.lower()).strip("_") or "original"
    normalized_format = format_name.upper()
    if normalized_format not in ("JPEG", "JPG", "PNG"):
        raise ValueError("Photo format must be JPEG or PNG.")
    suffix = "png" if normalized_format == "PNG" else "jpg"
    target = target_dir / f"photo_{timestamp}_{filter_slug}_{uuid.uuid4().hex[:6]}.{suffix}"
    if suffix == "png":
        image.save(target, format="PNG", optimize=True)
    else:
        image.convert("RGB").save(target, format="JPEG", quality=96, subsampling=0, optimize=True)
    return target


def save_photo_pair(
    original: Image.Image,
    edited: Image.Image,
    directory: str | Path,
    filter_name: str,
) -> tuple[Path, Path]:
    """Persist untouched and processed versions, removing a partial pair on failure."""
    root = Path(directory)
    original_path = save_photo(original, root / "originals", "original", "PNG")
    try:
        edited_path = save_photo(edited, root / "edited", filter_name)
    except OSError:
        original_path.unlink(missing_ok=True)
        raise
    return original_path, edited_path
