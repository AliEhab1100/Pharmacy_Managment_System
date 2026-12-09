"""KPI statistic card widget."""

from __future__ import annotations

from typing import Any

import customtkinter as ctk

from app.ui.theme import Theme


class StatCard(ctk.CTkFrame):
    """Clean dashboard KPI card with accent badge, value, and subtitle."""

    def __init__(
        self,
        master: Any,
        title: str,
        value: str = "0",
        subtitle: str = "",
        accent_color: str = Theme.PRIMARY,
        badge_text: str = "",
    ) -> None:
        super().__init__(
            master,
            fg_color=Theme.SURFACE,
            corner_radius=12,
            border_width=1,
            border_color=Theme.BORDER,
        )
        self.grid_columnconfigure(0, weight=1)

        top_row = ctk.CTkFrame(self, fg_color="transparent")
        top_row.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 4))
        top_row.grid_columnconfigure(0, weight=1)

        self.title_lbl = ctk.CTkLabel(
            top_row,
            text=title,
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"),
            text_color=Theme.TEXT_MUTED,
            anchor="w",
        )
        self.title_lbl.grid(row=0, column=0, sticky="w")

        if badge_text:
            badge = ctk.CTkLabel(
                top_row,
                text=badge_text,
                font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=11, weight="bold"),
                text_color="#FFFFFF",
                fg_color=accent_color,
                corner_radius=6,
                padx=8,
                pady=2,
            )
            badge.grid(row=0, column=1, sticky="e")

        self.value_lbl = ctk.CTkLabel(
            self,
            text=value,
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=24, weight="bold"),
            text_color=Theme.TEXT,
            anchor="w",
        )
        self.value_lbl.grid(row=1, column=0, sticky="w", padx=16, pady=(2, 2))

        self.sub_lbl = ctk.CTkLabel(
            self,
            text=subtitle,
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=11),
            text_color=Theme.TEXT_MUTED,
            anchor="w",
        )
        self.sub_lbl.grid(row=2, column=0, sticky="w", padx=16, pady=(0, 12))

        accent_bar = ctk.CTkFrame(self, height=3, fg_color=accent_color, corner_radius=2)
        accent_bar.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 6))

    def set_data(self, value: str, subtitle: str | None = None) -> None:
        """Update displayed KPI value and optional subtitle."""
        self.value_lbl.configure(text=value)
        if subtitle is not None:
            self.sub_lbl.configure(text=subtitle)
