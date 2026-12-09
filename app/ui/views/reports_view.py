"""Admin-only Reports & Analytics view with Matplotlib charts and filters."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import customtkinter as ctk

from app.auth.permissions import Permission, require_permission
from app.services.container import ServiceContainer
from app.ui.theme import Theme
from app.ui.widgets.chart_frame import ChartFrame
from app.ui.widgets.data_table import DataTable
from app.ui.widgets.dialogs import show_error


REPORT_TYPES = [
    "Daily Sales",
    "Monthly Sales",
    "Yearly Sales",
    "Most Sold Medicines",
    "Least Sold Medicines",
    "Stock Valuation",
    "Purchase Summaries",
    "Low-Stock Report",
    "Expiry Report",
    "Stock Movement Report",
    "Sales Performance by User",
]


class ReportsView(ctk.CTkFrame):
    """Interactive analytics and reporting center (Admin only)."""

    def __init__(self, master: Any, services: ServiceContainer) -> None:
        super().__init__(master, fg_color=Theme.BG)
        self.services = services
        require_permission(services.auth.current_user, Permission.VIEW_REPORTS)

        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Filter bar
        bar = ctk.CTkFrame(self, fg_color=Theme.SURFACE, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))

        ctk.CTkLabel(bar, text="Report:", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold")).pack(side="left", padx=(12, 6), pady=10)
        self.report_combo = ctk.CTkComboBox(bar, width=210, height=34, values=REPORT_TYPES, state="readonly", command=lambda _v: self.refresh())
        self.report_combo.pack(side="left", padx=(0, 10), pady=10)
        self.report_combo.set(REPORT_TYPES[0])

        ctk.CTkLabel(bar, text="From:", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold")).pack(side="left", padx=(0, 4), pady=10)
        self.from_entry = ctk.CTkEntry(bar, width=105, height=34, placeholder_text="YYYY-MM-DD")
        self.from_entry.insert(0, (date.today() - timedelta(days=30)).isoformat())
        self.from_entry.pack(side="left", padx=(0, 8), pady=10)

        ctk.CTkLabel(bar, text="To:", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold")).pack(side="left", padx=(0, 4), pady=10)
        self.to_entry = ctk.CTkEntry(bar, width=105, height=34, placeholder_text="YYYY-MM-DD")
        self.to_entry.insert(0, date.today().isoformat())
        self.to_entry.pack(side="left", padx=(0, 8), pady=10)

        self.cat_combo = ctk.CTkComboBox(bar, width=155, height=34, values=["All Categories"], state="readonly", command=lambda _v: self.refresh())
        self.cat_combo.pack(side="left", padx=(0, 10), pady=10)
        self.cat_combo.set("All Categories")

        ctk.CTkButton(bar, text="Run Report", height=34, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"), command=self.refresh).pack(side="left", padx=(0, 6), pady=10)
        ctk.CTkButton(bar, text="Clear Dates", height=34, fg_color="#E2E8F0", hover_color="#CBD5E1", text_color=Theme.TEXT, command=self._clear_dates).pack(side="left", pady=10)

        self.chart = ChartFrame(self, title="Report Visualization", height=270)
        self.chart.grid(row=1, column=0, sticky="ew", pady=(0, 10))

        self.table_container = ctk.CTkFrame(self, fg_color="transparent")
        self.table_container.grid(row=2, column=0, sticky="nsew")
        self.table_container.grid_rowconfigure(0, weight=1)
        self.table_container.grid_columnconfigure(0, weight=1)

        self._table: DataTable | None = None
        self._cat_map: dict[str, int | None] = {"All Categories": None}
        self.refresh()

    def _clear_dates(self) -> None:
        self.from_entry.delete(0, "end")
        self.to_entry.delete(0, "end")
        self.refresh()

    def refresh(self) -> None:
        user = self.services.auth.current_user
        if not user:
            return

        cats = self.services.categories.list_categories(user)
        self._cat_map = {"All Categories": None}
        for c in cats:
            self._cat_map[c["category_name"]] = int(c["category_id"])
        cat_names = list(self._cat_map.keys())
        cur_cat = self.cat_combo.get()
        self.cat_combo.configure(values=cat_names)
        if cur_cat not in cat_names:
            self.cat_combo.set("All Categories")

        warn_days = self.services.settings.get_int("expiry_warning_days", 30)
        currency = self.services.settings.get_currency_symbol()
        try:
            report = self.services.reports.generate_report(
                user,
                report_type=self.report_combo.get(),
                date_from=self.from_entry.get(),
                date_to=self.to_entry.get(),
                category_id=self._cat_map.get(self.cat_combo.get()),
                expiry_warning_days=warn_days,
            )
        except Exception as exc:
            show_error("Report Error", str(exc))
            return

        ch = report["chart"]
        self.chart.render_chart(
            kind=ch["kind"],
            labels=ch["labels"],
            values=ch["values"],
            title=ch["title"],
            ylabel=ch["ylabel"],
            color=Theme.PRIMARY,
        )

        if self._table is not None:
            self._table.destroy()

        cols = [
            (key, heading, 140, "e" if key in ("total_revenue", "revenue", "cost_value", "retail_value", "total_spent", "total_sales", "quantity_changed") else "w")
            for key, heading in report["columns"]
        ]
        self._table = DataTable(self.table_container, columns=cols, height=9)
        self._table.grid(row=0, column=0, sticky="nsew")

        money_cols = {"total_revenue", "revenue", "cost_value", "retail_value", "total_spent", "total_sales"}
        self._table.set_rows(
            report["rows"],
            formatter=lambda col, val, _r: (
                f"{currency}{float(val):,.2f}" if col in money_cols else str(val if val is not None else "-")
            ),
        )
