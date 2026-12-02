import time

import numpy as np

from core.camera import Camera


class FakeCapture:
    def __init__(self, index: int, opened: bool = True):
        self.index = index
        self.opened = opened
        self.released = False

    def isOpened(self):
        return self.opened

    def set(self, _property, _value):
        return True

    def read(self):
        time.sleep(0.005)
        if self.released or not self.opened:
            return False, None
        return True, np.full((4, 6, 3), self.index, dtype=np.uint8)

    def release(self):
        self.released = True


def test_camera_switch_releases_old_device_and_publishes_frames(monkeypatch):
    captures = []

    def open_capture(index, *_args):
        capture = FakeCapture(index)
        captures.append(capture)
        return capture

    monkeypatch.setattr("core.camera.cv2.VideoCapture", open_capture)
    camera = Camera()
    assert camera.start(0, 640, 480)
    deadline = time.monotonic() + 1
    while camera.get_frame() is None and time.monotonic() < deadline:
        time.sleep(0.01)
    assert camera.get_frame().shape == (4, 6, 3)
    assert camera.start(1, 1280, 720)
    assert captures[0].released
    camera.stop()
    assert captures[1].released


def test_camera_reports_missing_device_and_releases_handle(monkeypatch):
    capture = FakeCapture(0, opened=False)
    monkeypatch.setattr("core.camera.cv2.VideoCapture", lambda *_args: capture)
    camera = Camera()
    assert not camera.start(0)
    assert camera.error == "Could not open camera 0."
    assert capture.released
