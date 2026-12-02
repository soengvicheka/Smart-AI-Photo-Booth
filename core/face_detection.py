from __future__ import annotations

import time
import urllib.request
import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from config.app_config import APP_DIR
from core.stickers import composite_sticker, create_sticker


class FaceEffects:
    """MediaPipe face landmarks with a playful tracked overlay."""

    def __init__(self):
        try:
            import mediapipe as mp

            self._mp = mp
            self._legacy_mesh = None
            self._landmarker = None
            self._last_timestamp = 0
            self._sticker_cache: dict[str, Image.Image] = {}
            if hasattr(mp, "solutions"):
                self._legacy_mesh = mp.solutions.face_mesh.FaceMesh(
                    static_image_mode=False,
                    max_num_faces=4,
                    refine_landmarks=True,
                    min_detection_confidence=0.5,
                    min_tracking_confidence=0.5,
                )
            elif hasattr(mp, "tasks") and hasattr(mp.tasks.vision, "FaceLandmarker"):
                model_path = self._ensure_model()
                base_options = mp.tasks.BaseOptions(model_asset_path=str(model_path))
                options = mp.tasks.vision.FaceLandmarkerOptions(
                    base_options=base_options,
                    running_mode=mp.tasks.vision.RunningMode.VIDEO,
                    num_faces=4,
                    min_face_detection_confidence=0.5,
                    min_face_presence_confidence=0.5,
                    min_tracking_confidence=0.5,
                )
                self._landmarker = mp.tasks.vision.FaceLandmarker.create_from_options(options)
            else:
                raise RuntimeError("This MediaPipe build does not include face landmarks.")
        except (ImportError, AttributeError, OSError, ValueError) as exc:
            raise RuntimeError("MediaPipe face mesh is unavailable. Install the project requirements.") from exc

    @staticmethod
    def _ensure_model() -> Path:
        model_path = APP_DIR / "models" / "face_landmarker.task"
        if model_path.exists():
            return model_path
        model_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = model_path.with_suffix(".task.download")
        url = (
            "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
            "face_landmarker/float16/1/face_landmarker.task"
        )
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "Smart-AI-Photo-Booth"})
            with urllib.request.urlopen(request, timeout=30) as response, temporary_path.open("wb") as target:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    target.write(chunk)
            temporary_path.replace(model_path)
        except (OSError, TimeoutError) as exc:
            temporary_path.unlink(missing_ok=True)
            raise RuntimeError(f"Could not download the MediaPipe face model: {exc}") from exc
        return model_path

    def apply(
        self,
        rgb_frame: np.ndarray,
        effects: set[str] | None = None,
        custom_sticker_path: str | Path | None = None,
    ) -> tuple[np.ndarray, int]:
        if self._legacy_mesh is not None:
            result = self._legacy_mesh.process(rgb_frame)
            faces = result.multi_face_landmarks or []
            normalized_faces = [face.landmark for face in faces]
        else:
            timestamp = max(time.monotonic_ns() // 1_000_000, self._last_timestamp + 1)
            self._last_timestamp = timestamp
            mp_image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb_frame)
            result = self._landmarker.detect_for_video(mp_image, timestamp)
            normalized_faces = result.face_landmarks
        names = (
            {"face frame", "glasses", "sparkles"}
            if effects is None
            else {name.strip().lower() for name in effects}
        )
        output = Image.fromarray(rgb_frame.copy()).convert("RGB")
        height, width = rgb_frame.shape[:2]
        for face in normalized_faces:
            points = [(int(point.x * width), int(point.y * height)) for point in face]
            left = max(0, min(point[0] for point in points))
            top = max(0, min(point[1] for point in points))
            right = min(width, max(point[0] for point in points))
            bottom = min(height, max(point[1] for point in points))
            face_width, face_height = max(1, right - left), max(1, bottom - top)
            if "face frame" in names:
                ImageDraw.Draw(output).rounded_rectangle(
                    (left, top, right, bottom), radius=max(4, face_width // 12),
                    outline="#c469ff", width=max(2, face_width // 100),
                )

            def place(sticker_name: str, bounds: tuple[int, int, int, int]) -> None:
                nonlocal output
                if sticker_name not in self._sticker_cache:
                    self._sticker_cache[sticker_name] = create_sticker(sticker_name)
                sticker = self._sticker_cache[sticker_name]
                output = composite_sticker(output, sticker, bounds)

            if "glasses" in names:
                if len(points) > 263:
                    left_eye, right_eye = points[33], points[263]
                    eye_mid_x = (left_eye[0] + right_eye[0]) // 2
                    eye_mid_y = (left_eye[1] + right_eye[1]) // 2
                    glasses_width = max(1, int(math.dist(left_eye, right_eye) * 2.7))
                    glasses_height = max(1, int(glasses_width * 0.5))
                    glasses_bounds = (
                        eye_mid_x - glasses_width // 2,
                        eye_mid_y - glasses_height // 2,
                        glasses_width,
                        glasses_height,
                    )
                else:
                    glasses_bounds = (
                        left + int(face_width * 0.04), top + int(face_height * 0.30),
                        int(face_width * 0.92), max(1, int(face_height * 0.27)),
                    )
                place(
                    "glasses",
                    glasses_bounds,
                )
            if "cat ears" in names:
                place(
                    "cat ears",
                    (left + int(face_width * 0.08), top - int(face_height * 0.35),
                     int(face_width * 0.84), max(1, int(face_height * 0.42))),
                )
            if "bunny ears" in names:
                place(
                    "bunny ears",
                    (left + int(face_width * 0.12), top - int(face_height * 0.52),
                     int(face_width * 0.76), max(1, int(face_height * 0.58))),
                )
            if "blush" in names:
                place(
                    "blush",
                    (left + int(face_width * 0.04), top + int(face_height * 0.47),
                     int(face_width * 0.92), max(1, int(face_height * 0.26))),
                )
            if "nose" in names:
                nose = points[1] if len(points) > 1 else (left + face_width // 2, top + face_height // 2)
                place("nose", (nose[0] - face_width // 10, nose[1] - face_height // 14,
                               max(1, face_width // 5), max(1, face_height // 7)))
            if "hearts" in names:
                place(
                    "hearts",
                    (left + int(face_width * 0.66), top - int(face_height * 0.20),
                     max(1, face_width // 2), max(1, face_height // 2)),
                )
            if "sparkles" in names:
                place(
                    "sparkles",
                    (left - int(face_width * 0.20), top + int(face_height * 0.03),
                     max(1, face_width // 2), max(1, face_height // 2)),
                )
            if custom_sticker_path:
                sticker_key = str(Path(custom_sticker_path).resolve())
                if sticker_key not in self._sticker_cache:
                    with Image.open(sticker_key) as sticker_file:
                        self._sticker_cache[sticker_key] = sticker_file.convert("RGBA")
                output = composite_sticker(
                    output,
                    self._sticker_cache[sticker_key],
                    (left + int(face_width * 0.66), top + int(face_height * 0.35),
                     max(1, face_width // 3), max(1, face_height // 3)),
                )
        return np.asarray(output), len(normalized_faces)

    def close(self) -> None:
        if self._legacy_mesh is not None:
            self._legacy_mesh.close()
        if self._landmarker is not None:
            self._landmarker.close()
