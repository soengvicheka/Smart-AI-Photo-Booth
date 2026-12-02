from PIL import Image
import pytest

from core.filters import FILTERS, apply_filter, apply_filters, adjust_image


def test_every_filter_returns_rgb_image_without_mutating_source():
    source = Image.new("RGB", (12, 8), (120, 80, 40))
    for filter_name in FILTERS:
        result = apply_filter(source, filter_name)
        assert result.mode == "RGB"
        assert result.size == source.size
        assert result is not source
    assert source.getpixel((0, 0)) == (120, 80, 40)


def test_black_and_white_filter_removes_color():
    result = apply_filter(Image.new("RGB", (1, 1), (255, 0, 0)), "Black & White")
    red, green, blue = result.getpixel((0, 0))
    assert red == green == blue


def test_unknown_filter_and_invalid_adjustment_are_rejected():
    with pytest.raises(ValueError):
        apply_filter(Image.new("RGB", (1, 1)), "Glow")
    with pytest.raises(ValueError):
        adjust_image(Image.new("RGB", (1, 1)), brightness=3)


def test_beauty_filter_intensity_and_filter_stacks():
    source = Image.new("RGB", (32, 24), (150, 100, 110))
    assert apply_filter(source, "Soft Pink", intensity=0).tobytes() == source.tobytes()
    stacked = apply_filters(source, ["Natural Skin Smoothing", "Soft Glow", "Warm Tone"], 0.6)
    assert stacked.size == source.size
    assert stacked.mode == "RGB"


def test_all_requested_beauty_filters_are_available():
    required = {
        "Natural Skin Smoothing", "Bright Skin", "Soft Glow", "Warm Tone",
        "Cool Tone", "Soft Pink", "Natural Beauty",
    }
    assert required <= set(FILTERS)
