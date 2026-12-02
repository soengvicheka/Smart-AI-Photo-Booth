from PIL import Image
import pytest

from core.photo_strip import create_strip, save_strip


@pytest.mark.parametrize("layout", [2, 4, 6])
@pytest.mark.parametrize("orientation", ["vertical", "horizontal"])
def test_strip_layout_dimensions_and_format(layout, orientation):
    images = [Image.new("RGB", (32 + index, 24), (index * 20, 50, 90)) for index in range(layout)]
    strip = create_strip(images, layout=layout, orientation=orientation, caption="Hello")
    assert strip.mode == "RGB"
    assert strip.size == ((720, 980) if orientation == "vertical" else (1100, 620))


def test_strip_validates_count_and_image_selection():
    with pytest.raises(ValueError):
        create_strip([Image.new("RGB", (10, 10))], layout=2)
    with pytest.raises(ValueError):
        create_strip([], layout=4)
    with pytest.raises(ValueError):
        create_strip([Image.new("RGB", (10, 10))] * 4, layout=4, orientation="grid", spacing=101)


def test_strip_saves_png_and_jpeg(tmp_path):
    image = create_strip([Image.new("RGB", (20, 20))] * 2, layout=2)
    png = save_strip(image, tmp_path, "PNG")
    jpg = save_strip(image, tmp_path, "JPG")
    assert png.suffix == ".png" and png.exists()
    assert jpg.suffix == ".jpg" and jpg.exists()


def test_three_photo_strip_and_four_photo_grid_templates():
    photos = [Image.new("RGB", (50, 40), (40, 100, 170)) for _ in range(6)]
    three = create_strip(photos[:3], layout=3, orientation="vertical", template="Cute Pastel")
    grid = create_strip(photos[:4], layout=4, orientation="grid", template="Minimal White")
    collage = create_strip(photos, layout=6, orientation="collage", template="Retro Film")
    assert three.size == (720, 980)
    assert grid.size == collage.size == (900, 900)
