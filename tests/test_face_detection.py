from types import SimpleNamespace

import numpy as np

from core.face_detection import FaceEffects


class FakeMesh:
    def __init__(self, faces):
        self.faces = faces

    def process(self, _frame):
        return SimpleNamespace(multi_face_landmarks=self.faces)


def _landmarks():
    points = [SimpleNamespace(x=0.5, y=0.5) for _ in range(468)]
    points[10] = SimpleNamespace(x=0.3, y=0.2)
    points[152] = SimpleNamespace(x=0.7, y=0.8)
    points[33] = SimpleNamespace(x=0.4, y=0.42)
    points[263] = SimpleNamespace(x=0.6, y=0.42)
    points[1] = SimpleNamespace(x=0.5, y=0.55)
    return SimpleNamespace(landmark=points)


def _face_effects(face):
    effects = object.__new__(FaceEffects)
    effects._legacy_mesh = FakeMesh([face] if face else [])
    effects._landmarker = None
    effects._sticker_cache = {}
    effects._mp = None
    effects._last_timestamp = 0
    return effects


def test_face_effects_place_selected_stickers_using_face_landmarks():
    source = np.zeros((200, 200, 3), dtype=np.uint8)
    processor = _face_effects(_landmarks())
    output, count = processor.apply(
        source,
        {"face frame", "glasses", "cat ears", "blush", "nose", "hearts", "sparkles"},
    )
    assert count == 1
    assert output.shape == source.shape
    assert np.count_nonzero(output) > 0


def test_no_face_leaves_preview_unmodified():
    source = np.zeros((100, 100, 3), dtype=np.uint8)
    output, count = _face_effects(None).apply(source, {"glasses"})
    assert count == 0
    assert np.array_equal(output, source)
