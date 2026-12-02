from __future__ import annotations

from PIL import Image, ImageDraw


STICKER_NAMES = ("glasses", "cat ears", "bunny ears", "blush", "nose", "hearts", "sparkles")


def create_sticker(name: str, size: tuple[int, int] = (256, 256)) -> Image.Image:
    """Create a transparent, deterministic sticker for face-relative placement."""
    normalized = name.strip().lower()
    if normalized not in STICKER_NAMES:
        raise ValueError(f"Unknown sticker: {name}")
    width, height = size
    if width <= 0 or height <= 0:
        raise ValueError("Sticker dimensions must be positive.")
    image = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    if normalized == "glasses":
        line = max(4, width // 28)
        left = (width * 0.06, height * 0.22, width * 0.43, height * 0.82)
        right = (width * 0.57, height * 0.22, width * 0.94, height * 0.82)
        draw.ellipse(left, fill=(111, 73, 156, 80), outline=(232, 197, 255, 255), width=line)
        draw.ellipse(right, fill=(111, 73, 156, 80), outline=(232, 197, 255, 255), width=line)
        draw.line((width * 0.43, height * 0.48, width * 0.57, height * 0.48), fill=(255, 221, 246, 255), width=line)
    elif normalized in ("cat ears", "bunny ears"):
        if normalized == "cat ears":
            draw.polygon(
                [(width * 0.04, height * 0.58), (width * 0.19, height * 0.02), (width * 0.48, height * 0.45)],
                fill=(246, 220, 247, 255),
                outline=(202, 143, 226, 255),
            )
            draw.polygon(
                [(width * 0.52, height * 0.45), (width * 0.81, height * 0.02), (width * 0.96, height * 0.58)],
                fill=(246, 220, 247, 255),
                outline=(202, 143, 226, 255),
            )
            draw.polygon(
                [(width * 0.16, height * 0.43), (width * 0.22, height * 0.17), (width * 0.38, height * 0.41)],
                fill=(244, 157, 202, 255),
            )
            draw.polygon(
                [(width * 0.62, height * 0.41), (width * 0.78, height * 0.17), (width * 0.84, height * 0.43)],
                fill=(244, 157, 202, 255),
            )
        else:
            for center_x in (width * 0.32, width * 0.68):
                draw.ellipse(
                    (center_x - width * 0.17, height * 0.02, center_x + width * 0.17, height * 0.78),
                    fill=(255, 244, 252, 255),
                    outline=(225, 160, 202, 255),
                    width=max(2, width // 48),
                )
                draw.ellipse(
                    (center_x - width * 0.055, height * 0.15, center_x + width * 0.055, height * 0.68),
                    fill=(246, 162, 202, 230),
                )
    elif normalized == "blush":
        for center_x in (width * 0.28, width * 0.72):
            draw.ellipse(
                (center_x - width * 0.25, height * 0.30, center_x + width * 0.25, height * 0.70),
                fill=(255, 105, 163, 115),
            )
    elif normalized == "nose":
        draw.polygon(
            [
                (width * 0.5, height * 0.40),
                (width * 0.22, height * 0.18),
                (width * 0.08, height * 0.42),
                (width * 0.5, height * 0.84),
                (width * 0.92, height * 0.42),
                (width * 0.78, height * 0.18),
            ],
            fill=(250, 128, 178, 240),
            outline=(255, 232, 247, 255),
        )
    elif normalized == "hearts":
        for cx, cy, radius in (
            (width * 0.30, height * 0.32, width * 0.18),
            (width * 0.72, height * 0.58, width * 0.13),
        ):
            draw.ellipse((cx - radius, cy - radius, cx, cy + radius * 0.2), fill=(255, 114, 173, 230))
            draw.ellipse((cx, cy - radius, cx + radius, cy + radius * 0.2), fill=(255, 114, 173, 230))
            draw.polygon(
                [(cx - radius, cy), (cx + radius, cy), (cx, cy + radius * 1.5)],
                fill=(255, 114, 173, 230),
            )
    elif normalized == "sparkles":
        for cx, cy, radius in (
            (width * 0.24, height * 0.25, width * 0.16),
            (width * 0.75, height * 0.42, width * 0.12),
            (width * 0.47, height * 0.76, width * 0.09),
        ):
            draw.polygon(
                [
                    (cx, cy - radius),
                    (cx + radius * 0.22, cy - radius * 0.22),
                    (cx + radius, cy),
                    (cx + radius * 0.22, cy + radius * 0.22),
                    (cx, cy + radius),
                    (cx - radius * 0.22, cy + radius * 0.22),
                    (cx - radius, cy),
                    (cx - radius * 0.22, cy - radius * 0.22),
                ],
                fill=(255, 245, 180, 240),
            )
    return image


def composite_sticker(
    image: Image.Image,
    sticker: Image.Image,
    bounds: tuple[int, int, int, int],
) -> Image.Image:
    """Alpha-composite a PNG sticker into a face-relative destination rectangle."""
    x, y, width, height = bounds
    if width <= 0 or height <= 0:
        raise ValueError("Sticker destination dimensions must be positive.")
    base = image.convert("RGBA")
    resized = sticker.convert("RGBA").resize((width, height), Image.Resampling.LANCZOS)
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    layer.paste(resized, (x, y), resized)
    result = Image.alpha_composite(base, layer)
    return result if image.mode == "RGBA" else result.convert(image.mode)
