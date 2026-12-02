# Smart AI Photo Booth

Smart AI Photo Booth is a Windows-friendly desktop photo booth built with Python. It combines a live webcam studio, blendable beauty looks, MediaPipe face-following effects, countdown sessions, a searchable gallery, and print-ready strips and collages. Photos and preferences are stored locally.

## Features

- Dark CustomTkinter interface with Home, Photo Booth, AI Effects, Gallery, Photo Strips, and Settings views.
- OpenCV camera reader thread, camera index selection, resolution controls, mirroring, brightness, and contrast.
- Natural Skin Smoothing, Bright Skin, Soft Glow, Warm Tone, Cool Tone, Vintage, Black & White, Soft Pink, and Natural Beauty filters. Adjust effect intensity, combine compatible filters, and see the live preview before capture.
- 3-, 5-, and 10-second countdown, single shots, 2/4/6-photo sessions, capture flash, individual retakes, and automatic session strip creation.
- MediaPipe face detection and landmark tracking with glasses, cat/bunny ears, blush, nose, hearts, sparkles, and user-selected transparent PNG stickers.
- Lossless PNG originals and high-quality edited JPEGs stored separately under `photos/originals` and `photos/edited`; SQLite stores metadata, session IDs, settings, and strip records.
- Date-filtered gallery with edited/original preview and export, retake, and delete actions.
- 2/3/4-photo vertical prints, 4-photo grids, 6-photo collages, seven visual templates, background colors, decorative accents, adjustable spacing/borders, captions, date/time, and PNG/JPG export.

On MediaPipe releases that use the newer Tasks API, enabling face effects downloads the official face-landmarker model once to `%LOCALAPPDATA%\SmartAIPhotoBooth\models`. Model loading and image preview/capture processing run outside the Tk event loop.

## Technology

Python 3.11+, CustomTkinter, OpenCV, Pillow, NumPy, MediaPipe, SQLite, and pytest.

## Installation

1. Install Python 3.11 or newer and ensure `python` is on your Windows PATH.
2. Open this folder in VS Code and create a virtual environment:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. Install dependencies:

   ```powershell
   python -m pip install --upgrade pip
   python -m pip install -r requirements.txt
   ```

   MediaPipe wheels vary by Python version and platform. If no compatible MediaPipe wheel is available for your Python installation, camera capture and all non-AI features still work; face effects display an explanatory message.

## Run

Connect or enable a webcam, then run:

```powershell
python main.py
```

By default, the SQLite database and photo files are stored under `%LOCALAPPDATA%\SmartAIPhotoBooth`. Change the photo root in **Settings**. The app creates `photos` and `strips` folders at the selected location.

## Tests

```powershell
python -m pytest
```

The tests cover filters and validation, original/edited image saving, sticker alpha compositing, camera reader lifecycle with a fake camera, strip layouts and exports, SQLite operations and schema migration, and storage-directory setup. Actual webcam hardware and face tracking with a live face require manual verification on a machine with a camera and a graphical Windows session.

## Project structure

```text
Smart AI Photo Booth/
├── main.py
├── requirements.txt
├── README.md
├── config/
│   └── app_config.py
├── core/
│   ├── camera.py
│   ├── face_detection.py
│   ├── filters.py
│   ├── photo_capture.py
│   ├── photo_strip.py
│   └── stickers.py
├── database/
│   └── db.py
├── ui/
│   └── dashboard.py
└── tests/
    ├── test_config.py
    ├── test_database.py
    ├── test_filters.py
    ├── test_photo_capture.py
    ├── test_photo_strip.py
    ├── test_stickers.py
    └── test_camera.py
```

## Screenshots

Screenshots can be added here after launching the application on a desktop with a webcam.

## Future improvements

- Add additional sticker packs and user-selectable face-tracking overlays.
- Add printer integration, more strip templates, and explicit batch retake review.
- Add gallery pagination and optional backup/synchronization.
- Package a signed Windows installer with bundled resources.
