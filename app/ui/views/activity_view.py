"""Admin-only Activity Logs audit view."""

from __future__ import annotations

from typing import Any

import customtkinter as ctk

from app.auth.permissions import Permission, require_permission
from app.services.container import ServiceContainer
from app.ui.theme import Theme
from app.ui.widgets.data_table import DataTable


class ActivityLogsView(ctk.CTkFrame):
    """Displays system audit logs with action and text filters (Admin only)."""

    def __init__(self, master: Any, services: ServiceContainer) -> None:
        super().__init__(master, fg_color=Theme.BG)
        self.services = services
        require_permission(services.auth.current_user, Permission.VIEW_ACTIVITY_LOGS)

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        bar = ctk.CTkFrame(self, fg_color=Theme.SURFACE, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))

        self.search_entry = ctk.CTkEntry(bar, width=260, height=34, placeholder_text="Search user, action, description...")
        self.search_entry.pack(side="left", padx=(12, 8), pady=10)
        self.search_entry.bind("<KeyRelease>", lambda _e: self.refresh())

        self.action_combo = ctk.CTkComboBox(bar, width=180, height=34, values=["All"], state="readonly", command=lambda _v: self.refresh())
        self.action_combo.pack(side="left", pady=10)
        self.action_combo.set("All")

        self.count_lbl = ctk.CTkLabel(bar, text="", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12), text_color=Theme.TEXT_MUTED)
        self.count_lbl.pack(side="right", padx=14)

        self.table = DataTable(
            self,
            columns=[
                ("log_id", "Log ID", 60, "center"),
                ("username", "User", 110, "w"),
                ("action", "Action", 150, "w"),
                ("description", "Description", 480, "w"),
                ("created_at", "Date & Time", 145, "center"),
            ],
        )
        self.table.grid(row=1, column=0, sticky="nsew")
        self.refresh()

    def refresh(self) -> None:
        user = self.services.auth.current_user
        if not user:
            return
        actions = ["All"] + self.services.activity.list_action_types(user)
        cur = self.action_combo.get()
        self.action_combo.configure(values=actions)
        if cur not in actions:
            self.action_combo.set("All")

        rows = self.services.activity.list_logs(
            user, search=self.search_entry.get(), action_filter=self.action_combo.get()
        )
        self.table.set_rows(rows)
        self.count_lbl.configure(text=f"Showing {len(rows)} log entry(s)")
