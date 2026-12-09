"""Design tokens, typography, and ttk styling for PharmaCare Pro."""

from __future__ import annotations

from tkinter import ttk
import customtkinter as ctk


class Theme:
    """Color palette and typography tokens."""

    BG = "#F4F6F9"
    SURFACE = "#FFFFFF"
    SURFACE_ALT = "#F8FAFC"
    BORDER = "#E2E8F0"

    SIDEBAR_BG = "#0F172A"
    SIDEBAR_HOVER = "#1E293B"
    SIDEBAR_TEXT = "#CBD5E1"
    SIDEBAR_TEXT_ACTIVE = "#FFFFFF"

    PRIMARY = "#10B981"
    PRIMARY_HOVER = "#059669"
    PRIMARY_SOFT = "#ECFDF5"

    SECONDARY = "#2563EB"
    SECONDARY_HOVER = "#1D4ED8"
    SECONDARY_SOFT = "#EFF6FF"

    WARNING = "#D97706"
    WARNING_SOFT = "#FEF3C7"

    DANGER = "#DC2626"
    DANGER_HOVER = "#B91C1C"
    DANGER_SOFT = "#FEE2E2"

    TEXT = "#0F172A"
    TEXT_MUTED = "#64748B"

    FONT_FAMILY = "Segoe UI"


def configure_global_theme() -> None:
    """Apply CustomTkinter appearance and ttk.Treeview commercial styling."""
    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("green")

    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass

    style.configure(
        "Pharma.Treeview",
        background=Theme.SURFACE,
        foreground=Theme.TEXT,
        fieldbackground=Theme.SURFACE,
        borderwidth=0,
        rowheight=32,
        font=(Theme.FONT_FAMILY, 10),
    )
    style.map(
        "Pharma.Treeview",
        background=[("selected", "#D1FAE5")],
        foreground=[("selected", Theme.TEXT)],
    )
    style.configure(
        "Pharma.Treeview.Heading",
        background="#F1F5F9",
        foreground=Theme.TEXT,
        relief="flat",
        borderwidth=0,
        padding=(8, 8),
        font=(Theme.FONT_FAMILY, 10, "bold"),
    )
    style.map(
        "Pharma.Treeview.Heading",
        background=[("active", "#E2E8F0")],
    )
