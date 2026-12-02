from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
import uuid

from PIL import Image, ImageDraw, ImageFont, ImageOps


TEMPLATES = {
    "Korean Photo Booth": ("#fff8f1", "#332c33", "#332c33"),
    "Cute Pastel": ("#fff1f7", "#ee8fb8", "#754b61"),
    "Pink Aesthetic": ("#fce7f3", "#db6f9c", "#6f3451"),
    "Purple Modern": ("#171522", "#c4a5ff", "#ffffff"),
    "Minimal White": ("#ffffff", "#4b4452", "#342f38"),
    "B&W Vintage": ("#f2f0eb", "#333333", "#333333"),
    "Retro Film": ("#f7e7c2", "#9d563b", "#593322"),
}


def _font(size: int) -> ImageFont.ImageFont:
    try:
        return ImageFont.truetype("arial.ttf", size)
    except OSError:
        return ImageFont.load_default()


def create_strip(
    images: list[Image.Image],
    layout: int = 4,
    orientation: str = "vertical",
    background: str | None = None,
    border: int = 16,
    caption: str = "",
    include_date: bool = True,
    template: str = "Purple Modern",
    spacing: int = 12,
    decorations: bool = True,
) -> Image.Image:
    """Compose 2-, 3-, 4-, or 6-photo print layouts from existing images."""
    if layout not in (2, 3, 4, 6):
        raise ValueError("Layout must contain 2, 3, 4, or 6 photos.")
    if orientation not in ("vertical", "horizontal", "grid", "collage"):
        raise ValueError("Choose vertical, horizontal, grid, or collage orientation.")
    if border < 0 or border > 200:
        raise ValueError("Border must be between 0 and 200 pixels.")
    if spacing < 0 or spacing > 100:
        raise ValueError("Spacing must be between 0 and 100 pixels.")
    if template not in TEMPLATES:
        raise ValueError(f"Unknown photo strip template: {template}")
    if orientation == "grid" and layout != 4:
        raise ValueError("The four-photo grid requires exactly 4 photos.")
    if orientation == "collage" and layout != 6:
        raise ValueError("The six-photo collage requires exactly 6 photos.")
    if not images:
        raise ValueError("Select at least one photo.")
    selected = images[:layout]
    if len(selected) < layout:
        raise ValueError(f"Select {layout} photos to create this layout.")

    canvas_width, canvas_height = (
        (900, 900) if orientation in ("grid", "collage")
        else (720, 980) if orientation == "vertical"
        else (1100, 620)
    )
    margin, gap = 30, spacing
    footer = 86 if caption or include_date else 24
    available_width = canvas_width - margin * 2
    available_height = canvas_height - margin * 2 - footer
    if orientation == "vertical":
        cell_width = available_width
        cell_height = (available_height - gap * (layout - 1)) // layout
        positions = [(margin, margin + i * (cell_height + gap)) for i in range(layout)]
    else:
        if orientation in ("grid", "collage"):
            columns = 2 if layout == 4 else 3
            rows = (layout + columns - 1) // columns
            cell_width = (available_width - gap * (columns - 1)) // columns
            cell_height = (available_height - gap * (rows - 1)) // rows
            positions = [
                (margin + (index % columns) * (cell_width + gap),
                 margin + (index // columns) * (cell_height + gap))
                for index in range(layout)
            ]
        else:
            cell_width = (available_width - gap * (layout - 1)) // layout
            cell_height = available_height
            positions = [(margin + i * (cell_width + gap), margin) for i in range(layout)]

    template_background, accent, footer_color = TEMPLATES[template]
    canvas = Image.new("RGB", (canvas_width, canvas_height), background or template_background)
    draw = ImageDraw.Draw(canvas)
    for image, (x, y) in zip(selected, positions):
        source = image.convert("RGB")
        if template == "B&W Vintage":
            source = ImageOps.grayscale(source).convert("RGB")
        tile = ImageOps.fit(source, (cell_width, cell_height), method=Image.Resampling.LANCZOS)
        canvas.paste(tile, (x, y))
        if border:
            draw.rectangle(
                (x, y, x + cell_width - 1, y + cell_height - 1),
                outline=accent,
                width=min(border, cell_width // 2, cell_height // 2),
            )

    footer_y = canvas_height - footer + 16
    if template == "Retro Film":
        draw.rectangle((0, 0, canvas_width - 1, canvas_height - 1), outline=accent, width=8)
        for hole_x in range(24, canvas_width, 44):
            draw.rounded_rectangle((hole_x, 7, hole_x + 20, 17), radius=4, fill=accent)
            draw.rounded_rectangle((hole_x, canvas_height - 17, hole_x + 20, canvas_height - 7), radius=4, fill=accent)
    else:
        draw.rectangle((margin, canvas_height - 12, canvas_width - margin, canvas_height - 8), fill=accent)
    if caption:
        draw.text((margin, footer_y), caption[:120], font=_font(23), fill=footer_color)
        footer_y += 30
    if include_date:
        draw.text(
            (margin, footer_y), datetime.now().strftime("%b %d, %Y  ·  %I:%M %p"),
            font=_font(15), fill=footer_color,
        )
    if decorations and template != "Retro Film":
        accent_x, accent_y = canvas_width - margin - 24, canvas_height - 34
        draw.polygon(
            [
                (accent_x, accent_y - 10), (accent_x + 3, accent_y - 3),
                (accent_x + 10, accent_y), (accent_x + 3, accent_y + 3),
                (accent_x, accent_y + 10), (accent_x - 3, accent_y + 3),
                (accent_x - 10, accent_y), (accent_x - 3, accent_y - 3),
            ],
            fill=accent,
        )
        draw.ellipse((accent_x - 31, accent_y - 8, accent_x - 19, accent_y + 4), fill=accent)
        draw.ellipse((accent_x - 22, accent_y - 8, accent_x - 10, accent_y + 4), fill=accent)
        draw.polygon(
            [(accent_x - 31, accent_y - 2), (accent_x - 10, accent_y - 2), (accent_x - 20, accent_y + 13)],
            fill=accent,
        )
    return canvas


def save_strip(image: Image.Image, directory: str | Path, format_name: str = "PNG") -> Path:
    normalized = format_name.upper()
    if normalized not in ("PNG", "JPG", "JPEG"):
        raise ValueError("Photo strips can be saved as PNG or JPG.")
    directory_path = Path(directory)
    directory_path.mkdir(parents=True, exist_ok=True)
    suffix = "jpg" if normalized in ("JPG", "JPEG") else "png"
    target = directory_path / f"strip_{date.today().strftime('%Y%m%d')}_{uuid.uuid4().hex[:8]}.{suffix}"
    if suffix == "jpg":
        image.convert("RGB").save(target, format="JPEG", quality=96, subsampling=0, optimize=True)
    else:
        image.save(target, format="PNG", optimize=True)
    return target
