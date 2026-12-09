"""Admin-only System Settings configuration view."""

from __future__ import annotations

from typing import Any

import customtkinter as ctk

from app.auth.permissions import Permission, require_permission
from app.services.container import ServiceContainer
from app.ui.theme import Theme
from app.ui.widgets.dialogs import show_error, show_info


class SettingsView(ctk.CTkScrollableFrame):
    """System preferences and pharmacy metadata configuration (Admin only)."""

    def __init__(self, master: Any, services: ServiceContainer) -> None:
        super().__init__(master, fg_color=Theme.BG)
        self.services = services
        require_permission(services.auth.current_user, Permission.MANAGE_SETTINGS)
        self.grid_columnconfigure(0, weight=1)

        card = ctk.CTkFrame(
            self,
            fg_color=Theme.SURFACE,
            corner_radius=12,
            border_width=1,
            border_color=Theme.BORDER,
        )
        card.grid(row=0, column=0, sticky="ew", padx=8, pady=8)
        card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            card,
            text="Pharmacy & Inventory Configuration",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=16, weight="bold"),
            text_color=Theme.TEXT,
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=20, pady=(18, 12))

        fields = [
            ("pharmacy_name", "Pharmacy Name *"),
            ("pharmacy_address", "Pharmacy Address"),
            ("pharmacy_phone", "Contact Phone"),
            ("currency_symbol", "Currency Symbol *"),
            ("expiry_warning_days", "Expiry Warning Window (Days) *"),
            ("default_min_stock", "Default Minimum Stock Level *"),
        ]
        self._entries: dict[str, ctk.CTkEntry] = {}
        r = 1
        for key, label in fields:
            ctk.CTkLabel(
                card,
                text=label,
                font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"),
                text_color=Theme.TEXT,
            ).grid(row=r, column=0, sticky="w", padx=20, pady=10)
            ent = ctk.CTkEntry(
                card, height=36, fg_color=Theme.SURFACE_ALT, border_color=Theme.BORDER
            )
            ent.grid(row=r, column=1, sticky="ew", padx=20, pady=10)
            self._entries[key] = ent
            r += 1

        ctk.CTkButton(
            card,
            text="Save System Settings",
            height=40,
            width=180,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=13, weight="bold"),
            command=self._save,
        ).grid(row=r, column=1, sticky="e", padx=20, pady=(12, 20))

        self.refresh()

    def refresh(self) -> None:
        current = self.services.settings.get_all_settings()
        for key, ent in self._entries.items():
            ent.delete(0, "end")
            ent.insert(0, current.get(key, ""))

    def _save(self) -> None:
        payload = {k: e.get() for k, e in self._entries.items()}
        try:
            self.services.settings.update_settings(self.services.auth.current_user, payload)
            self.services.inventory.refresh_expiry_states(self.services.auth.current_user)
        except Exception as exc:
            show_error("Settings Error", str(exc))
            return
        self.services.notify_change()
        show_info("Settings Saved", "System settings updated and applied across the application.")
