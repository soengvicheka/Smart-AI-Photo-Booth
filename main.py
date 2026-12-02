from __future__ import annotations

import tkinter as tk
from tkinter import messagebox


def main() -> None:
    try:
        import customtkinter as ctk

        from config.app_config import APP_NAME
        from ui.dashboard import PhotoBoothApp
    except ImportError as exc:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(
            "Missing application dependency",
            f"{exc}\n\nInstall the project requirements with:\npython -m pip install -r requirements.txt",
        )
        root.destroy()
        raise

    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("dark-blue")
    root = ctk.CTk()
    root.title(APP_NAME)
    PhotoBoothApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
