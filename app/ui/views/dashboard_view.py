"""Role-adaptive Dashboard view (Admin & Sales dashboards)."""

from __future__ import annotations

from typing import Any, Callable

import customtkinter as ctk

from app.auth.permissions import Permission
from app.services.container import ServiceContainer
from app.ui.theme import Theme
from app.ui.widgets.chart_frame import ChartFrame
from app.ui.widgets.data_table import DataTable
from app.ui.widgets.stat_card import StatCard


class DashboardView(ctk.CTkScrollableFrame):
    """Dynamic dashboard displaying live KPIs, charts, and activity summaries."""

    def __init__(
        self,
        master: Any,
        services: ServiceContainer,
        on_navigate: Callable[[str], None],
    ) -> None:
        super().__init__(master, fg_color=Theme.BG)
        self.services = services
        self.on_navigate = on_navigate
        self.grid_columnconfigure(0, weight=1)

        user = self.services.auth.current_user
        self._is_admin = bool(user and user.has_permission(Permission.VIEW_ADMIN_DASHBOARD))

        self._cards: dict[str, StatCard] = {}
        if self._is_admin:
            self._build_admin_layout()
        else:
            self._build_sales_layout()

        self.refresh()

    def _build_admin_layout(self) -> None:
        # 9 KPI cards in a 3-column grid (3 rows x 3 cols) for spacious readability
        kpi_grid = ctk.CTkFrame(self, fg_color="transparent")
        kpi_grid.grid(row=0, column=0, sticky="ew", padx=4, pady=(0, 14))
        kpi_grid.grid_columnconfigure((0, 1, 2), weight=1, uniform="kpi")

        specs = [
            ("total_medicines", "Total Medicines", Theme.PRIMARY, "Catalog"),
            ("total_categories", "Total Categories", Theme.SECONDARY, "Groups"),
            ("total_stock_qty", "Total Stock Quantity", Theme.PRIMARY, "Units"),
            ("sales_today", "Total Sales Today", "#059669", "Today"),
            ("sales_month", "Total Sales This Month", Theme.SECONDARY, "Month"),
            ("low_stock", "Low Stock Medicines", Theme.WARNING, "Alert"),
            ("expiring", "Expiring Medicines", Theme.DANGER, "Batch"),
            ("total_suppliers", "Total Suppliers", "#475569", "Partners"),
            ("total_customers", "Total Customers", "#0EA5E9", "CRM"),
        ]
        for idx, (key, title, color, badge) in enumerate(specs):
            r, c = divmod(idx, 3)
            card = StatCard(kpi_grid, title=title, accent_color=color, badge_text=badge)
            card.grid(row=r, column=c, sticky="nsew", padx=6, pady=6)
            self._cards[key] = card

        # Charts row
        charts_row = ctk.CTkFrame(self, fg_color="transparent")
        charts_row.grid(row=1, column=0, sticky="ew", padx=4, pady=(0, 14))
        charts_row.grid_columnconfigure((0, 1), weight=1, uniform="charts")

        self.sales_chart = ChartFrame(charts_row, title="Sales Trend (Last 14 Days)")
        self.sales_chart.grid(row=0, column=0, sticky="nsew", padx=6, pady=4)

        self.top_meds_chart = ChartFrame(charts_row, title="Most Sold Medicines (Units)")
        self.top_meds_chart.grid(row=0, column=1, sticky="nsew", padx=6, pady=4)

        # Tables row 1: Recently Added Medicines + Recent Stock Movements
        tables_row1 = ctk.CTkFrame(self, fg_color="transparent")
        tables_row1.grid(row=2, column=0, sticky="ew", padx=4, pady=(0, 14))
        tables_row1.grid_columnconfigure((0, 1), weight=1, uniform="tbl1")

        left_box = ctk.CTkFrame(tables_row1, fg_color="transparent")
        left_box.grid(row=0, column=0, sticky="nsew", padx=6)
        left_box.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            left_box,
            text="Recently Added Medicines",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=14, weight="bold"),
            text_color=Theme.TEXT,
        ).grid(row=0, column=0, sticky="w", pady=(0, 6))
        self.recent_meds_tbl = DataTable(
            left_box,
            columns=[
                ("medicine_name", "Medicine", 190, "w"),
                ("category_name", "Category", 110, "w"),
                ("selling_price", "Price", 75, "e"),
                ("current_stock_qty", "Stock", 70, "e"),
            ],
            height=6,
        )
        self.recent_meds_tbl.grid(row=1, column=0, sticky="ew")

        right_box = ctk.CTkFrame(tables_row1, fg_color="transparent")
        right_box.grid(row=0, column=1, sticky="nsew", padx=6)
        right_box.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            right_box,
            text="Recent Stock Movements",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=14, weight="bold"),
            text_color=Theme.TEXT,
        ).grid(row=0, column=0, sticky="w", pady=(0, 6))
        self.recent_mov_tbl = DataTable(
            right_box,
            columns=[
                ("medicine_name", "Medicine", 170, "w"),
                ("movement_type", "Type", 90, "center"),
                ("quantity_changed", "Delta", 65, "e"),
                ("new_quantity", "New Qty", 70, "e"),
                ("username", "User", 80, "w"),
            ],
            height=6,
        )
        self.recent_mov_tbl.grid(row=1, column=0, sticky="ew")

        # Notifications & Alerts panel
        alerts_header = ctk.CTkFrame(self, fg_color="transparent")
        alerts_header.grid(row=3, column=0, sticky="ew", padx=10, pady=(0, 6))
        alerts_header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            alerts_header,
            text="Notifications & Alerts",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=14, weight="bold"),
            text_color=Theme.TEXT,
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            alerts_header,
            text="Open Notification Center →",
            height=30,
            fg_color=Theme.SURFACE,
            hover_color="#E2E8F0",
            text_color=Theme.PRIMARY_HOVER,
            border_width=1,
            border_color=Theme.BORDER,
            command=lambda: self.on_navigate("notifications"),
        ).grid(row=0, column=1, sticky="e")

        self.alerts_tbl = DataTable(
            self,
            columns=[
                ("type", "Type", 120, "center"),
                ("message", "Alert Message", 520, "w"),
                ("created_at", "Date", 150, "center"),
            ],
            height=6,
        )
        self.alerts_tbl.grid(row=4, column=0, sticky="ew", padx=10, pady=(0, 12))

    def _build_sales_layout(self) -> None:
        header_bar = ctk.CTkFrame(self, fg_color="transparent")
        header_bar.grid(row=0, column=0, sticky="ew", padx=10, pady=(0, 12))
        header_bar.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header_bar,
            text="Cashier Overview & Quick Actions",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=16, weight="bold"),
            text_color=Theme.TEXT,
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            header_bar,
            text="+ Start New Sale",
            height=38,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=13, weight="bold"),
            command=lambda: self.on_navigate("new_sale"),
        ).grid(row=0, column=1, sticky="e")

        kpi_grid = ctk.CTkFrame(self, fg_color="transparent")
        kpi_grid.grid(row=1, column=0, sticky="ew", padx=4, pady=(0, 14))
        kpi_grid.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="skpi")

        specs = [
            ("available_medicines", "Available Medicines", Theme.PRIMARY, "In Stock"),
            ("low_stock_warnings", "Low Stock Warnings", Theme.WARNING, "Alert"),
            ("my_sales_today", "My Sales Today", "#059669", "Today"),
            ("my_sales_month", "My Sales This Month", Theme.SECONDARY, "Month"),
        ]
        for idx, (key, title, color, badge) in enumerate(specs):
            card = StatCard(kpi_grid, title=title, accent_color=color, badge_text=badge)
            card.grid(row=0, column=idx, sticky="nsew", padx=6, pady=6)
            self._cards[key] = card

        split = ctk.CTkFrame(self, fg_color="transparent")
        split.grid(row=2, column=0, sticky="ew", padx=4, pady=(0, 12))
        split.grid_columnconfigure((0, 1), weight=1, uniform="ssplit")

        left = ctk.CTkFrame(split, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=6)
        left.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            left,
            text="My Recent Sales",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=14, weight="bold"),
            text_color=Theme.TEXT,
        ).grid(row=0, column=0, sticky="w", pady=(0, 6))
        self.own_sales_tbl = DataTable(
            left,
            columns=[
                ("sale_id", "Sale ID", 70, "center"),
                ("customer_name", "Customer", 140, "w"),
                ("items_count", "Items", 60, "center"),
                ("total_amount", "Total", 85, "e"),
                ("sale_date", "Date/Time", 140, "center"),
            ],
            height=9,
        )
        self.own_sales_tbl.grid(row=1, column=0, sticky="ew")

        right = ctk.CTkFrame(split, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew", padx=6)
        right.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            right,
            text="Low Stock & Out-of-Stock Warnings",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=14, weight="bold"),
            text_color=Theme.TEXT,
        ).grid(row=0, column=0, sticky="w", pady=(0, 6))
        self.low_stock_tbl = DataTable(
            right,
            columns=[
                ("medicine_name", "Medicine", 190, "w"),
                ("current_stock_qty", "Available", 75, "e"),
                ("min_stock_level", "Min", 60, "e"),
                ("storage_location", "Shelf", 90, "center"),
            ],
            height=9,
        )
        self.low_stock_tbl.grid(row=1, column=0, sticky="ew")

    def refresh(self) -> None:
        """Reload live dashboard data from SQLite."""
        user = self.services.auth.current_user
        if not user:
            return
        currency = self.services.settings.get_currency_symbol()
        warn_days = self.services.settings.get_int("expiry_warning_days", 30)

        if self._is_admin:
            data = self.services.reports.get_admin_dashboard_data(user, warn_days)
            k = data["kpis"]
            self._cards["total_medicines"].set_data(f"{k['total_medicines']:,}", "Registered products")
            self._cards["total_categories"].set_data(f"{k['total_categories']:,}", "Therapeutic categories")
            self._cards["total_stock_qty"].set_data(f"{k['total_stock_qty']:,}", "Sellable non-expired units")
            self._cards["sales_today"].set_data(
                f"{currency}{k['sales_today_amount']:,.2f}",
                f"{k['sales_today_count']} sale(s) today",
            )
            self._cards["sales_month"].set_data(
                f"{currency}{k['sales_month_amount']:,.2f}",
                f"{k['sales_month_count']} sale(s) this month",
            )
            self._cards["low_stock"].set_data(f"{k['low_stock_medicines']:,}", "At or below min stock")
            self._cards["expiring"].set_data(f"{k['expiring_medicines']:,}", f"Batches within {warn_days}d")
            self._cards["total_suppliers"].set_data(f"{k['total_suppliers']:,}", "Active suppliers")
            self._cards["total_customers"].set_data(f"{k['total_customers']:,}", "Registered customers")

            self.sales_chart.render_chart(
                kind="line",
                labels=[p["label"] for p in data["sales_trend"]],
                values=[p["total"] for p in data["sales_trend"]],
                title="Sales Trend (Last 14 Days)",
                ylabel=f"Sales ({currency})",
                color=Theme.PRIMARY,
            )
            top = data["most_sold"]
            self.top_meds_chart.render_chart(
                kind="barh",
                labels=[m["medicine_name"][:22] for m in top],
                values=[int(m["units_sold"]) for m in top],
                title="Most Sold Medicines (Units)",
                ylabel="Units Sold",
                color=Theme.SECONDARY,
            )

            self.recent_meds_tbl.set_rows(
                data["recent_medicines"],
                formatter=lambda col, val, _r: (
                    f"{currency}{float(val):,.2f}" if col == "selling_price" else str(val)
                ),
            )
            self.recent_mov_tbl.set_rows(
                data["recent_movements"],
                tag_fn=lambda r, idx: (
                    "success" if int(r["quantity_changed"]) > 0 else "warning"
                ),
                formatter=lambda col, val, _r: (
                    f"{int(val):+d}" if col == "quantity_changed" else str(val)
                ),
            )
            self.alerts_tbl.set_rows(
                data["alerts"],
                tag_fn=lambda r, idx: (
                    "danger"
                    if r["type"] in ("out_of_stock", "expired")
                    else ("warning" if r["type"] in ("low_stock", "expiring_soon") else ("even" if idx % 2 else "odd"))
                ),
            )
        else:
            data = self.services.reports.get_sales_dashboard_data(user)
            k = data["kpis"]
            self._cards["available_medicines"].set_data(
                f"{k['available_medicines']:,}", "Ready for dispensing"
            )
            self._cards["low_stock_warnings"].set_data(
                f"{k['low_stock_warnings']:,}", "Needs restocking"
            )
            self._cards["my_sales_today"].set_data(
                f"{currency}{k['my_sales_today_amount']:,.2f}",
                f"{k['my_sales_today_count']} sale(s) today",
            )
            self._cards["my_sales_month"].set_data(
                f"{currency}{k['my_sales_month_amount']:,.2f}",
                f"{k['my_sales_month_count']} sale(s) this month",
            )
            self.own_sales_tbl.set_rows(
                data["recent_own_sales"],
                formatter=lambda col, val, _r: (
                    f"{currency}{float(val):,.2f}" if col == "total_amount" else str(val)
                ),
            )
            self.low_stock_tbl.set_rows(
                data["low_stock_list"],
                tag_fn=lambda r, _i: "danger" if int(r["current_stock_qty"]) == 0 else "warning",
            )
