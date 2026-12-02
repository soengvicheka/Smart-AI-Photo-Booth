from __future__ import annotations

import threading
import sqlite3
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import date
from pathlib import Path
from tkinter import TclError, filedialog, messagebox
from typing import Any

import customtkinter as ctk
import cv2
import numpy as np
from PIL import Image, ImageOps

from config.app_config import APP_NAME, APP_DIR, DB_PATH, DEFAULT_SETTINGS, ensure_directories
from core.camera import Camera
from core.face_detection import FaceEffects
from core.filters import FILTERS
from core.photo_capture import process_photo, save_photo_pair
from core.photo_strip import TEMPLATES, create_strip, save_strip
from core.stickers import STICKER_NAMES
from database.db import Database


BG = "#111019"
PANEL = "#1b1925"
PANEL_LIGHT = "#242130"
PURPLE = "#a78bfa"
PINK = "#f472b6"
MUTED = "#aaa5b7"


class PhotoBoothApp:
    def __init__(self, root: ctk.CTk):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("1440x900")
        self.root.minsize(1000, 680)
        self.root.configure(fg_color=BG)
        self.db = Database(DB_PATH)
        self.settings = {**DEFAULT_SETTINGS, **self.db.get_settings()}
        if self.settings["default_filter"] not in FILTERS:
            self.settings["default_filter"] = "Original"
        ctk.set_appearance_mode(self.settings.get("theme", "dark"))
        self.storage = ensure_directories(self.settings["save_location"])
        self.settings["save_location"] = str(self.storage)
        self.camera = Camera()
        self.image_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="photo-booth-images")
        self._preview_future: Future | None = None
        self._capture_future: Future | None = None
        self.face_effects: FaceEffects | None = None
        self.face_effects_error: str | None = None
        self._face_load_token = 0
        self.face_var = ctk.BooleanVar(value=False)
        default_effects = {"face frame", "glasses", "sparkles"}
        self.face_effect_vars = {
            name.title(): ctk.BooleanVar(value=name in default_effects)
            for name in (*STICKER_NAMES, "face frame")
        }
        self.custom_sticker_path: str | None = None
        self.custom_sticker_enabled_var = ctk.BooleanVar(value=False)
        self.page = "Capture"
        self.page_frame: ctk.CTkFrame | None = None
        self.preview_widget: ctk.CTkLabel | None = None
        self.preview_image: ctk.CTkImage | None = None
        self.status_var = ctk.StringVar(value="Starting camera…")
        self.filter_var = ctk.StringVar(value=self.settings["default_filter"])
        self.filter_intensity_var = ctk.DoubleVar(value=0.8)
        self.active_filters = (
            [] if self.filter_var.get().strip().lower() == "original" else [self.filter_var.get()]
        )
        self.filter_stack_vars = {
            name: ctk.BooleanVar(value=name == self.filter_var.get())
            for name in (
                "Natural Skin Smoothing", "Bright Skin", "Soft Glow", "Warm Tone",
                "Cool Tone", "Soft Pink", "Natural Beauty",
            )
        }
        self.camera_var = ctk.StringVar(value=self.settings["camera_index"])
        self.countdown_var = ctk.StringVar(value=self.settings["countdown"])
        self.resolution_var = ctk.StringVar(value=self.settings["photo_resolution"])
        self.mirror_var = ctk.BooleanVar(value=True)
        self.session_size_var = ctk.StringVar(value="4")
        self.brightness_var = ctk.DoubleVar(value=1.0)
        self.contrast_var = ctk.DoubleVar(value=1.0)
        self.timer_var = ctk.StringVar(value="")
        self.count_var = ctk.StringVar(value=str(len(self.db.list_photos())))
        self._countdown_job: str | None = None
        self._flash_job: str | None = None
        self._sequence_remaining = 0
        self._sequence_id: str | None = None
        self._session_target_count = 1
        self._retake_target_id: int | None = None
        self._recent_sequence_ids: list[int] = []
        self._gallery_search = ""
        self._strip_selected: set[int] = set()
        self._strip_preview: Image.Image | None = None
        self._strip_options: dict[str, Any] = {}
        self._strip_future: Future | None = None
        self._strip_date_var = ctk.BooleanVar(value=True)
        self._strip_decorations_var = ctk.BooleanVar(value=True)
        self._build_shell()
        self.show_page("Capture")
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.after(200, self._start_camera)
        self._preview_job: str | None = self.root.after(100, self._update_preview)

    def _build_shell(self) -> None:
        self.root.grid_rowconfigure(1, weight=1)
        self.root.grid_columnconfigure(0, weight=1)
        header = ctk.CTkFrame(self.root, height=76, corner_radius=0, fg_color="#171521")
        header.grid(row=0, column=0, sticky="ew")
        header.grid_columnconfigure(1, weight=1)
        brand = ctk.CTkFrame(header, fg_color="transparent")
        brand.grid(row=0, column=0, padx=26, pady=14, sticky="w")
        ctk.CTkLabel(
            brand, text="✦", font=ctk.CTkFont(size=25, weight="bold"), text_color=PINK
        ).pack(side="left", padx=(0, 11))
        title_box = ctk.CTkFrame(brand, fg_color="transparent")
        title_box.pack(side="left")
        ctk.CTkLabel(
            title_box, text="LUMEN", font=ctk.CTkFont(size=18, weight="bold"), text_color="#f8f5ff"
        ).pack(anchor="w")
        ctk.CTkLabel(
            title_box, text="SMART AI PHOTO BOOTH", font=ctk.CTkFont(size=9, weight="bold"),
            text_color=MUTED,
        ).pack(anchor="w")
        self.header_status = ctk.CTkLabel(
            header, textvariable=self.status_var, text_color=MUTED, font=ctk.CTkFont(size=12)
        )
        self.header_status.grid(row=0, column=2, padx=28, sticky="e")
        shell = ctk.CTkFrame(self.root, fg_color=BG, corner_radius=0)
        shell.grid(row=1, column=0, sticky="nsew")
        shell.grid_rowconfigure(0, weight=1)
        shell.grid_columnconfigure(1, weight=1)
        self.sidebar = ctk.CTkFrame(shell, width=220, corner_radius=0, fg_color="#171521")
        self.sidebar.grid(row=0, column=0, sticky="ns")
        self.sidebar.grid_propagate(False)
        ctk.CTkLabel(
            self.sidebar, text="WORKSPACE", text_color="#777285",
            font=ctk.CTkFont(size=10, weight="bold"),
        ).pack(anchor="w", padx=23, pady=(27, 12))
        self.nav_buttons: dict[str, ctk.CTkButton] = {}
        for label, icon in (
            ("Home", "⌂"),
            ("Photo Booth", "◉"),
            ("AI Effects", "✧"),
            ("Photo Gallery", "▦"),
            ("My Photo Strips", "▤"),
            ("Settings", "⚙"),
        ):
            button = ctk.CTkButton(
                self.sidebar,
                text=f"{icon}   {label}",
                anchor="w",
                height=46,
                corner_radius=12,
                fg_color="transparent",
                hover_color="#2b2737",
                text_color="#c9c4d2",
                font=ctk.CTkFont(size=13, weight="bold"),
                command=lambda page=label: self.show_page(page),
            )
            button.pack(fill="x", padx=12, pady=3)
            self.nav_buttons[label] = button
        ctk.CTkFrame(self.sidebar, fg_color="transparent").pack(expand=True, fill="both")
        ctk.CTkLabel(
            self.sidebar, text="YOUR MOMENTS,\nMADE MAGIC.", justify="left",
            text_color="#777285", font=ctk.CTkFont(size=10, weight="bold"),
        ).pack(anchor="w", padx=23, pady=(0, 25))
        self.content = ctk.CTkFrame(shell, fg_color=BG, corner_radius=0)
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)

    def show_page(self, page: str) -> None:
        page_routes = {
            "Home": "Home",
            "Photo Booth": "Capture",
            "Capture": "Capture",
            "AI Effects": "AI Effects",
            "Photo Gallery": "Gallery",
            "Gallery": "Gallery",
            "My Photo Strips": "Photo strips",
            "Photo strips": "Photo strips",
            "Settings": "Settings",
        }
        self.page = page_routes.get(page, "Capture")
        for label, button in self.nav_buttons.items():
            active_page = page_routes.get(label, label)
            button.configure(
                fg_color="#322941" if active_page == self.page else "transparent",
                text_color="#ffffff" if active_page == self.page else "#c9c4d2",
            )
        if self.page_frame is not None:
            self.page_frame.destroy()
        self.preview_widget = None
        frame = ctk.CTkFrame(self.content, fg_color=BG, corner_radius=0)
        frame.grid(row=0, column=0, sticky="nsew")
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_columnconfigure(0, weight=1)
        self.page_frame = frame
        if self.page == "Home":
            self._build_home_page(frame)
        elif self.page == "Capture":
            self._build_capture_page(frame)
        elif self.page == "AI Effects":
            self._build_ai_effects_page(frame)
        elif self.page == "Gallery":
            self._build_gallery_page(frame)
        elif page == "Photo strips":
            self._build_strips_page(frame)
        else:
            self._build_settings_page(frame)

    def _page_heading(self, parent: ctk.CTkFrame, title: str, subtitle: str) -> None:
        heading = ctk.CTkFrame(parent, fg_color="transparent")
        heading.grid(row=0, column=0, sticky="ew", padx=30, pady=(25, 16))
        ctk.CTkLabel(
            heading, text=title, text_color="#f8f5ff", font=ctk.CTkFont(size=25, weight="bold")
        ).pack(anchor="w")
        ctk.CTkLabel(
            heading, text=subtitle, text_color=MUTED, font=ctk.CTkFont(size=12)
        ).pack(anchor="w", pady=(3, 0))

    def _build_home_page(self, parent: ctk.CTkFrame) -> None:
        self._page_heading(parent, "Welcome to Lumen.", "A little studio for your favorite moments.")
        content = ctk.CTkFrame(parent, fg_color="transparent")
        content.grid(row=1, column=0, sticky="nsew", padx=30, pady=(0, 25))
        content.grid_columnconfigure(0, weight=1)
        content.grid_columnconfigure(1, weight=1)
        hero = ctk.CTkFrame(content, fg_color="#292139", corner_radius=22)
        hero.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 16))
        ctk.CTkLabel(
            hero, text="Ready for your close-up?", text_color="#fffaff",
            font=ctk.CTkFont(size=27, weight="bold"),
        ).pack(anchor="w", padx=26, pady=(24, 4))
        ctk.CTkLabel(
            hero, text="Choose a look, invite your favorite people, and let the camera do the rest.",
            text_color="#d2c9df", font=ctk.CTkFont(size=13),
        ).pack(anchor="w", padx=26)
        ctk.CTkButton(
            hero, text="Open photo booth  →", height=42, fg_color="#8b5cf6",
            hover_color="#7444d0", command=lambda: self.show_page("Photo Booth"),
        ).pack(anchor="w", padx=26, pady=20)
        for column, (title, value, description, page) in enumerate(
            (
                ("MEMORIES", str(len(self.db.list_photos())), "photos in your gallery", "Photo Gallery"),
                ("KEEPSAKES", str(len(self.db.list_strips())), "saved photo strips", "My Photo Strips"),
            )
        ):
            card = ctk.CTkFrame(content, fg_color=PANEL, corner_radius=18)
            card.grid(row=1, column=column, sticky="nsew", padx=(0, 8) if column == 0 else (8, 0))
            ctk.CTkLabel(card, text=title, text_color=MUTED, font=ctk.CTkFont(size=10, weight="bold")).pack(
                anchor="w", padx=20, pady=(17, 3)
            )
            ctk.CTkLabel(card, text=value, text_color="#f8f5ff", font=ctk.CTkFont(size=31, weight="bold")).pack(
                anchor="w", padx=20
            )
            ctk.CTkLabel(card, text=description, text_color=MUTED, font=ctk.CTkFont(size=11)).pack(
                anchor="w", padx=20, pady=(0, 10)
            )
            ctk.CTkButton(
                card, text="View", height=30, fg_color="#40334f", hover_color="#55436b",
                command=lambda target=page: self.show_page(target),
            ).pack(anchor="w", padx=20, pady=(0, 16))

    def _build_ai_effects_page(self, parent: ctk.CTkFrame) -> None:
        self._page_heading(parent, "AI effects studio.", "Face-following overlays, plus a filter stack you can make your own.")
        body = ctk.CTkFrame(parent, fg_color="transparent")
        body.grid(row=1, column=0, sticky="nsew", padx=30, pady=(0, 25))
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=1)
        face_card = ctk.CTkFrame(body, fg_color=PANEL, corner_radius=18)
        face_card.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        ctk.CTkLabel(
            face_card, text="FACE-TRACKING STICKERS", text_color="#f2eefb",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).pack(anchor="w", padx=20, pady=(20, 7))
        ctk.CTkLabel(
            face_card, text="Effects follow detected face landmarks and are included in saved photos.",
            text_color=MUTED, wraplength=360, justify="left",
        ).pack(anchor="w", padx=20, pady=(0, 10))
        ctk.CTkCheckBox(
            face_card, text="Enable face tracking", variable=self.face_var,
            command=self._toggle_face_effects, checkbox_width=20, checkbox_height=20,
        ).pack(anchor="w", padx=20, pady=(0, 8))
        for name, variable in self.face_effect_vars.items():
            ctk.CTkCheckBox(
                face_card, text=name, variable=variable, checkbox_width=18, checkbox_height=18,
            ).pack(anchor="w", padx=24, pady=4)
        custom_row = ctk.CTkFrame(face_card, fg_color="transparent")
        custom_row.pack(fill="x", padx=20, pady=(12, 8))
        ctk.CTkButton(
            custom_row, text="Choose transparent PNG sticker…", height=34,
            fg_color="#40334f", hover_color="#55436b", command=self._choose_custom_sticker,
        ).pack(anchor="w")
        ctk.CTkCheckBox(
            face_card, text="Use selected custom sticker",
            variable=self.custom_sticker_enabled_var, checkbox_width=18, checkbox_height=18,
        ).pack(anchor="w", padx=20, pady=(0, 7))
        self.custom_sticker_label = ctk.CTkLabel(
            face_card,
            text=Path(self.custom_sticker_path).name if self.custom_sticker_path else "No custom sticker selected",
            text_color=MUTED, font=ctk.CTkFont(size=10),
        )
        self.custom_sticker_label.pack(anchor="w", padx=20, pady=(0, 16))

        filter_card = ctk.CTkFrame(body, fg_color=PANEL, corner_radius=18)
        filter_card.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        ctk.CTkLabel(
            filter_card, text="BEAUTY FILTER STACK", text_color="#f2eefb",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).pack(anchor="w", padx=20, pady=(20, 7))
        ctk.CTkLabel(
            filter_card, text="Combine subtle smoothing, glow, warmth, and color looks. Intensity is adjustable in Photo Booth.",
            text_color=MUTED, wraplength=360, justify="left",
        ).pack(anchor="w", padx=20, pady=(0, 12))
        for name, variable in self.filter_stack_vars.items():
            ctk.CTkCheckBox(
                filter_card, text=name, variable=variable, checkbox_width=18, checkbox_height=18,
            ).pack(anchor="w", padx=20, pady=5)
        ctk.CTkButton(
            filter_card, text="Apply filter stack", height=37, fg_color="#8b5cf6",
            hover_color="#7444d0", command=self._apply_filter_stack,
        ).pack(anchor="w", padx=20, pady=(18, 8))
        ctk.CTkButton(
            filter_card, text="Reset to Original", height=34, fg_color="#40334f",
            hover_color="#55436b", command=self._reset_filter_stack,
        ).pack(anchor="w", padx=20, pady=(0, 18))
        ctk.CTkButton(
            body, text="Open photo booth preview  →", height=42, fg_color="#8b5cf6",
            hover_color="#7444d0", command=lambda: self.show_page("Photo Booth"),
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(16, 0))

    def _choose_custom_sticker(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.root,
            title="Choose a transparent sticker",
            filetypes=[("PNG stickers", "*.png")],
        )
        if not path:
            return
        try:
            with Image.open(path) as sticker:
                has_alpha = "A" in sticker.getbands() or "transparency" in sticker.info
                if sticker.format != "PNG" or not has_alpha:
                    raise ValueError("Choose a PNG sticker with a transparency channel.")
                sticker.verify()
        except (OSError, ValueError) as exc:
            messagebox.showerror("Invalid sticker", str(exc), parent=self.root)
            return
        self.custom_sticker_path = path
        self.custom_sticker_enabled_var.set(True)
        if hasattr(self, "custom_sticker_label") and self.custom_sticker_label.winfo_exists():
            self.custom_sticker_label.configure(text=Path(path).name)

    def _apply_filter_stack(self) -> None:
        selected = [name for name, variable in self.filter_stack_vars.items() if variable.get()]
        self.active_filters = selected
        self.filter_var.set(selected[0] if selected else "Original")
        if hasattr(self, "capture_filter_label") and self.capture_filter_label.winfo_exists():
            self.capture_filter_label.configure(
                text="FILTER STACK" if len(selected) > 1 else self.filter_var.get().upper()
            )
        self.show_page("Photo Booth")

    def _reset_filter_stack(self) -> None:
        for variable in self.filter_stack_vars.values():
            variable.set(False)
        self._filter_changed("Original")
        self.brightness_var.set(1.0)
        self.contrast_var.set(1.0)
        self.filter_intensity_var.set(1.0)
        for variable in self.face_effect_vars.values():
            variable.set(False)
        self.custom_sticker_enabled_var.set(False)
        self.custom_sticker_path = None
        self.face_var.set(False)
        self._toggle_face_effects()
        if hasattr(self, "capture_filter_label") and self.capture_filter_label.winfo_exists():
            self.capture_filter_label.configure(text="ORIGINAL")
        if hasattr(self, "custom_sticker_label") and self.custom_sticker_label.winfo_exists():
            self.custom_sticker_label.configure(text="No custom sticker selected")

    def _selected_face_effects(self) -> set[str]:
        return {name.lower() for name, variable in self.face_effect_vars.items() if variable.get()}

    @staticmethod
    def _card(parent: ctk.CTkFrame, **grid_options) -> ctk.CTkFrame:
        card = ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=18)
        card.grid(**grid_options)
        return card

    def _build_capture_page(self, parent: ctk.CTkFrame) -> None:
        self._page_heading(parent, "Make a moment.", "Set the mood, find your light, and strike a pose.")
        body = ctk.CTkFrame(parent, fg_color="transparent")
        body.grid(row=1, column=0, sticky="nsew", padx=30, pady=(0, 25))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=0, minsize=300)
        camera_card = self._card(body, row=0, column=0, sticky="nsew", padx=(0, 18))
        camera_card.grid_rowconfigure(1, weight=1)
        camera_card.grid_columnconfigure(0, weight=1)
        top = ctk.CTkFrame(camera_card, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=19, pady=(16, 8))
        ctk.CTkLabel(top, text="LIVE PREVIEW", font=ctk.CTkFont(size=11, weight="bold"), text_color="#d9d4e5").pack(side="left")
        self.capture_filter_label = ctk.CTkLabel(
            top, text=self.filter_var.get().upper(), fg_color="#342a45", corner_radius=20,
            text_color="#d8b4fe", font=ctk.CTkFont(size=10, weight="bold"),
        )
        self.capture_filter_label.pack(side="right", padx=(8, 0), ipadx=9, ipady=5)
        ctk.CTkLabel(
            top, textvariable=self.count_var, text_color="#f8f5ff", font=ctk.CTkFont(size=12, weight="bold")
        ).pack(side="right")
        preview_frame = ctk.CTkFrame(camera_card, fg_color="#0b0a10", corner_radius=13)
        preview_frame.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 12))
        preview_frame.grid_rowconfigure(0, weight=1)
        preview_frame.grid_columnconfigure(0, weight=1)
        self.preview_widget = ctk.CTkLabel(
            preview_frame, text="Connecting to camera…", text_color=MUTED,
            font=ctk.CTkFont(size=16),
        )
        self.preview_widget.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        overlay = ctk.CTkLabel(
            preview_frame, textvariable=self.timer_var, text_color="white",
            font=ctk.CTkFont(size=88, weight="bold"),
        )
        overlay.place(relx=0.5, rely=0.5, anchor="center")
        self.flash_overlay = ctk.CTkFrame(preview_frame, fg_color="#ffffff", corner_radius=13)
        self.flash_overlay.place_forget()
        toolbar = ctk.CTkFrame(camera_card, fg_color="transparent")
        toolbar.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 17))
        toolbar.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(toolbar, text="FILTER", text_color=MUTED, font=ctk.CTkFont(size=9, weight="bold")).pack(side="left", padx=(0, 9))
        ctk.CTkOptionMenu(
            toolbar, values=list(FILTERS), variable=self.filter_var, width=145, height=34,
            fg_color=PANEL_LIGHT, button_color="#604c80", command=self._filter_changed,
        ).pack(side="left")
        ctk.CTkButton(
            toolbar, text="Stack…", width=72, height=32, fg_color="#40334f",
            hover_color="#55436b", command=lambda: self.show_page("AI Effects"),
        ).pack(side="left", padx=(7, 0))
        ctk.CTkCheckBox(
            toolbar, text="Mirror", variable=self.mirror_var, width=80, checkbox_width=18,
            checkbox_height=18, font=ctk.CTkFont(size=11),
        ).pack(side="right", padx=8)
        controls = ctk.CTkScrollableFrame(body, width=300, fg_color=PANEL, corner_radius=18)
        controls.grid(row=0, column=1, sticky="nsew")
        controls.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(controls, text="CAMERA CONTROLS", text_color="#f2eefb", font=ctk.CTkFont(size=12, weight="bold")).grid(
            row=0, column=0, sticky="w", padx=18, pady=(18, 12)
        )
        self._control_label(controls, "Camera", 1)
        ctk.CTkOptionMenu(
            controls, variable=self.camera_var, values=[str(i) for i in range(5)],
            height=34, fg_color=PANEL_LIGHT, button_color="#604c80",
            command=self._change_camera,
        ).grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 10))
        self._control_label(controls, "Resolution", 3)
        ctk.CTkOptionMenu(
            controls, variable=self.resolution_var,
            values=["640x480", "1280x720", "1920x1080"],
            height=34, fg_color=PANEL_LIGHT, button_color="#604c80",
            command=self._change_resolution,
        ).grid(row=4, column=0, sticky="ew", padx=18, pady=(0, 8))
        self._control_label(controls, "Brightness", 5)
        ctk.CTkSlider(
            controls, from_=0.5, to=1.5, variable=self.brightness_var,
            button_color=PURPLE, progress_color=PURPLE, command=lambda _: None,
        ).grid(row=6, column=0, sticky="ew", padx=18, pady=(0, 8))
        self._control_label(controls, "Contrast", 7)
        ctk.CTkSlider(
            controls, from_=0.5, to=1.5, variable=self.contrast_var,
            button_color=PINK, progress_color=PINK,
        ).grid(row=8, column=0, sticky="ew", padx=18, pady=(0, 7))
        self._control_label(controls, "Filter intensity", 9)
        ctk.CTkSlider(
            controls, from_=0, to=1, variable=self.filter_intensity_var,
            button_color="#60a5fa", progress_color="#60a5fa",
        ).grid(row=10, column=0, sticky="ew", padx=18, pady=(0, 9))
        ctk.CTkCheckBox(
            controls, text="Enable AI face tracking", variable=self.face_var,
            checkbox_width=18, checkbox_height=18, font=ctk.CTkFont(size=11),
            command=self._toggle_face_effects,
        ).grid(row=11, column=0, sticky="w", padx=18, pady=(4, 4))
        ctk.CTkButton(
            controls, text="Choose face stickers…", height=30, fg_color="#40334f",
            hover_color="#55436b", command=lambda: self.show_page("AI Effects"),
        ).grid(row=12, column=0, sticky="ew", padx=18, pady=(0, 10))
        ctk.CTkLabel(controls, text="COUNTDOWN", text_color=MUTED, font=ctk.CTkFont(size=9, weight="bold")).grid(
            row=13, column=0, sticky="w", padx=18, pady=(0, 5)
        )
        countdown_control = ctk.CTkSegmentedButton(
            controls, values=["3 sec", "5 sec", "10 sec"], height=34,
            selected_color="#7757a8", selected_hover_color="#8765ba",
            command=self._countdown_changed,
        )
        countdown_control.set(f"{self.countdown_var.get()} sec")
        countdown_control.grid(row=14, column=0, sticky="ew", padx=18, pady=(0, 10))
        ctk.CTkLabel(controls, text="SESSION PHOTOS", text_color=MUTED, font=ctk.CTkFont(size=9, weight="bold")).grid(
            row=15, column=0, sticky="w", padx=18, pady=(0, 5)
        )
        ctk.CTkOptionMenu(
            controls, variable=self.session_size_var, values=["1", "2", "4", "6"],
            height=32, fg_color=PANEL_LIGHT, button_color="#604c80",
        ).grid(row=16, column=0, sticky="ew", padx=18, pady=(0, 10))
        capture_actions = ctk.CTkFrame(controls, fg_color="transparent")
        capture_actions.grid(row=17, column=0, sticky="ew", padx=18, pady=(0, 8))
        capture_actions.grid_columnconfigure(0, weight=1)
        capture_actions.grid_columnconfigure(1, weight=1)
        ctk.CTkButton(
            capture_actions, text="✦  Capture", height=45, corner_radius=13,
            fg_color="#8b5cf6", hover_color="#7444d0",
            font=ctk.CTkFont(size=12, weight="bold"), command=lambda: self._begin_capture(1),
        ).grid(row=0, column=0, sticky="ew", padx=(0, 5))
        ctk.CTkButton(
            capture_actions, text="Start session", height=45, corner_radius=13,
            fg_color="#382d49", hover_color="#4b3b60",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=lambda: self._begin_capture(int(self.session_size_var.get())),
        ).grid(row=0, column=1, sticky="ew", padx=(5, 0))
        ctk.CTkLabel(
            controls, text="LATEST CAPTURE", text_color=MUTED, font=ctk.CTkFont(size=9, weight="bold")
        ).grid(row=18, column=0, sticky="w", padx=18, pady=(7, 4))
        self.session_preview_label = ctk.CTkLabel(
            controls, text="Your latest photo will appear here", text_color=MUTED, height=95,
        )
        self.session_preview_label.grid(row=19, column=0, sticky="ew", padx=18, pady=(0, 7))
        ctk.CTkButton(
            controls, text="↺  Retake last photo", height=35, corner_radius=10,
            fg_color="transparent", border_width=1, border_color="#554b63",
            hover_color="#302b3a", command=self._retake_last,
        ).grid(row=20, column=0, sticky="ew", padx=18, pady=(4, 16))

    def _control_label(self, parent: ctk.CTkFrame, text: str, row: int) -> None:
        ctk.CTkLabel(
            parent, text=text, text_color=MUTED, font=ctk.CTkFont(size=10, weight="bold")
        ).grid(row=row, column=0, sticky="w", padx=18, pady=(0, 4))

    def _build_gallery_page(self, parent: ctk.CTkFrame) -> None:
        self._page_heading(parent, "Your gallery.", "Every captured moment, ready to revisit or share.")
        toolbar = ctk.CTkFrame(parent, fg_color="transparent")
        toolbar.grid(row=1, column=0, sticky="ew", padx=30, pady=(0, 14))
        toolbar.grid_columnconfigure(0, weight=1)
        self.gallery_search_entry = ctk.CTkEntry(
            toolbar, placeholder_text="Search by date (YYYY-MM-DD)", width=250,
            fg_color=PANEL, border_color="#363141",
        )
        self.gallery_search_entry.pack(side="left")
        ctk.CTkButton(
            toolbar, text="Search", width=90, command=self._search_gallery,
            fg_color="#7353a5", hover_color="#8563b9",
        ).pack(side="left", padx=8)
        ctk.CTkButton(
            toolbar, text="Clear", width=75, command=lambda: self._search_gallery(clear=True),
            fg_color=PANEL_LIGHT, hover_color="#353142",
        ).pack(side="left")
        self.gallery_list = ctk.CTkScrollableFrame(
            parent, fg_color="transparent", corner_radius=0,
        )
        self.gallery_list.grid(row=2, column=0, sticky="nsew", padx=24, pady=(0, 25))
        parent.grid_rowconfigure(2, weight=1)
        self._populate_gallery()

    def _populate_gallery(self) -> None:
        if not hasattr(self, "gallery_list") or not self.gallery_list.winfo_exists():
            return
        for child in self.gallery_list.winfo_children():
            child.destroy()
        photos = self.db.list_photos(self._gallery_search or None)
        if not photos:
            ctk.CTkLabel(
                self.gallery_list, text="No photos found. Your next favorite might be one click away.",
                text_color=MUTED, font=ctk.CTkFont(size=14),
            ).pack(pady=60)
            return
        for column in range(3):
            self.gallery_list.grid_columnconfigure(column, weight=1)
        for index, photo in enumerate(photos):
            self._photo_card(self.gallery_list, photo, index // 3, index % 3)

    def _photo_card(self, parent: ctk.CTkFrame, photo: dict, row: int, column: int) -> None:
        card = ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=16)
        card.grid(row=row, column=column, sticky="nsew", padx=7, pady=7)
        card.grid_columnconfigure(0, weight=1)
        path = Path(photo["path"])
        thumbnail = None
        if path.exists():
            try:
                thumbnail = Image.open(path).convert("RGB")
                thumbnail.thumbnail((340, 220), Image.Resampling.LANCZOS)
            except OSError:
                thumbnail = None
        if thumbnail is None:
            ctk.CTkLabel(card, text="Image unavailable", height=180, text_color=MUTED).grid(
                row=0, column=0, sticky="ew", padx=10, pady=10
            )
        else:
            thumb = ctk.CTkImage(light_image=thumbnail, dark_image=thumbnail, size=thumbnail.size)
            image_label = ctk.CTkLabel(card, image=thumb, text="")
            image_label.image = thumb
            image_label.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 4))
            image_label.bind("<Button-1>", lambda _event, pid=photo["id"]: self._preview_photo(pid))
        ctk.CTkLabel(
            card, text=photo["captured_at"][:16].replace("T", "  "),
            text_color="#eeeaf5", font=ctk.CTkFont(size=11, weight="bold"),
        ).grid(row=1, column=0, sticky="w", padx=13, pady=(6, 0))
        ctk.CTkLabel(
            card, text=f"{photo['filter_name']}  ·  {photo['width']} × {photo['height']}",
            text_color=MUTED, font=ctk.CTkFont(size=10),
        ).grid(row=2, column=0, sticky="w", padx=13, pady=(2, 8))
        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.grid(row=3, column=0, sticky="ew", padx=9, pady=(0, 10))
        for action_column in range(4):
            actions.grid_columnconfigure(action_column, weight=1)
        ctk.CTkButton(
            actions, text="Edited", height=30, fg_color="#40334f", hover_color="#55436b",
            command=lambda p=path: self._export_file(p),
        ).grid(row=0, column=0, sticky="ew", padx=(0, 3))
        ctk.CTkButton(
            actions, text="Original", height=30, fg_color="#40334f", hover_color="#55436b",
            command=lambda p=photo.get("original_path"): self._export_original(p),
        ).grid(row=0, column=1, sticky="ew", padx=3)
        ctk.CTkButton(
            actions, text="Retake", height=30, fg_color="#40334f", hover_color="#55436b",
            command=lambda pid=photo["id"]: self._retake_photo(pid),
        ).grid(row=0, column=2, sticky="ew", padx=3)
        ctk.CTkButton(
            actions, text="Delete", height=30, fg_color="#472d3a", hover_color="#663548",
            command=lambda pid=photo["id"]: self._delete_photo(pid),
        ).grid(row=0, column=3, sticky="ew", padx=(3, 0))

    def _build_strips_page(self, parent: ctk.CTkFrame) -> None:
        self._page_heading(parent, "Make it a strip.", "Pick your favorites and create a keepsake worth printing.")
        self._strip_preview = None
        self._generated_photo_ids = []
        if hasattr(self, "_generated_strip_layout"):
            del self._generated_strip_layout
        self._strip_options = {}
        body = ctk.CTkFrame(parent, fg_color="transparent")
        body.grid(row=1, column=0, sticky="nsew", padx=30, pady=(0, 25))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=0, minsize=325)
        picker = self._card(body, row=0, column=0, sticky="nsew", padx=(0, 18))
        picker.grid_rowconfigure(1, weight=1)
        picker.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(picker, text="SELECT PHOTOS", text_color="#f2eefb", font=ctk.CTkFont(size=12, weight="bold")).grid(
            row=0, column=0, sticky="w", padx=18, pady=(17, 7)
        )
        self.strip_picker = ctk.CTkScrollableFrame(picker, fg_color="transparent")
        self.strip_picker.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 14))
        self._populate_strip_picker()
        options = ctk.CTkScrollableFrame(body, width=325, fg_color=PANEL, corner_radius=18)
        options.grid(row=0, column=1, sticky="nsew")
        options.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(options, text="LAYOUT & FINISH", text_color="#f2eefb", font=ctk.CTkFont(size=12, weight="bold")).grid(
            row=0, column=0, sticky="w", padx=18, pady=(17, 12)
        )
        self._strip_option_menu(
            options, "Layout",
            ["2-photo vertical", "3-photo vertical", "4-photo vertical", "4-photo grid",
             "6-photo vertical", "6-photo collage"],
            "4-photo vertical", 1,
        )
        self._strip_option_menu(options, "Template", list(TEMPLATES), "Purple Modern", 3)
        ctk.CTkLabel(options, text="Border width", text_color=MUTED, font=ctk.CTkFont(size=10, weight="bold")).grid(
            row=5, column=0, sticky="w", padx=18, pady=(9, 3)
        )
        border = ctk.CTkSlider(options, from_=0, to=24, number_of_steps=24, button_color=PURPLE, progress_color=PURPLE)
        border.set(6)
        border.grid(row=6, column=0, sticky="ew", padx=18, pady=(0, 8))
        self._strip_options["border"] = border
        ctk.CTkLabel(options, text="Photo spacing", text_color=MUTED, font=ctk.CTkFont(size=10, weight="bold")).grid(
            row=7, column=0, sticky="w", padx=18, pady=(5, 3)
        )
        spacing = ctk.CTkSlider(options, from_=0, to=40, number_of_steps=40, button_color=PINK, progress_color=PINK)
        spacing.set(12)
        spacing.grid(row=8, column=0, sticky="ew", padx=18, pady=(0, 8))
        self._strip_options["spacing"] = spacing
        self._strip_option_menu(
            options, "Background", ["Template default", "Midnight", "Lavender", "Rose", "Cream"],
            "Template default", 9,
        )
        caption_label = ctk.CTkLabel(options, text="Caption", text_color=MUTED, font=ctk.CTkFont(size=10, weight="bold"))
        caption_label.grid(row=11, column=0, sticky="w", padx=18, pady=(9, 3))
        self._strip_options["caption"] = ctk.CTkEntry(options, placeholder_text="A little note (optional)", fg_color=PANEL_LIGHT, border_color="#40394d")
        self._strip_options["caption"].grid(row=12, column=0, sticky="ew", padx=18)
        ctk.CTkCheckBox(options, text="Add date + time", variable=self._strip_date_var, checkbox_width=18, checkbox_height=18).grid(
            row=13, column=0, sticky="w", padx=18, pady=(9, 4)
        )
        ctk.CTkCheckBox(
            options, text="Decorative accents", variable=self._strip_decorations_var,
            checkbox_width=18, checkbox_height=18,
        ).grid(row=14, column=0, sticky="w", padx=18, pady=(5, 4))
        self._strip_option_menu(options, "Export format", ["PNG", "JPG"], "PNG", 15)
        self.strip_generate_button = ctk.CTkButton(
            options, text="Generate photo strip  →", height=43, corner_radius=12,
            fg_color="#8b5cf6", hover_color="#7444d0", font=ctk.CTkFont(size=12, weight="bold"),
            command=self._generate_strip,
        )
        self.strip_generate_button.grid(row=17, column=0, sticky="ew", padx=18, pady=(15, 8))
        self.strip_preview_label = ctk.CTkLabel(options, text="Your preview will appear here", text_color=MUTED, height=150)
        self.strip_preview_label.grid(row=18, column=0, sticky="ew", padx=18, pady=(0, 6))
        self.strip_save_button = ctk.CTkButton(
            options, text="Save strip", height=34, fg_color="#3c344a", hover_color="#514461",
            command=self._save_strip, state="disabled",
        )
        self.strip_save_button.grid(row=19, column=0, sticky="ew", padx=18, pady=(0, 15))
        self._load_saved_strips(options, 20)

    def _strip_option_menu(
        self, parent: ctk.CTkFrame, label: str, values: list[str], default: str, row: int
    ) -> None:
        ctk.CTkLabel(parent, text=label, text_color=MUTED, font=ctk.CTkFont(size=10, weight="bold")).grid(
            row=row, column=0, sticky="w", padx=18, pady=(4, 3)
        )
        variable = ctk.StringVar(value=default)
        self._strip_options[label.lower()] = variable
        ctk.CTkOptionMenu(
            parent, values=values, variable=variable, height=32, fg_color=PANEL_LIGHT,
            button_color="#604c80",
        ).grid(row=row + 1, column=0, sticky="ew", padx=18, pady=(0, 3))

    def _populate_strip_picker(self) -> None:
        for child in self.strip_picker.winfo_children():
            child.destroy()
        photos = self.db.list_photos()
        self._strip_photo_refs: list[tuple[int, ctk.BooleanVar]] = []
        if not photos:
            ctk.CTkLabel(self.strip_picker, text="Capture a few photos to start creating.", text_color=MUTED).pack(pady=35)
            return
        for photo in photos:
            row = ctk.CTkFrame(self.strip_picker, fg_color=PANEL_LIGHT, corner_radius=10)
            row.pack(fill="x", padx=5, pady=4)
            selected = ctk.BooleanVar(value=photo["id"] in self._strip_selected)
            self._strip_photo_refs.append((photo["id"], selected))
            path = Path(photo["path"])
            if path.exists():
                try:
                    image = Image.open(path).convert("RGB")
                    image.thumbnail((82, 58), Image.Resampling.LANCZOS)
                    thumb = ctk.CTkImage(light_image=image, dark_image=image, size=image.size)
                    thumb_label = ctk.CTkLabel(row, image=thumb, text="")
                    thumb_label.image = thumb
                    thumb_label.pack(side="left", padx=7, pady=6)
                except OSError:
                    ctk.CTkLabel(
                        row, text="Image unavailable", text_color=MUTED,
                        font=ctk.CTkFont(size=10),
                    ).pack(side="left", padx=8)
            ctk.CTkCheckBox(
                row, text=f"{photo['captured_at'][:16].replace('T', '  ')}  ·  {photo['filter_name']}",
                variable=selected, checkbox_width=18, checkbox_height=18, font=ctk.CTkFont(size=10),
                command=lambda pid=photo["id"], var=selected: self._set_strip_selection(pid, var.get()),
            ).pack(side="left", padx=5, pady=8)

    def _set_strip_selection(self, photo_id: int, selected: bool) -> None:
        if selected:
            self._strip_selected.add(photo_id)
        else:
            self._strip_selected.discard(photo_id)

    def _load_saved_strips(self, parent: ctk.CTkFrame, row: int) -> None:
        ctk.CTkLabel(parent, text="SAVED STRIPS", text_color=MUTED, font=ctk.CTkFont(size=9, weight="bold")).grid(
            row=row, column=0, sticky="w", padx=18, pady=(11, 4)
        )
        strips = self.db.list_strips()[:3]
        if not strips:
            ctk.CTkLabel(parent, text="No saved strips yet", text_color="#d0cadb", font=ctk.CTkFont(size=9)).grid(
                row=row + 1, column=0, sticky="w", padx=18, pady=(0, 10)
            )
        for offset, strip in enumerate(strips, 1):
            entry = ctk.CTkFrame(parent, fg_color="transparent")
            entry.grid(row=row + offset, column=0, sticky="ew", padx=18, pady=2)
            ctk.CTkLabel(
                entry, text=Path(strip["path"]).name, text_color="#d0cadb",
                font=ctk.CTkFont(size=9), anchor="w",
            ).pack(side="left", fill="x", expand=True)
            ctk.CTkButton(
                entry, text="Open", width=52, height=25, fg_color="#40334f",
                hover_color="#55436b", command=lambda p=Path(strip["path"]): self._preview_file(p),
            ).pack(side="right")

    def _build_settings_page(self, parent: ctk.CTkFrame) -> None:
        self._page_heading(parent, "Make it yours.", "Your camera, your defaults, your happy place.")
        panel = self._card(parent, row=1, column=0, sticky="nw", padx=30, pady=(0, 25))
        panel.configure(width=700)
        panel.grid_columnconfigure(1, weight=1)
        settings_items = [
            ("Camera device", "camera_index", [str(i) for i in range(5)]),
            ("Default countdown", "countdown", ["3", "5", "10"]),
            ("Default filter", "default_filter", list(FILTERS)),
            ("Photo resolution", "photo_resolution", ["640x480", "1280x720", "1920x1080"]),
            ("Appearance", "theme", ["dark", "light", "system"]),
        ]
        self._setting_vars: dict[str, ctk.StringVar] = {}
        for row, (label, key, values) in enumerate(settings_items):
            ctk.CTkLabel(panel, text=label, text_color="#eae6f2", font=ctk.CTkFont(size=12, weight="bold")).grid(
                row=row, column=0, sticky="w", padx=22, pady=12
            )
            variable = ctk.StringVar(value=self.settings.get(key, DEFAULT_SETTINGS.get(key, values[0])))
            self._setting_vars[key] = variable
            ctk.CTkOptionMenu(
                panel, values=values, variable=variable, width=230, fg_color=PANEL_LIGHT,
                button_color="#604c80",
            ).grid(row=row, column=1, sticky="e", padx=22, pady=10)
        row = len(settings_items)
        ctk.CTkLabel(panel, text="Save location", text_color="#eae6f2", font=ctk.CTkFont(size=12, weight="bold")).grid(
            row=row, column=0, sticky="w", padx=22, pady=12
        )
        self._setting_save_path = ctk.StringVar(value=self.settings["save_location"])
        path_box = ctk.CTkFrame(panel, fg_color="transparent")
        path_box.grid(row=row, column=1, sticky="ew", padx=22, pady=10)
        path_box.grid_columnconfigure(0, weight=1)
        ctk.CTkEntry(path_box, textvariable=self._setting_save_path, fg_color=PANEL_LIGHT).grid(row=0, column=0, sticky="ew", padx=(0, 7))
        ctk.CTkButton(path_box, text="Browse", width=75, command=self._browse_save_location, fg_color="#40334f").grid(row=0, column=1)
        ctk.CTkButton(
            panel, text="Save preferences", width=180, height=40, fg_color="#8b5cf6",
            hover_color="#7444d0", command=self._save_settings,
        ).grid(row=row + 1, column=1, sticky="e", padx=22, pady=(14, 22))
        ctk.CTkLabel(
            panel, text=f"Database: {DB_PATH}", text_color="#817b8e",
            font=ctk.CTkFont(size=9),
        ).grid(row=row + 2, column=0, columnspan=2, sticky="w", padx=22, pady=(0, 18))

    def _start_camera(self) -> None:
        width, height = self._resolution()
        if self.camera.start(int(self.camera_var.get()), width, height):
            self.status_var.set(f"Camera {self.camera.index} · Live")
        else:
            self.status_var.set(self.camera.error or "Camera unavailable")
            if self.preview_widget and self.preview_widget.winfo_exists():
                self.preview_widget.configure(text="Camera unavailable\nCheck your device and permissions.")

    def _change_camera(self, value: str) -> None:
        self.settings["camera_index"] = value
        try:
            self.db.set_setting("camera_index", value)
        except sqlite3.Error as exc:
            messagebox.showerror("Could not save camera setting", str(exc), parent=self.root)
        self._start_camera()

    def _change_resolution(self, _value: str) -> None:
        self.settings["photo_resolution"] = self.resolution_var.get()
        try:
            self.db.set_setting("photo_resolution", self.resolution_var.get())
        except sqlite3.Error as exc:
            messagebox.showerror("Could not save resolution setting", str(exc), parent=self.root)
        self._start_camera()

    def _resolution(self) -> tuple[int, int]:
        try:
            width, height = self.resolution_var.get().split("x", 1)
            return int(width), int(height)
        except (ValueError, AttributeError):
            return 1280, 720

    def _filter_changed(self, value: str) -> None:
        self.settings["default_filter"] = value
        self.active_filters = [] if value.strip().lower() == "original" else [value]
        for name, variable in self.filter_stack_vars.items():
            variable.set(value == name)
        try:
            self.db.set_setting("default_filter", value)
        except sqlite3.Error as exc:
            messagebox.showerror("Could not save filter setting", str(exc), parent=self.root)
        if hasattr(self, "capture_filter_label") and self.capture_filter_label.winfo_exists():
            self.capture_filter_label.configure(text=value.upper())

    def _countdown_changed(self, value: str) -> None:
        self.countdown_var.set(value.split()[0])

    def _toggle_face_effects(self) -> None:
        self._face_load_token += 1
        token = self._face_load_token
        if not self.face_var.get():
            effects, self.face_effects = self.face_effects, None
            if effects:
                self.image_executor.submit(effects.close)
            return
        self.status_var.set("Loading face tracking…")
        future = self.image_executor.submit(FaceEffects)

        def loaded(completed: Future) -> None:
            try:
                self.root.after(0, lambda: self._face_effects_loaded(token, completed))
            except TclError:
                if not completed.cancelled() and completed.exception() is None:
                    completed.result().close()

        future.add_done_callback(loaded)

    def _face_effects_loaded(self, token: int, future: Future) -> None:
        try:
            effects = future.result()
            error = None
        except (RuntimeError, ValueError, OSError) as exc:
            effects = None
            error = str(exc)
        if token != self._face_load_token or not self.face_var.get():
            if effects:
                self.image_executor.submit(effects.close)
            return
        self.face_effects = effects
        self.face_effects_error = error
        if error:
            self.face_var.set(False)
            self.status_var.set("Face effects unavailable")
            messagebox.showwarning("Face effects unavailable", error, parent=self.root)
        else:
            self.status_var.set("Face tracking ready")

    def _process_frame(
        self,
        frame: np.ndarray,
        mirror: bool,
        filters: list[str],
        brightness: float,
        contrast: float,
        intensity: float,
        face_effects: FaceEffects | None,
        effect_names: set[str],
        custom_sticker_path: str | None,
    ) -> tuple[Image.Image, Image.Image, int]:
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        original = Image.fromarray(rgb)
        source = ImageOps.mirror(original) if mirror else original
        edited = process_photo(source, filters, brightness, contrast, intensity)
        face_count = 0
        if face_effects:
            processed, face_count = face_effects.apply(
                np.asarray(edited), effect_names, custom_sticker_path
            )
            edited = Image.fromarray(processed)
        return original, edited, face_count

    def _render_preview(
        self,
        frame: np.ndarray,
        mirror: bool,
        filters: list[str],
        brightness: float,
        contrast: float,
        intensity: float,
        face_effects: FaceEffects | None,
        effect_names: set[str],
        custom_sticker_path: str | None,
    ) -> tuple[Image.Image, int]:
        _, edited, face_count = self._process_frame(
            frame, mirror, filters, brightness, contrast, intensity,
            face_effects, effect_names, custom_sticker_path,
        )
        return ImageOps.contain(edited, (930, 660), Image.Resampling.LANCZOS), face_count

    def _update_preview(self) -> None:
        self._preview_job = None
        if self.root.winfo_exists():
            if self._preview_future and self._preview_future.done():
                future, self._preview_future = self._preview_future, None
                try:
                    image, face_count = future.result()
                except (OSError, ValueError, RuntimeError, cv2.error) as exc:
                    self.status_var.set(f"Preview error · {exc}")
                else:
                    if self.preview_widget and self.preview_widget.winfo_exists():
                        self.preview_image = ctk.CTkImage(light_image=image, dark_image=image, size=image.size)
                        self.preview_widget.configure(image=self.preview_image, text="")
                    if self.face_effects:
                        self.status_var.set(
                            f"Camera {self.camera.index} · {face_count} face{'s' if face_count != 1 else ''}"
                        )
            if (
                self._preview_future is None
                and self._capture_future is None
                and self.preview_widget
                and self.preview_widget.winfo_exists()
            ):
                frame = self.camera.get_frame()
                if frame is not None:
                    self._preview_future = self.image_executor.submit(
                        self._render_preview,
                        frame,
                        self.mirror_var.get(),
                        list(self.active_filters),
                        float(self.brightness_var.get()),
                        float(self.contrast_var.get()),
                        float(self.filter_intensity_var.get()),
                        self.face_effects,
                        self._selected_face_effects(),
                        self.custom_sticker_path if self.custom_sticker_enabled_var.get() else None,
                    )
                elif self.camera.error:
                    self.status_var.set(self.camera.error)
            self._preview_job = self.root.after(33, self._update_preview)

    def _begin_capture(self, photo_count: int = 1) -> None:
        if self._sequence_remaining > 0:
            return
        if not self.camera.is_open:
            messagebox.showerror("Camera unavailable", self.camera.error or "Connect a camera before taking photos.", parent=self.root)
            return
        if self.face_var.get() and self.face_effects is None:
            messagebox.showinfo("Face tracking is loading", "Wait for AI face effects to finish loading, then capture.", parent=self.root)
            return
        if photo_count not in (1, 2, 4, 6):
            messagebox.showerror("Invalid session", "Choose a 1-, 2-, 4-, or 6-photo session.", parent=self.root)
            return
        if self.camera.get_frame() is None:
            messagebox.showerror("Camera is warming up", "Wait for the camera preview before capturing.", parent=self.root)
            return
        if self._countdown_job:
            self.root.after_cancel(self._countdown_job)
            self._countdown_job = None
        self._sequence_remaining = photo_count
        self._session_target_count = photo_count
        self._sequence_id = uuid.uuid4().hex if photo_count > 1 else None
        self._recent_sequence_ids = []
        self._run_countdown(int(self.countdown_var.get()))

    def _run_countdown(self, seconds: int) -> None:
        if seconds <= 0:
            self._countdown_job = None
            self.timer_var.set("✦")
            self._countdown_job = self.root.after(250, self._capture_current_frame)
            return
        self.timer_var.set(str(seconds))
        self._countdown_job = self.root.after(1000, lambda: self._run_countdown(seconds - 1))

    def _capture_current_frame(self) -> None:
        self._countdown_job = None
        self.timer_var.set("")
        if self.flash_overlay and self.flash_overlay.winfo_exists():
            self.flash_overlay.place(relx=0, rely=0, relwidth=1, relheight=1)
            self._flash_job = self.root.after(100, self._hide_capture_flash)
        frame = self.camera.get_frame()
        if frame is None:
            self._retake_target_id = None
            self._sequence_remaining = 0
            self.status_var.set(self.camera.error or "Camera disconnected")
            messagebox.showerror("Capture failed", "No camera frame is available.", parent=self.root)
            return
        if self._capture_future and not self._capture_future.done():
            return
        self.status_var.set("Processing and saving photo…")
        filters = list(self.active_filters)
        self._capture_future = self.image_executor.submit(
            self._save_capture_frame,
            frame,
            self.mirror_var.get(),
            filters,
            float(self.brightness_var.get()),
            float(self.contrast_var.get()),
            float(self.filter_intensity_var.get()),
            self.face_effects,
            self._selected_face_effects(),
            self.custom_sticker_path if self.custom_sticker_enabled_var.get() else None,
            self._sequence_id,
            self.storage,
        )
        self._capture_future.add_done_callback(self._capture_future_finished)

    def _hide_capture_flash(self) -> None:
        self._flash_job = None
        if self.flash_overlay and self.flash_overlay.winfo_exists():
            self.flash_overlay.place_forget()

    def _save_capture_frame(
        self,
        frame: np.ndarray,
        mirror: bool,
        filters: list[str],
        brightness: float,
        contrast: float,
        intensity: float,
        face_effects: FaceEffects | None,
        effect_names: set[str],
        custom_sticker_path: str | None,
        sequence_id: str | None,
        storage: Path,
    ) -> tuple[int, Image.Image]:
        original, edited, _ = self._process_frame(
            frame, mirror, filters, brightness, contrast, intensity,
            face_effects, effect_names, custom_sticker_path,
        )
        filter_label = " + ".join(filters) if filters else "Original"
        original_path: Path | None = None
        edited_path: Path | None = None
        try:
            original_path, edited_path = save_photo_pair(
                original, edited, storage / "photos", filter_label
            )
            photo_id = self.db.add_photo(
                edited_path,
                edited.width,
                edited.height,
                filter_label,
                sequence_id,
                original_path=original_path,
            )
            return photo_id, edited
        except (OSError, sqlite3.Error):
            if edited_path:
                edited_path.unlink(missing_ok=True)
            if original_path:
                original_path.unlink(missing_ok=True)
            raise

    def _capture_future_finished(self, future: Future) -> None:
        try:
            self.root.after(0, lambda: self._capture_finished(future))
        except TclError:
            return

    def _capture_finished(self, future: Future) -> None:
        self._capture_future = None
        try:
            photo_id, image = future.result()
        except (OSError, sqlite3.Error, ValueError, RuntimeError, cv2.error) as exc:
            self._retake_target_id = None
            self._sequence_remaining = 0
            self.status_var.set("Photo capture failed")
            messagebox.showerror("Could not save photo", str(exc), parent=self.root)
            return
        self._recent_sequence_ids.append(photo_id)
        self._update_session_preview(image)
        if self._retake_target_id is not None:
            try:
                replaced = self.db.delete_photo(self._retake_target_id)
            except sqlite3.Error as exc:
                messagebox.showerror("Photo saved, retake cleanup failed", str(exc), parent=self.root)
                replaced = None
            target_id, self._retake_target_id = self._retake_target_id, None
            if replaced:
                for old_path in (replaced["path"], replaced.get("original_path")):
                    if old_path:
                        try:
                            Path(old_path).unlink(missing_ok=True)
                        except OSError as exc:
                            messagebox.showerror("Retake saved, cleanup failed", str(exc), parent=self.root)
                if target_id in self._recent_sequence_ids:
                    self._recent_sequence_ids.remove(target_id)
        self.count_var.set(str(len(self.db.list_photos())))
        self._sequence_remaining -= 1
        if self._sequence_remaining:
            self.root.after(700, lambda: self._run_countdown(int(self.countdown_var.get())))
        else:
            self.status_var.set("Photo saved · Ready for another")
            if self._session_target_count > 1 and len(self._recent_sequence_ids) >= self._session_target_count:
                self._create_session_strip(self._recent_sequence_ids[:self._session_target_count])
            if self.page == "Gallery":
                self._populate_gallery()
            elif self.page == "Photo strips":
                self._populate_strip_picker()

    def _update_session_preview(self, image: Image.Image) -> None:
        if not hasattr(self, "session_preview_label") or not self.session_preview_label.winfo_exists():
            return
        thumbnail = image.copy()
        thumbnail.thumbnail((220, 100), Image.Resampling.LANCZOS)
        reference = ctk.CTkImage(light_image=thumbnail, dark_image=thumbnail, size=thumbnail.size)
        self.session_preview_label.configure(image=reference, text="")
        self.session_preview_label.image = reference

    def _create_session_strip(self, photo_ids: list[int]) -> None:
        records = [self.db.get_photo(photo_id) for photo_id in photo_ids]
        photo_paths = [Path(record["path"]) for record in records if record]
        if len(photo_paths) != len(photo_ids):
            self.status_var.set("Session saved; strip could not load every photo")
            return
        count = len(photo_paths)
        self.status_var.set("Creating your session strip…")

        def create() -> None:
            try:
                images = []
                for path in photo_paths:
                    with Image.open(path) as source:
                        images.append(source.convert("RGB"))
                strip = create_strip(images, layout=count, orientation="vertical", template="Cute Pastel")
                path = save_strip(strip, self.storage / "strips", "PNG")
                self.db.add_strip(path, f"{count}-vertical", photo_ids)
                error = None
            except (OSError, sqlite3.Error, ValueError) as exc:
                path = None
                error = str(exc)
            try:
                self.root.after(0, lambda: self._session_strip_finished(path, error))
            except TclError:
                return

        threading.Thread(target=create, name="photo-booth-session-strip", daemon=True).start()

    def _session_strip_finished(self, path: Path | None, error: str | None) -> None:
        if error:
            self.status_var.set("Photos saved; strip creation failed")
            messagebox.showerror("Could not create session strip", error, parent=self.root)
        elif path:
            self.status_var.set("Session complete · Photo strip saved")
            if self.page == "Photo strips":
                self.show_page("My Photo Strips")

    def _retake_last(self) -> None:
        if not self._recent_sequence_ids:
            messagebox.showinfo("Nothing to retake", "Capture a photo first, then you can retake the last one.", parent=self.root)
            return
        if self._sequence_remaining:
            return
        photo_id = self._recent_sequence_ids[-1]
        self._retake_target_id = photo_id
        if self._sequence_id:
            self._sequence_remaining = 1
            self._run_countdown(int(self.countdown_var.get()))
        else:
            self._begin_capture(1)

    def _retake_photo(self, photo_id: int) -> None:
        if not self.camera.is_open:
            messagebox.showerror("Camera unavailable", self.camera.error or "Connect a camera before retaking a photo.", parent=self.root)
            return
        if not messagebox.askyesno(
            "Retake photo",
            "Capture a replacement? The existing photo will remain until the new one is saved.",
            parent=self.root,
        ):
            return
        self._retake_target_id = photo_id
        self.show_page("Capture")
        self._begin_capture(1)

    def _search_gallery(self, clear: bool = False) -> None:
        value = "" if clear else self.gallery_search_entry.get().strip()
        if value:
            try:
                date.fromisoformat(value)
            except ValueError:
                messagebox.showwarning("Check the date", "Use the date format YYYY-MM-DD.", parent=self.root)
                return
        self._gallery_search = value
        if clear:
            self.gallery_search_entry.delete(0, "end")
        self._populate_gallery()

    def _delete_photo(self, photo_id: int) -> None:
        if not messagebox.askyesno("Delete photo", "Permanently delete this photo?", parent=self.root):
            return
        photo = self.db.delete_photo(photo_id)
        if not photo:
            return
        try:
            Path(photo["path"]).unlink(missing_ok=True)
            if photo.get("original_path"):
                Path(photo["original_path"]).unlink(missing_ok=True)
        except OSError as exc:
            messagebox.showerror("Could not delete photo file", str(exc), parent=self.root)
        self.count_var.set(str(len(self.db.list_photos())))
        self._populate_gallery()
        if hasattr(self, "strip_picker") and self.strip_picker.winfo_exists():
            self._strip_selected.discard(photo_id)
            self._populate_strip_picker()

    def _preview_photo(self, photo_id: int) -> None:
        photo = self.db.get_photo(photo_id)
        if not photo:
            messagebox.showerror("Photo unavailable", "The photo record could not be found.", parent=self.root)
            return
        window = ctk.CTkToplevel(self.root)
        window.title("Photo preview")
        window.geometry("900x740")
        window.grid_rowconfigure(1, weight=1)
        window.grid_columnconfigure(0, weight=1)
        preview = ctk.CTkLabel(window, text="", fg_color="#0b0a10")
        preview.grid(row=1, column=0, sticky="nsew", padx=20, pady=15)
        reference: ctk.CTkImage | None = None

        def display(path: str) -> None:
            nonlocal reference
            try:
                image = Image.open(path).convert("RGB")
            except OSError as exc:
                messagebox.showerror("Could not open photo", str(exc), parent=window)
                return
            image.thumbnail((840, 620), Image.Resampling.LANCZOS)
            reference = ctk.CTkImage(light_image=image, dark_image=image, size=image.size)
            preview.configure(image=reference)
            preview.image = reference

        toolbar = ctk.CTkFrame(window, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 0))
        ctk.CTkButton(
            toolbar, text="Edited", width=100, fg_color="#604c80",
            command=lambda: display(photo["path"]),
        ).pack(side="left", padx=(0, 8))
        original_path = photo.get("original_path")
        original_button = ctk.CTkButton(
            toolbar, text="Original", width=100, fg_color="#40334f",
            command=lambda: display(original_path) if original_path else None,
        )
        original_button.pack(side="left")
        if not original_path or not Path(original_path).exists():
            original_button.configure(state="disabled")
        display(photo["path"])

    def _preview_file(self, path: Path) -> None:
        if not path.exists():
            messagebox.showerror("Photo unavailable", "The image file could not be found.", parent=self.root)
            return
        try:
            image = Image.open(path).convert("RGB")
        except OSError as exc:
            messagebox.showerror("Could not open photo", str(exc), parent=self.root)
            return
        window = ctk.CTkToplevel(self.root)
        window.title(path.name)
        window.geometry("900x700")
        image.thumbnail((860, 610), Image.Resampling.LANCZOS)
        reference = ctk.CTkImage(light_image=image, dark_image=image, size=image.size)
        label = ctk.CTkLabel(window, image=reference, text="")
        label.image = reference
        label.pack(expand=True, padx=20, pady=20)

    def _export_file(self, path: Path) -> None:
        if not path.exists():
            messagebox.showerror("Export failed", "The image file could not be found.", parent=self.root)
            return
        destination = filedialog.asksaveasfilename(
            parent=self.root, initialfile=path.name, defaultextension=".jpg",
            filetypes=[("JPEG image", "*.jpg;*.jpeg"), ("PNG image", "*.png"), ("All files", "*.*")],
        )
        if destination:
            try:
                output_path = Path(destination)
                suffix = output_path.suffix.lower()
                if suffix not in (".jpg", ".jpeg", ".png"):
                    raise ValueError("Choose a .jpg, .jpeg, or .png export filename.")
                with Image.open(path) as source:
                    image = source.convert("RGB")
                if suffix == ".png":
                    image.save(output_path, format="PNG")
                else:
                    image.save(output_path, format="JPEG", quality=94, optimize=True)
            except (OSError, ValueError) as exc:
                messagebox.showerror("Export failed", str(exc), parent=self.root)

    def _export_original(self, path: str | None) -> None:
        if not path or not Path(path).exists():
            messagebox.showinfo(
                "Original unavailable",
                "This older photo does not have a separately saved original.",
                parent=self.root,
            )
            return
        self._export_file(Path(path))

    def _generate_strip(self) -> None:
        if self._strip_future and not self._strip_future.done():
            return
        selected_ids = [photo_id for photo_id, variable in self._strip_photo_refs if variable.get()]
        layouts = {
            "2-photo vertical": (2, "vertical"),
            "3-photo vertical": (3, "vertical"),
            "4-photo vertical": (4, "vertical"),
            "4-photo grid": (4, "grid"),
            "6-photo vertical": (6, "vertical"),
            "6-photo collage": (6, "collage"),
        }
        layout_name = self._strip_options["layout"].get()
        count, orientation = layouts[layout_name]
        if len(selected_ids) < count:
            messagebox.showwarning("Choose more photos", f"Select at least {count} photos for this layout.", parent=self.root)
            return
        photo_paths: list[Path] = []
        for photo_id in selected_ids[:count]:
            photo = self.db.get_photo(photo_id)
            if photo and Path(photo["path"]).exists():
                photo_paths.append(Path(photo["path"]))
        if len(photo_paths) != count:
            messagebox.showerror("Photo unavailable", "One or more selected image files could not be opened.", parent=self.root)
            return
        color_names = {
            "Template default": None,
            "Midnight": "#171522",
            "Lavender": "#c4b5fd",
            "Rose": "#fbcfe8",
            "Cream": "#fff7e6",
        }
        background = color_names[self._strip_options["background"].get()]
        template = self._strip_options["template"].get()
        caption = self._strip_options["caption"].get().strip()
        options = {
            "layout": count,
            "orientation": orientation,
            "background": background,
            "border": int(self._strip_options["border"].get()),
            "caption": caption,
            "include_date": self._strip_date_var.get(),
            "template": template,
            "spacing": int(self._strip_options["spacing"].get()),
            "decorations": self._strip_decorations_var.get(),
        }
        self.strip_generate_button.configure(state="disabled", text="Generating preview…")
        self.strip_preview_label.configure(text="Building your preview…", image=None)
        self._strip_future = self.image_executor.submit(
            self._compose_strip, photo_paths, options, selected_ids[:count]
        )
        self._strip_future.add_done_callback(self._strip_future_finished)

    @staticmethod
    def _compose_strip(
        photo_paths: list[Path], options: dict[str, Any], photo_ids: list[int]
    ) -> tuple[Image.Image, list[int], tuple[int, str, str]]:
        images: list[Image.Image] = []
        for path in photo_paths:
            with Image.open(path) as source:
                images.append(source.convert("RGB"))
        strip = create_strip(images, **options)
        return strip, photo_ids, (options["layout"], options["orientation"], options["template"])

    def _strip_future_finished(self, future: Future) -> None:
        try:
            self.root.after(0, lambda: self._strip_generation_finished(future))
        except TclError:
            return

    def _strip_generation_finished(self, future: Future) -> None:
        self._strip_future = None
        if hasattr(self, "strip_generate_button") and self.strip_generate_button.winfo_exists():
            self.strip_generate_button.configure(state="normal", text="Generate photo strip  →")
        try:
            strip, self._generated_photo_ids, self._generated_strip_layout = future.result()
        except (OSError, ValueError) as exc:
            if hasattr(self, "strip_preview_label") and self.strip_preview_label.winfo_exists():
                self.strip_preview_label.configure(text="Could not generate preview", image=None)
            messagebox.showerror("Could not create strip", str(exc), parent=self.root)
            return
        self._strip_preview = strip
        if not hasattr(self, "strip_preview_label") or not self.strip_preview_label.winfo_exists():
            return
        if hasattr(self, "strip_save_button") and self.strip_save_button.winfo_exists():
            self.strip_save_button.configure(state="normal")
        preview = strip.copy()
        preview.thumbnail((280, 155), Image.Resampling.LANCZOS)
        reference = ctk.CTkImage(light_image=preview, dark_image=preview, size=preview.size)
        self.strip_preview_label.configure(image=reference, text="")
        self.strip_preview_label.image = reference

    def _save_strip(self) -> None:
        if self._strip_preview is None or not hasattr(self, "_generated_strip_layout"):
            messagebox.showinfo("Create a preview first", "Generate a photo strip before saving it.", parent=self.root)
            return
        try:
            path = save_strip(
                self._strip_preview, self.storage / "strips", self._strip_options["export format"].get()
            )
            count, orientation, template = self._generated_strip_layout
            self.db.add_strip(path, f"{count}-{orientation}-{template}", self._generated_photo_ids)
            messagebox.showinfo("Strip saved", f"Your photo strip was saved to:\n{path}", parent=self.root)
        except (OSError, sqlite3.Error, ValueError) as exc:
            messagebox.showerror("Could not save strip", str(exc), parent=self.root)

    def _browse_save_location(self) -> None:
        selected = filedialog.askdirectory(parent=self.root, initialdir=self._setting_save_path.get())
        if selected:
            self._setting_save_path.set(selected)

    def _save_settings(self) -> None:
        location = self._setting_save_path.get().strip()
        if not location:
            messagebox.showwarning("Choose a save location", "The save location cannot be blank.", parent=self.root)
            return
        try:
            storage = ensure_directories(location)
        except OSError as exc:
            messagebox.showerror("Invalid save location", str(exc), parent=self.root)
            return
        new_values = {key: variable.get() for key, variable in self._setting_vars.items()}
        new_values["save_location"] = str(storage)
        try:
            self.db.set_settings(new_values)
        except sqlite3.Error as exc:
            messagebox.showerror("Could not save preferences", str(exc), parent=self.root)
            return
        self.settings.update(new_values)
        self.storage = storage
        self.camera_var.set(new_values["camera_index"])
        self.resolution_var.set(new_values["photo_resolution"])
        self.filter_var.set(new_values["default_filter"])
        self.active_filters = (
            [] if new_values["default_filter"].strip().lower() == "original"
            else [new_values["default_filter"]]
        )
        for name, variable in self.filter_stack_vars.items():
            variable.set(name == new_values["default_filter"])
        self.countdown_var.set(new_values["countdown"])
        ctk.set_appearance_mode(new_values["theme"])
        self._start_camera()
        messagebox.showinfo("Preferences saved", "Your settings have been saved.", parent=self.root)

    def close(self) -> None:
        self._face_load_token += 1
        if self._countdown_job:
            self.root.after_cancel(self._countdown_job)
            self._countdown_job = None
        if self._preview_job:
            self.root.after_cancel(self._preview_job)
            self._preview_job = None
        if self._flash_job:
            self.root.after_cancel(self._flash_job)
            self._flash_job = None
        self.camera.stop()
        if self.face_effects:
            self.image_executor.submit(self.face_effects.close)
            self.face_effects = None
        self.image_executor.shutdown(wait=False)
        self.root.destroy()
