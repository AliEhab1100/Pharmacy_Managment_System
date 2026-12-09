"""Customer directory and purchase history view."""

from __future__ import annotations

from typing import Any

import customtkinter as ctk

from app.auth.permissions import Permission
from app.services.container import ServiceContainer
from app.ui.theme import Theme
from app.ui.views.sales_view import CustomerInfoPopup
from app.ui.widgets.data_table import DataTable
from app.ui.widgets.dialogs import ModalDialog, show_error, show_info


class CustomerFormDialog(ModalDialog):
    """Modal dialog for adding or editing a customer."""

    def __init__(
        self, master: Any, services: ServiceContainer, customer: dict[str, Any] | None = None
    ) -> None:
        super().__init__(
            master,
            title="Edit Customer" if customer else "Add New Customer",
            width=480,
            height=410,
        )
        self.services = services
        self.customer = customer

        form = ctk.CTkFrame(
            self,
            fg_color=Theme.SURFACE,
            corner_radius=12,
            border_width=1,
            border_color=Theme.BORDER,
        )
        form.pack(fill="both", expand=True, padx=16, pady=16)
        form.grid_columnconfigure(1, weight=1)

        fields = [
            ("full_name", "Full Name *"),
            ("phone_number", "Phone Number *"),
            ("address", "Address"),
            ("notes", "Notes"),
        ]
        self._entries: dict[str, ctk.CTkEntry] = {}
        for r, (key, lbl) in enumerate(fields):
            ctk.CTkLabel(
                form,
                text=lbl,
                font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"),
            ).grid(row=r, column=0, sticky="w", padx=14, pady=10)
            ent = ctk.CTkEntry(
                form, height=34, fg_color=Theme.SURFACE_ALT, border_color=Theme.BORDER
            )
            ent.grid(row=r, column=1, sticky="ew", padx=14, pady=10)
            if customer and customer.get(key):
                ent.insert(0, str(customer[key]))
            self._entries[key] = ent

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=(0, 14))
        ctk.CTkButton(
            btns,
            text="Cancel",
            width=95,
            fg_color="#E2E8F0",
            hover_color="#CBD5E1",
            text_color=Theme.TEXT,
            command=self.destroy,
        ).pack(side="right", padx=(8, 0))
        ctk.CTkButton(
            btns,
            text="Save Customer",
            width=130,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=13, weight="bold"),
            command=self._save,
        ).pack(side="right")

    def _save(self) -> None:
        payload = {k: e.get() for k, e in self._entries.items()}
        user = self.services.auth.current_user
        try:
            if self.customer:
                self.services.customers.update_customer(
                    user, int(self.customer["customer_id"]), payload
                )
            else:
                self.services.customers.create_customer(user, payload)
        except Exception as exc:
            show_error("Customer Error", str(exc))
            return
        self.services.notify_change()
        self.destroy()


class CustomersView(ctk.CTkFrame):
    """Customer management and purchase history view."""

    def __init__(self, master: Any, services: ServiceContainer) -> None:
        super().__init__(master, fg_color=Theme.BG)
        self.services = services
        user = services.auth.current_user
        self._can_manage = bool(user and user.has_permission(Permission.MANAGE_CUSTOMERS))

        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        bar = ctk.CTkFrame(
            self,
            fg_color=Theme.SURFACE,
            corner_radius=12,
            border_width=1,
            border_color=Theme.BORDER,
        )
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.search_entry = ctk.CTkEntry(
            bar, width=280, height=34, placeholder_text="Search name, phone, address..."
        )
        self.search_entry.pack(side="left", padx=10, pady=10)
        self.search_entry.bind("<KeyRelease>", lambda _e: self.refresh())

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        ctk.CTkButton(
            btns,
            text="View Details & History",
            height=34,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            command=self._view_details,
        ).pack(side="left", padx=(0, 8))

        if self._can_manage:
            ctk.CTkButton(
                btns,
                text="+ Add Customer",
                height=34,
                fg_color=Theme.PRIMARY,
                hover_color=Theme.PRIMARY_HOVER,
                font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"),
                command=lambda: CustomerFormDialog(self, self.services),
            ).pack(side="left", padx=(0, 8))
            ctk.CTkButton(
                btns,
                text="Edit Selected",
                height=34,
                fg_color=Theme.SURFACE,
                hover_color="#E2E8F0",
                text_color=Theme.TEXT,
                border_width=1,
                border_color=Theme.BORDER,
                command=self._edit,
            ).pack(side="left")

        self.table = DataTable(
            self,
            columns=[
                ("customer_id", "ID", 50, "center"),
                ("full_name", "Full Name", 180, "w"),
                ("phone_number", "Phone", 130, "center"),
                ("address", "Address", 210, "w"),
                ("sale_count", "Visits", 65, "center"),
                ("total_spent", "Total Value", 95, "e"),
                ("notes", "Notes", 200, "w"),
            ],
            on_double_click=lambda _r: self._view_details(),
        )
        self.table.grid(row=2, column=0, sticky="nsew")
        self.refresh()

    def refresh(self) -> None:
        user = self.services.auth.current_user
        if not user:
            return
        currency = self.services.settings.get_currency_symbol()
        rows = self.services.customers.list_customers(user, search=self.search_entry.get())
        self.table.set_rows(
            rows,
            formatter=lambda col, val, _r: (
                f"{currency}{float(val):,.2f}" if col == "total_spent" else str(val or "-")
            ),
        )

    def _edit(self) -> None:
        sel = self.table.get_selected()
        if not sel:
            show_info("Select Customer", "Select a customer to edit.")
            return
        CustomerFormDialog(self, self.services, sel)

    def _view_details(self) -> None:
        sel = self.table.get_selected()
        if not sel:
            show_info("Select Customer", "Select a customer to view details.")
            return
        hist = self.services.customers.get_purchase_history(
            self.services.auth.current_user, int(sel["customer_id"])
        )
        CustomerInfoPopup(self, sel, hist, self.services.settings.get_currency_symbol())
