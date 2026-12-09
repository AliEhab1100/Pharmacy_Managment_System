"""Supplier management and purchase history view (Admin only)."""

from __future__ import annotations

from typing import Any

import customtkinter as ctk

from app.services.container import ServiceContainer
from app.ui.theme import Theme
from app.ui.widgets.data_table import DataTable
from app.ui.widgets.dialogs import ModalDialog, ask_confirm, show_error, show_info


class SupplierFormDialog(ModalDialog):
    """Modal dialog for adding or editing a supplier."""

    def __init__(self, master: Any, services: ServiceContainer, supplier: dict[str, Any] | None = None) -> None:
        super().__init__(master, title="Edit Supplier" if supplier else "Add Supplier", width=500, height=480)
        self.services = services
        self.supplier = supplier

        form = ctk.CTkFrame(self, fg_color=Theme.SURFACE, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        form.pack(fill="both", expand=True, padx=16, pady=16)
        form.grid_columnconfigure(1, weight=1)

        fields = [
            ("company_name", "Company Name *"),
            ("supplier_name", "Contact Name *"),
            ("phone_number", "Phone Number *"),
            ("email", "Email"),
            ("address", "Address"),
            ("notes", "Notes"),
        ]
        self._entries: dict[str, ctk.CTkEntry] = {}
        for r, (key, lbl) in enumerate(fields):
            ctk.CTkLabel(form, text=lbl, font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold")).grid(row=r, column=0, sticky="w", padx=14, pady=9)
            ent = ctk.CTkEntry(form, height=34, fg_color=Theme.SURFACE_ALT, border_color=Theme.BORDER)
            ent.grid(row=r, column=1, sticky="ew", padx=14, pady=9)
            if supplier and supplier.get(key):
                ent.insert(0, str(supplier[key]))
            self._entries[key] = ent

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=(0, 14))
        ctk.CTkButton(btns, text="Cancel", width=95, fg_color="#E2E8F0", hover_color="#CBD5E1", text_color=Theme.TEXT, command=self.destroy).pack(side="right", padx=(8, 0))
        ctk.CTkButton(btns, text="Save Supplier", width=130, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=13, weight="bold"), command=self._save).pack(side="right")

    def _save(self) -> None:
        payload = {k: e.get() for k, e in self._entries.items()}
        user = self.services.auth.current_user
        try:
            if self.supplier:
                self.services.suppliers.update_supplier(user, int(self.supplier["supplier_id"]), payload)
            else:
                self.services.suppliers.create_supplier(user, payload)
        except Exception as exc:
            show_error("Supplier Error", str(exc))
            return
        self.services.notify_change()
        self.destroy()


class SupplierHistoryDialog(ModalDialog):
    """Modal viewing a supplier's purchase history."""

    def __init__(self, master: Any, services: ServiceContainer, supplier: dict[str, Any]) -> None:
        super().__init__(master, title=f"Purchase History — {supplier['company_name']}", width=700, height=430)
        currency = services.settings.get_currency_symbol()
        rows = services.suppliers.get_purchase_history(services.auth.current_user, int(supplier["supplier_id"]))
        tbl = DataTable(
            self,
            columns=[
                ("purchase_id", "PO #", 60, "center"),
                ("purchase_date", "Order Date", 140, "center"),
                ("received_date", "Received Date", 140, "center"),
                ("item_count", "Items", 60, "center"),
                ("total_cost", "Total Cost", 95, "e"),
                ("status", "Status", 90, "center"),
            ],
        )
        tbl.pack(fill="both", expand=True, padx=16, pady=16)
        tbl.set_rows(
            rows,
            formatter=lambda col, val, _r: (
                f"{currency}{float(val):,.2f}" if col == "total_cost" else str(val or "-")
            ),
        )


class SuppliersView(ctk.CTkFrame):
    """Admin suppliers directory and CRUD view."""

    def __init__(self, master: Any, services: ServiceContainer) -> None:
        super().__init__(master, fg_color=Theme.BG)
        self.services = services
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        bar = ctk.CTkFrame(self, fg_color=Theme.SURFACE, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.search_entry = ctk.CTkEntry(bar, width=280, height=34, placeholder_text="Search company, contact, phone, email...")
        self.search_entry.pack(side="left", padx=10, pady=10)
        self.search_entry.bind("<KeyRelease>", lambda _e: self.refresh())

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        ctk.CTkButton(btns, text="+ Add Supplier", height=34, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"), command=lambda: SupplierFormDialog(self, self.services)).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="Edit Selected", height=34, fg_color=Theme.SURFACE, hover_color="#E2E8F0", text_color=Theme.TEXT, border_width=1, border_color=Theme.BORDER, command=self._edit).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="Purchase History", height=34, fg_color=Theme.SECONDARY, hover_color=Theme.SECONDARY_HOVER, command=self._history).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="Delete", height=34, fg_color=Theme.DANGER_SOFT, hover_color="#FECACA", text_color=Theme.DANGER, command=self._delete).pack(side="left")

        self.table = DataTable(
            self,
            columns=[
                ("supplier_id", "ID", 45, "center"),
                ("company_name", "Company Name", 190, "w"),
                ("supplier_name", "Contact Person", 140, "w"),
                ("phone_number", "Phone", 120, "center"),
                ("email", "Email", 170, "w"),
                ("purchase_count", "Orders", 65, "center"),
                ("total_purchased", "Total Purchased", 110, "e"),
                ("address", "Address", 190, "w"),
            ],
            on_double_click=lambda _r: self._history(),
        )
        self.table.grid(row=2, column=0, sticky="nsew")
        self.refresh()

    def refresh(self) -> None:
        user = self.services.auth.current_user
        if not user:
            return
        currency = self.services.settings.get_currency_symbol()
        rows = self.services.suppliers.list_suppliers(user, search=self.search_entry.get())
        self.table.set_rows(
            rows,
            formatter=lambda col, val, _r: (
                f"{currency}{float(val):,.2f}" if col == "total_purchased" else str(val or "-")
            ),
        )

    def _edit(self) -> None:
        sel = self.table.get_selected()
        if not sel:
            show_info("Select Supplier", "Select a supplier to edit.")
            return
        SupplierFormDialog(self, self.services, sel)

    def _history(self) -> None:
        sel = self.table.get_selected()
        if not sel:
            show_info("Select Supplier", "Select a supplier to view purchase history.")
            return
        SupplierHistoryDialog(self, self.services, sel)

    def _delete(self) -> None:
        sel = self.table.get_selected()
        if not sel:
            show_info("Select Supplier", "Select a supplier to delete.")
            return
        if not ask_confirm("Delete Supplier", f"Delete '{sel['company_name']}'?"):
            return
        try:
            self.services.suppliers.delete_supplier(self.services.auth.current_user, int(sel["supplier_id"]))
            self.services.notify_change()
        except Exception as exc:
            show_error("Cannot Delete", str(exc))
