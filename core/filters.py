from __future__ import annotations

from collections.abc import Iterable

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageEnhance, ImageFilter, ImageOps


FILTERS = (
    "Original",
    "Natural Skin Smoothing",
    "Bright Skin",
    "Soft Glow",
    "Warm Tone",
    "Cool Tone",
    "Vintage",
    "Black & White",
    "Soft Pink",
    "Natural Beauty",
    "Sepia",
    "Warm",
    "Cool",
    "Bright",
    "Soft",
)


def _smooth_skin(image: Image.Image) -> Image.Image:
    source = np.asarray(image.convert("RGB"))
    smoothed = cv2.bilateralFilter(source, d=0, sigmaColor=38, sigmaSpace=7)
    detail = source.astype(np.int16) - smoothed.astype(np.int16)
    restored = np.clip(smoothed.astype(np.int16) + detail * 0.55, 0, 255).astype(np.uint8)
    return Image.fromarray(restored, mode="RGB")


def _apply_full_filter(source: Image.Image, name: str) -> Image.Image:
    if name in ("original", ""):
        return source.copy()
    if name in ("black & white", "black and white", "b&w"):
        return ImageOps.grayscale(source).convert("RGB")
    if name == "sepia":
        gray = ImageOps.grayscale(source)
        return ImageOps.colorize(gray, "#2c1b12", "#f4d7a1").convert("RGB")
    if name == "vintage":
        toned = ImageOps.colorize(ImageOps.grayscale(source), "#28333c", "#e7c89b")
        return ImageEnhance.Contrast(toned).enhance(0.88).convert("RGB")
    if name in ("warm", "warm tone"):
        red, green, blue = source.split()
        return Image.merge(
            "RGB",
            (
                ImageEnhance.Brightness(red).enhance(1.08),
                ImageEnhance.Brightness(green).enhance(1.015),
                ImageEnhance.Brightness(blue).enhance(0.88),
            ),
        )
    if name in ("cool", "cool tone"):
        red, green, blue = source.split()
        return Image.merge(
            "RGB",
            (
                ImageEnhance.Brightness(red).enhance(0.88),
                ImageEnhance.Brightness(green).enhance(1.0),
                ImageEnhance.Brightness(blue).enhance(1.1),
            ),
        )
    if name in ("bright", "bright skin"):
        return ImageEnhance.Brightness(ImageEnhance.Color(source).enhance(1.04)).enhance(1.12)
    if name == "natural skin smoothing":
        return _smooth_skin(source)
    if name == "soft glow":
        glow = ImageChops.screen(source, source.filter(ImageFilter.GaussianBlur(radius=5)))
        return Image.blend(source, glow, 0.28)
    if name == "soft pink":
        tint = Image.new("RGB", source.size, "#f5b5d2")
        return Image.blend(source, tint, 0.16)
    if name == "natural beauty":
        smooth = _smooth_skin(source)
        balanced = ImageEnhance.Brightness(smooth).enhance(1.045)
        balanced = ImageEnhance.Contrast(balanced).enhance(1.025)
        return ImageEnhance.Color(balanced).enhance(1.04)
    if name == "soft":
        return ImageEnhance.Sharpness(source.filter(ImageFilter.GaussianBlur(radius=0.7))).enhance(1.15)
    raise ValueError(f"Unknown photo filter: {name}")


def apply_filter(image: Image.Image, filter_name: str, intensity: float = 1.0) -> Image.Image:
    """Return a blendable filter result without modifying the source image."""
    if not 0 <= intensity <= 1:
        raise ValueError("Filter intensity must be between 0 and 1.")
    source = image.convert("RGB")
    name = filter_name.strip().lower()
    result = _apply_full_filter(source, name)
    return Image.blend(source, result, intensity)


def apply_filters(
    image: Image.Image,
    filter_names: str | Iterable[str],
    intensity: float = 1.0,
) -> Image.Image:
    """Apply a compatible filter stack, blending each effect by the same intensity."""
    names = [filter_names] if isinstance(filter_names, str) else list(filter_names)
    result = image.convert("RGB")
    for name in names:
        if name.strip().lower() not in ("original", ""):
            result = apply_filter(result, name, intensity)
    return result


def adjust_image(image: Image.Image, brightness: float = 1.0, contrast: float = 1.0) -> Image.Image:
    """Apply validated brightness and contrast multipliers to an RGB image."""
    if not 0 <= brightness <= 2 or not 0 <= contrast <= 2:
        raise ValueError("Brightness and contrast must be between 0 and 2.")
    result = ImageEnhance.Brightness(image.convert("RGB")).enhance(brightness)
    return ImageEnhance.Contrast(result).enhance(contrast)
