from __future__ import annotations

import threading
import time

import cv2
import numpy as np


class Camera:
    """Continuously reads frames on a worker thread to keep the UI responsive."""

    def __init__(self):
        self._capture: cv2.VideoCapture | None = None
        self._thread: threading.Thread | None = None
        self._stop_event: threading.Event | None = None
        self._lock = threading.Lock()
        self._frame: np.ndarray | None = None
        self._error: str | None = None
        self.index: int | None = None

    @property
    def error(self) -> str | None:
        return self._error

    @property
    def is_open(self) -> bool:
        return self._capture is not None and self._capture.isOpened()

    def start(self, index: int = 0, width: int = 1280, height: int = 720) -> bool:
        self.stop()
        self._error = None
        capture = cv2.VideoCapture(index, cv2.CAP_DSHOW) if hasattr(cv2, "CAP_DSHOW") else cv2.VideoCapture(index)
        if not capture.isOpened():
            capture.release()
            self._error = f"Could not open camera {index}."
            return False
        capture.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self._capture = capture
        self.index = index
        stop_event = threading.Event()
        self._stop_event = stop_event
        self._thread = threading.Thread(
            target=self._read_loop,
            args=(capture, stop_event),
            name="photo-booth-camera",
            daemon=True,
        )
        self._thread.start()
        return True

    def _read_loop(self, capture: cv2.VideoCapture, stop_event: threading.Event) -> None:
        while not stop_event.is_set():
            success, frame = capture.read()
            if not success:
                if not stop_event.is_set():
                    self._error = "Camera stopped delivering frames."
                    with self._lock:
                        self._frame = None
                time.sleep(0.05)
                continue
            self._error = None
            with self._lock:
                self._frame = frame

    def get_frame(self) -> np.ndarray | None:
        with self._lock:
            return None if self._frame is None else self._frame.copy()

    def stop(self) -> None:
        if self._stop_event is not None:
            self._stop_event.set()
        thread = self._thread
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=1.5)
        capture, self._capture = self._capture, None
        if capture is not None:
            capture.release()
        self._thread = None
        with self._lock:
            self._frame = None

    @staticmethod
    def available_cameras(limit: int = 5) -> list[int]:
        cameras: list[int] = []
        for index in range(limit):
            capture = cv2.VideoCapture(index, cv2.CAP_DSHOW)
            if capture.isOpened():
                cameras.append(index)
            capture.release()
        return cameras
