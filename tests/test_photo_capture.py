from PIL import Image

from core.photo_capture import process_photo, save_photo, save_photo_pair


def test_photo_save_creates_valid_image(tmp_path):
    photo = Image.new("RGB", (48, 32), (20, 140, 220))
    path = save_photo(photo, tmp_path, "Cool")
    with Image.open(path) as saved:
        assert saved.size == (48, 32)
        assert saved.format == "JPEG"
    assert "_cool_" in path.name


def test_processing_applies_selected_filter():
    image = Image.new("RGB", (4, 4), (255, 0, 0))
    result = process_photo(image, "Black & White", brightness=1, contrast=1)
    assert result.getpixel((0, 0))[0] == result.getpixel((0, 0))[1]


def test_original_and_edited_versions_are_saved_separately(tmp_path):
    original = Image.new("RGB", (48, 32), (240, 20, 40))
    edited = process_photo(original, "Black & White")
    original_path, edited_path = save_photo_pair(original, edited, tmp_path, "Black & White")
    assert original_path.parent.name == "originals"
    assert edited_path.parent.name == "edited"
    with Image.open(original_path) as saved_original, Image.open(edited_path) as saved_edited:
        assert saved_original.size == saved_edited.size == (48, 32)
        assert saved_original.format == "PNG"
        assert saved_original.getpixel((0, 0))[0] != saved_original.getpixel((0, 0))[1]
        assert saved_edited.getpixel((0, 0))[0] == saved_edited.getpixel((0, 0))[1]
