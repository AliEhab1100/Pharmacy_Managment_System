"""Role-adaptive main application shell with dark navy sidebar and top navigation bar."""

from __future__ import annotations

from typing import Any, Callable

import customtkinter as ctk

from app.auth.permissions import Permission, UserSession, require_permission
from app.services.container import ServiceContainer
from app.ui.theme import Theme
from app.ui.views.activity_view import ActivityLogsView
from app.ui.views.categories_view import CategoriesView
from app.ui.views.customers_view import CustomersView
from app.ui.views.dashboard_view import DashboardView
from app.ui.views.inventory_view import InventoryView
from app.ui.views.medicines_view import MedicinesView
from app.ui.views.notifications_view import NotificationsView
from app.ui.views.purchases_view import PurchasesView
from app.ui.views.reports_view import ReportsView
from app.ui.views.sales_view import SalesView
from app.ui.views.settings_view import SettingsView
from app.ui.views.suppliers_view import SuppliersView
from app.ui.views.users_view import UsersView
from app.ui.widgets.dialogs import ask_confirm, show_error


class MainWindow(ctk.CTkFrame):
    """Main authenticated workspace with role-based sidebar, topbar, and view router."""

    def __init__(
        self,
        master: ctk.CTk,
        services: ServiceContainer,
        user: UserSession,
        on_logout: Callable[[], None],
    ) -> None:
        super().__init__(master, fg_color=Theme.BG)
        self.services = services
        self.user = user
        self.on_logout = on_logout

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(1, weight=1)

        self._nav_buttons: dict[str, ctk.CTkButton] = {}
        self._current_route = "dashboard"
        self._current_view: Any = None

        self._build_sidebar()
        self._build_topbar()

        self.content_area = ctk.CTkFrame(self, fg_color=Theme.BG, corner_radius=0)
        self.content_area.grid(row=1, column=1, sticky="nsew", padx=18, pady=(0, 16))
        self.content_area.grid_rowconfigure(0, weight=1)
        self.content_area.grid_columnconfigure(0, weight=1)

        self.services.subscribe(self._on_data_changed)
        self._update_notification_badges()
        self.navigate_to("dashboard")

    def _get_nav_items(self) -> list[tuple[str, str, str]]:
        """Return `(route_key, label, icon)` based on user role."""
        if self.user.role_name == "Admin":
            return [
                ("dashboard", "Dashboard", "▣"),
                ("medicines", "Medicines", "✚"),
                ("inventory", "Inventory", "▤"),
                ("sales", "Sales", "◈"),
                ("purchases", "Purchases", "⇣"),
                ("suppliers", "Suppliers", "⇄"),
                ("customers", "Customers", "☺"),
                ("categories", "Categories", "☰"),
                ("reports", "Reports", "◔"),
                ("notifications", "Notifications", "🔔"),
                ("users", "User Management", "♟"),
                ("activity", "Activity Logs", "≡"),
                ("settings", "Settings", "⚙"),
            ]
        return [
            ("dashboard", "Dashboard", "▣"),
            ("new_sale", "New Sale", "◈"),
            ("medicines", "Medicines", "✚"),
            ("sales_history", "Sales History", "≡"),
            ("notifications", "Notifications", "🔔"),
        ]

    def _build_sidebar(self) -> None:
        sidebar = ctk.CTkFrame(self, fg_color=Theme.SIDEBAR_BG, width=232, corner_radius=0)
        sidebar.grid(row=0, column=0, rowspan=2, sticky="nsw")
        sidebar.grid_propagate(False)
        sidebar.grid_rowconfigure(1, weight=1)
        sidebar.grid_columnconfigure(0, weight=1)

        # Brand header
        brand = ctk.CTkFrame(sidebar, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="ew", padx=16, pady=(18, 12))

        ctk.CTkLabel(
            brand,
            text="+",
            width=36,
            height=36,
            fg_color=Theme.PRIMARY,
            text_color="#FFFFFF",
            corner_radius=9,
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=20, weight="bold"),
        ).pack(side="left", padx=(0, 10))

        title_col = ctk.CTkFrame(brand, fg_color="transparent")
        title_col.pack(side="left", fill="x")
        ctk.CTkLabel(
            title_col,
            text="PharmaCare Pro",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=15, weight="bold"),
            text_color="#FFFFFF",
            anchor="w",
        ).pack(anchor="w")
        ctk.CTkLabel(
            title_col,
            text=f"{self.user.role_name} Workspace",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=11),
            text_color="#94A3B8",
            anchor="w",
        ).pack(anchor="w")

        # Scrollable nav list
        nav_frame = ctk.CTkScrollableFrame(
            sidebar,
            fg_color="transparent",
            scrollbar_button_color="#334155",
            scrollbar_button_hover_color="#475569",
        )
        nav_frame.grid(row=1, column=0, sticky="nsew", padx=8, pady=4)
        nav_frame.grid_columnconfigure(0, weight=1)

        for idx, (route, label, icon) in enumerate(self._get_nav_items()):
            btn = ctk.CTkButton(
                nav_frame,
                text=f"  {icon}   {label}",
                height=38,
                anchor="w",
                corner_radius=8,
                fg_color="transparent",
                hover_color=Theme.SIDEBAR_HOVER,
                text_color=Theme.SIDEBAR_TEXT,
                font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=13),
                command=lambda r=route: self.navigate_to(r),
            )
            btn.grid(row=idx, column=0, sticky="ew", padx=4, pady=2)
            self._nav_buttons[route] = btn

        # Bottom logout button
        footer = ctk.CTkFrame(sidebar, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", padx=12, pady=(8, 16))
        footer.grid_columnconfigure(0, weight=1)

        ctk.CTkButton(
            footer,
            text="  ⏻   Logout",
            height=38,
            anchor="w",
            corner_radius=8,
            fg_color="#1E293B",
            hover_color=Theme.DANGER,
            text_color="#F8FAFC",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=13, weight="bold"),
            command=self._handle_logout,
        ).grid(row=0, column=0, sticky="ew")

    def _build_topbar(self) -> None:
        topbar = ctk.CTkFrame(
            self,
            fg_color=Theme.SURFACE,
            height=62,
            corner_radius=0,
            border_width=1,
            border_color=Theme.BORDER,
        )
        topbar.grid(row=0, column=1, sticky="ew", pady=(0, 14))
        topbar.grid_propagate(False)
        topbar.grid_columnconfigure(0, weight=1)

        left = ctk.CTkFrame(topbar, fg_color="transparent")
        left.grid(row=0, column=0, sticky="w", padx=20, pady=10)

        self.page_title_lbl = ctk.CTkLabel(
            left,
            text="Dashboard",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=18, weight="bold"),
            text_color=Theme.TEXT,
        )
        self.page_title_lbl.pack(side="left")

        self.pharmacy_lbl = ctk.CTkLabel(
            left,
            text="",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12),
            text_color=Theme.TEXT_MUTED,
        )
        self.pharmacy_lbl.pack(side="left", padx=(14, 0))

        right = ctk.CTkFrame(topbar, fg_color="transparent")
        right.grid(row=0, column=1, sticky="e", padx=20, pady=10)

        self.notif_pill = ctk.CTkButton(
            right,
            text="🔔 0 Alerts",
            height=32,
            width=110,
            corner_radius=16,
            fg_color=Theme.WARNING_SOFT,
            hover_color="#FDE68A",
            text_color="#92400E",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"),
            command=lambda: self.navigate_to("notifications"),
        )
        self.notif_pill.pack(side="left", padx=(0, 12))

        role_bg = Theme.SECONDARY_SOFT if self.user.role_name == "Admin" else Theme.PRIMARY_SOFT
        role_fg = Theme.SECONDARY if self.user.role_name == "Admin" else Theme.PRIMARY_HOVER
        ctk.CTkLabel(
            right,
            text=f"  {self.user.full_name} · {self.user.role_name}  ",
            height=32,
            corner_radius=16,
            fg_color=role_bg,
            text_color=role_fg,
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"),
        ).pack(side="left")

    def navigate_to(self, route: str) -> None:
        """Switch active content view with strict permission validation."""
        route_permissions = {
            "dashboard": Permission.VIEW_ADMIN_DASHBOARD
            if self.user.role_name == "Admin"
            else Permission.VIEW_SALES_DASHBOARD,
            "medicines": Permission.VIEW_MEDICINES,
            "inventory": Permission.MANAGE_INVENTORY,
            "sales": Permission.VIEW_ALL_SALES,
            "new_sale": Permission.CREATE_SALE,
            "sales_history": Permission.VIEW_OWN_SALES,
            "purchases": Permission.MANAGE_PURCHASES,
            "suppliers": Permission.MANAGE_SUPPLIERS,
            "customers": Permission.VIEW_CUSTOMERS,
            "categories": Permission.MANAGE_CATEGORIES,
            "reports": Permission.VIEW_REPORTS,
            "notifications": Permission.VIEW_NOTIFICATIONS,
            "users": Permission.MANAGE_USERS,
            "activity": Permission.VIEW_ACTIVITY_LOGS,
            "settings": Permission.MANAGE_SETTINGS,
        }

        perm = route_permissions.get(route)
        if not perm:
            show_error("Navigation Error", f"Unknown route '{route}'.")
            return

        try:
            require_permission(self.user, perm)
        except Exception as exc:
            show_error("Access Denied", str(exc))
            return

        self._current_route = route
        for r_key, btn in self._nav_buttons.items():
            if r_key == route:
                btn.configure(
                    fg_color=Theme.PRIMARY,
                    hover_color=Theme.PRIMARY_HOVER,
                    text_color=Theme.SIDEBAR_TEXT_ACTIVE,
                    font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=13, weight="bold"),
                )
            else:
                btn.configure(
                    fg_color="transparent",
                    hover_color=Theme.SIDEBAR_HOVER,
                    text_color=Theme.SIDEBAR_TEXT,
                    font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=13),
                )

        titles = {
            "dashboard": "Dashboard",
            "medicines": "Medicine Catalog",
            "inventory": "Inventory & Batch Management",
            "sales": "Sales & Returns",
            "new_sale": "New Sale (POS)",
            "sales_history": "My Sales History",
            "purchases": "Purchase Orders",
            "suppliers": "Supplier Directory",
            "customers": "Customer Management",
            "categories": "Medicine Categories",
            "reports": "Reports & Analytics",
            "notifications": "Notification Center",
            "users": "User Management",
            "activity": "Activity Logs",
            "settings": "System Settings",
        }
        self.page_title_lbl.configure(text=titles.get(route, route.title()))

        if self._current_view is not None:
            self._current_view.destroy()
            self._current_view = None

        view_builders: dict[str, Callable[[], Any]] = {
            "dashboard": lambda: DashboardView(self.content_area, self.services, self.navigate_to),
            "medicines": lambda: MedicinesView(self.content_area, self.services),
            "inventory": lambda: InventoryView(self.content_area, self.services),
            "sales": lambda: SalesView(self.content_area, self.services, mode="tabbed"),
            "new_sale": lambda: SalesView(self.content_area, self.services, mode="pos"),
            "sales_history": lambda: SalesView(self.content_area, self.services, mode="history"),
            "purchases": lambda: PurchasesView(self.content_area, self.services),
            "suppliers": lambda: SuppliersView(self.content_area, self.services),
            "customers": lambda: CustomersView(self.content_area, self.services),
            "categories": lambda: CategoriesView(self.content_area, self.services),
            "reports": lambda: ReportsView(self.content_area, self.services),
            "notifications": lambda: NotificationsView(self.content_area, self.services),
            "users": lambda: UsersView(self.content_area, self.services),
            "activity": lambda: ActivityLogsView(self.content_area, self.services),
            "settings": lambda: SettingsView(self.content_area, self.services),
        }

        self._current_view = view_builders[route]()
        self._current_view.grid(row=0, column=0, sticky="nsew")
        self._update_notification_badges()

    def _update_notification_badges(self) -> None:
        settings = self.services.settings.get_all_settings()
        self.pharmacy_lbl.configure(text=f"·  {settings.get('pharmacy_name', 'PharmaCare Pro')}")

        unread = self.services.notifications.get_unread_count(self.user)
        notif_btn = self._nav_buttons.get("notifications")
        if notif_btn:
            notif_btn.configure(
                text=f"  🔔   Notifications ({unread})" if unread > 0 else "  🔔   Notifications"
            )
        if unread > 0:
            self.notif_pill.configure(
                text=f"🔔 {unread} Unread",
                fg_color=Theme.DANGER_SOFT,
                hover_color="#FECACA",
                text_color=Theme.DANGER,
            )
        else:
            self.notif_pill.configure(
                text="🔔 0 Alerts",
                fg_color=Theme.PRIMARY_SOFT,
                hover_color="#D1FAE5",
                text_color=Theme.PRIMARY_HOVER,
            )

    def _on_data_changed(self) -> None:
        self._update_notification_badges()
        if self._current_view is not None and hasattr(self._current_view, "refresh"):
            self._current_view.refresh()

    def _handle_logout(self) -> None:
        if not ask_confirm("Logout", "Sign out and return to the login screen?"):
            return
        self.services.unsubscribe(self._on_data_changed)
        self.services.auth.logout()
        self.on_logout()

    def destroy(self) -> None:
        self.services.unsubscribe(self._on_data_changed)
        super().destroy()
