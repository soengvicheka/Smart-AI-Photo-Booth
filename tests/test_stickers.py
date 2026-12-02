from PIL import Image
import pytest

from core.stickers import composite_sticker, create_sticker


def test_transparent_sticker_compositing_preserves_uncovered_pixels():
    background = Image.new("RGB", (24, 24), (10, 20, 30))
    sticker = Image.new("RGBA", (8, 8), (250, 50, 100, 128))
    result = composite_sticker(background, sticker, (5, 6, 8, 8))
    assert result.mode == "RGB"
    assert result.getpixel((0, 0)) == background.getpixel((0, 0))
    assert result.getpixel((8, 8)) != background.getpixel((8, 8))


def test_builtin_stickers_have_transparency_and_validate_names():
    ears = create_sticker("bunny ears")
    assert ears.mode == "RGBA"
    assert ears.getpixel((0, 0))[3] == 0
    with pytest.raises(ValueError):
        create_sticker("random placement")
