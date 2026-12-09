"""In-app Notification Center view."""

from __future__ import annotations

from typing import Any

import customtkinter as ctk

from app.services.container import ServiceContainer
from app.ui.theme import Theme
from app.ui.widgets.data_table import DataTable
from app.ui.widgets.dialogs import show_info


class NotificationsView(ctk.CTkFrame):
    """Displays unread/read system notifications for stock, expiry, and purchases."""

    def __init__(self, master: Any, services: ServiceContainer) -> None:
        super().__init__(master, fg_color=Theme.BG)
        self.services = services
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        bar = ctk.CTkFrame(self, fg_color=Theme.SURFACE, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))

        self.status_combo = ctk.CTkComboBox(bar, width=120, height=34, values=["All", "Unread", "Read"], state="readonly", command=lambda _v: self.refresh())
        self.status_combo.pack(side="left", padx=(12, 8), pady=10)
        self.status_combo.set("All")

        self.type_combo = ctk.CTkComboBox(
            bar,
            width=165,
            height=34,
            values=["All", "low_stock", "out_of_stock", "expiring_soon", "expired", "purchase_received", "stock_adjustment"],
            state="readonly",
            command=lambda _v: self.refresh(),
        )
        self.type_combo.pack(side="left", padx=(0, 10), pady=10)
        self.type_combo.set("All")

        ctk.CTkButton(bar, text="Mark Selected Read", height=34, fg_color=Theme.SECONDARY, hover_color=Theme.SECONDARY_HOVER, command=self._mark_selected).pack(side="left", padx=(0, 8), pady=10)
        ctk.CTkButton(bar, text="Mark All Read", height=34, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, command=self._mark_all).pack(side="left", padx=(0, 8), pady=10)
        ctk.CTkButton(bar, text="Refresh Alerts", height=34, fg_color=Theme.SURFACE_ALT, hover_color="#E2E8F0", text_color=Theme.TEXT, border_width=1, border_color=Theme.BORDER, command=self._sync_alerts).pack(side="left", pady=10)

        self.unread_lbl = ctk.CTkLabel(bar, text="", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"), text_color=Theme.DANGER)
        self.unread_lbl.pack(side="right", padx=14)

        self.table = DataTable(
            self,
            columns=[
                ("notification_id", "ID", 50, "center"),
                ("type", "Type", 130, "center"),
                ("message", "Message", 540, "w"),
                ("is_read", "Status", 80, "center"),
                ("created_at", "Date & Time", 145, "center"),
            ],
            on_double_click=lambda _r: self._mark_selected(),
        )
        self.table.grid(row=1, column=0, sticky="nsew")
        self.refresh()

    def refresh(self) -> None:
        user = self.services.auth.current_user
        if not user:
            return
        rows = self.services.notifications.list_notifications(
            user, status_filter=self.status_combo.get(), type_filter=self.type_combo.get()
        )
        unread = self.services.notifications.get_unread_count(user)
        self.unread_lbl.configure(text=f"{unread} Unread Alert(s)" if unread else "All Caught Up")

        self.table.set_rows(
            rows,
            tag_fn=lambda r, idx: (
                "muted"
                if r["is_read"]
                else ("danger" if r["type"] in ("out_of_stock", "expired") else "warning")
            ),
            formatter=lambda col, val, _r: (
                ("Read" if val else "Unread") if col == "is_read" else str(val or "-")
            ),
        )

    def _mark_selected(self) -> None:
        sel = self.table.get_selected()
        if not sel:
            show_info("Select Notification", "Select a notification first.")
            return
        self.services.notifications.mark_read(self.services.auth.current_user, int(sel["notification_id"]))
        self.services.notify_change()

    def _mark_all(self) -> None:
        self.services.notifications.mark_all_read(self.services.auth.current_user)
        self.services.notify_change()

    def _sync_alerts(self) -> None:
        warn_days = self.services.settings.get_int("expiry_warning_days", 30)
        self.services.notifications.refresh_alerts(warn_days)
        self.services.notify_change()
