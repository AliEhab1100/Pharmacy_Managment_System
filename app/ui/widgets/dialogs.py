"""Reusable dialogs and message helpers."""

from __future__ import annotations

from tkinter import messagebox
from typing import Any

import customtkinter as ctk

from app.ui.theme import Theme


def show_error(title: str, message: str) -> None:
    messagebox.showerror(title, message)


def show_info(title: str, message: str) -> None:
    messagebox.showinfo(title, message)


def ask_confirm(title: str, message: str) -> bool:
    return bool(messagebox.askyesno(title, message))


class ModalDialog(ctk.CTkToplevel):
    """Centered modal dialog window with consistent styling."""

    def __init__(self, master: Any, title: str, width: int = 520, height: int = 560) -> None:
        super().__init__(master)
        self.title(title)
        self.configure(fg_color=Theme.BG)
        self.resizable(True, True)
        self.transient(master.winfo_toplevel())
        self.grab_set()

        # Center over parent window
        self.update_idletasks()
        parent = master.winfo_toplevel()
        px = parent.winfo_rootx()
        py = parent.winfo_rooty()
        pw = parent.winfo_width() or 1200
        ph = parent.winfo_height() or 760
        x = max(20, px + (pw - width) // 2)
        y = max(20, py + (ph - height) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.minsize(min(width, 420), min(height, 360))
        self.bind("<Escape>", lambda _e: self.destroy())
