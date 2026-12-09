"""Medicine catalog management and browsing view."""

from __future__ import annotations

from typing import Any

import customtkinter as ctk

from app.auth.permissions import Permission
from app.services.container import ServiceContainer
from app.ui.theme import Theme
from app.ui.widgets.data_table import DataTable
from app.ui.widgets.dialogs import ModalDialog, ask_confirm, show_error, show_info


class MedicineFormDialog(ModalDialog):
    """Modal dialog for adding or editing a medicine."""

    def __init__(
        self,
        master: Any,
        services: ServiceContainer,
        categories: list[dict[str, Any]],
        medicine: dict[str, Any] | None = None,
        on_saved: Any = None,
    ) -> None:
        title = "Edit Medicine" if medicine else "Add New Medicine"
        super().__init__(master, title=title, width=560, height=640)
        self.services = services
        self.medicine = medicine
        self.on_saved = on_saved
        self._cat_map = {c["category_name"]: c["category_id"] for c in categories}

        container = ctk.CTkScrollableFrame(self, fg_color=Theme.SURFACE, corner_radius=12)
        container.pack(fill="both", expand=True, padx=16, pady=16)
        container.grid_columnconfigure(1, weight=1)

        fields = [
            ("medicine_name", "Medicine Name *"),
            ("barcode", "Barcode *"),
            ("active_ingredient", "Active Ingredient *"),
            ("manufacturer", "Manufacturer *"),
            ("selling_price", "Selling Price *"),
            ("min_stock_level", "Minimum Stock Level *"),
            ("storage_location", "Storage Location"),
        ]
        self._entries: dict[str, ctk.CTkEntry] = {}

        row_idx = 0
        for key, label in fields:
            ctk.CTkLabel(
                container,
                text=label,
                font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"),
                text_color=Theme.TEXT,
            ).grid(row=row_idx, column=0, sticky="w", padx=12, pady=8)
            entry = ctk.CTkEntry(container, height=34, fg_color=Theme.SURFACE_ALT, border_color=Theme.BORDER)
            entry.grid(row=row_idx, column=1, sticky="ew", padx=12, pady=8)
            if medicine and medicine.get(key) is not None:
                entry.insert(0, str(medicine[key]))
            elif key == "min_stock_level":
                entry.insert(0, str(services.settings.get_int("default_min_stock", 15)))
            self._entries[key] = entry
            row_idx += 1

        ctk.CTkLabel(
            container,
            text="Category *",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"),
            text_color=Theme.TEXT,
        ).grid(row=row_idx, column=0, sticky="w", padx=12, pady=8)
        cat_names = list(self._cat_map.keys())
        self.cat_combo = ctk.CTkComboBox(container, values=cat_names, height=34, state="readonly")
        self.cat_combo.grid(row=row_idx, column=1, sticky="ew", padx=12, pady=8)
        if medicine and medicine.get("category_name") in cat_names:
            self.cat_combo.set(medicine["category_name"])
        elif cat_names:
            self.cat_combo.set(cat_names[0])
        row_idx += 1

        ctk.CTkLabel(
            container,
            text="Status",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"),
            text_color=Theme.TEXT,
        ).grid(row=row_idx, column=0, sticky="w", padx=12, pady=8)
        self.status_combo = ctk.CTkComboBox(container, values=["Active", "Inactive"], height=34, state="readonly")
        self.status_combo.grid(row=row_idx, column=1, sticky="ew", padx=12, pady=8)
        self.status_combo.set(medicine.get("status", "Active") if medicine else "Active")
        row_idx += 1

        ctk.CTkLabel(
            container,
            text="Description",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"),
            text_color=Theme.TEXT,
        ).grid(row=row_idx, column=0, sticky="nw", padx=12, pady=8)
        self.desc_box = ctk.CTkTextbox(container, height=76, fg_color=Theme.SURFACE_ALT, border_width=1, border_color=Theme.BORDER)
        self.desc_box.grid(row=row_idx, column=1, sticky="ew", padx=12, pady=8)
        if medicine and medicine.get("description"):
            self.desc_box.insert("1.0", medicine["description"])
        row_idx += 1

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.pack(fill="x", padx=16, pady=(0, 14))
        ctk.CTkButton(
            btn_row,
            text="Cancel",
            width=100,
            fg_color="#E2E8F0",
            hover_color="#CBD5E1",
            text_color=Theme.TEXT,
            command=self.destroy,
        ).pack(side="right", padx=(8, 0))
        ctk.CTkButton(
            btn_row,
            text="Save Medicine",
            width=140,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=13, weight="bold"),
            command=self._save,
        ).pack(side="right")

    def _save(self) -> None:
        user = self.services.auth.current_user
        payload = {k: e.get() for k, e in self._entries.items()}
        payload["category_id"] = self._cat_map.get(self.cat_combo.get())
        payload["status"] = self.status_combo.get()
        payload["description"] = self.desc_box.get("1.0", "end").strip()

        try:
            if self.medicine:
                self.services.medicines.update_medicine(user, int(self.medicine["medicine_id"]), payload)
            else:
                self.services.medicines.create_medicine(user, payload)
        except Exception as exc:
            show_error("Validation / Save Error", str(exc))
            return

        self.services.notify_change()
        if self.on_saved:
            self.on_saved()
        self.destroy()


class MedicineDetailsDialog(ModalDialog):
    """Read-only detail modal displaying medicine attributes and all its batches."""

    def __init__(self, master: Any, services: ServiceContainer, medicine_id: int) -> None:
        super().__init__(master, title="Medicine Details & Batches", width=760, height=560)
        user = services.auth.current_user
        med = services.medicines.get_medicine(user, medicine_id)
        currency = services.settings.get_currency_symbol()

        info_card = ctk.CTkFrame(self, fg_color=Theme.SURFACE, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        info_card.pack(fill="x", padx=16, pady=(16, 10))
        info_card.grid_columnconfigure((1, 3), weight=1)

        pairs = [
            ("Medicine ID:", f"#{med['medicine_id']}", "Status:", med["status"]),
            ("Name:", med["medicine_name"], "Barcode:", med["barcode"]),
            ("Category:", med["category_name"], "Ingredient:", med["active_ingredient"]),
            ("Manufacturer:", med["manufacturer"], "Location:", med["storage_location"] or "-"),
            ("Selling Price:", f"{currency}{float(med['selling_price']):,.2f}", "Available Stock:", f"{med['current_stock_qty']} (Min: {med['min_stock_level']})"),
        ]
        for r, (l1, v1, l2, v2) in enumerate(pairs):
            ctk.CTkLabel(info_card, text=l1, font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"), text_color=Theme.TEXT_MUTED).grid(row=r, column=0, sticky="w", padx=12, pady=4)
            ctk.CTkLabel(info_card, text=str(v1), font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12), text_color=Theme.TEXT).grid(row=r, column=1, sticky="w", padx=8, pady=4)
            ctk.CTkLabel(info_card, text=l2, font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"), text_color=Theme.TEXT_MUTED).grid(row=r, column=2, sticky="w", padx=12, pady=4)
            ctk.CTkLabel(info_card, text=str(v2), font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12), text_color=Theme.TEXT).grid(row=r, column=3, sticky="w", padx=8, pady=4)

        ctk.CTkLabel(
            info_card,
            text=f"Description: {med.get('description') or 'N/A'}",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12),
            text_color=Theme.TEXT_MUTED,
            wraplength=700,
            anchor="w",
            justify="left",
        ).grid(row=len(pairs), column=0, columnspan=4, sticky="w", padx=12, pady=(4, 10))

        ctk.CTkLabel(
            self,
            text="Batches (Ordered by Earliest Expiry - FEFO)",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=13, weight="bold"),
            text_color=Theme.TEXT,
        ).pack(anchor="w", padx=16, pady=(4, 4))

        tbl = DataTable(
            self,
            columns=[
                ("batch_id", "ID", 50, "center"),
                ("batch_number", "Batch #", 120, "w"),
                ("quantity", "Qty", 65, "e"),
                ("purchase_price", "Buy Price", 80, "e"),
                ("selling_price", "Sell Price", 80, "e"),
                ("manufacturing_date", "Mfg Date", 95, "center"),
                ("expiry_date", "Expiry Date", 95, "center"),
                ("status", "Status", 80, "center"),
                ("supplier_name", "Supplier", 140, "w"),
            ],
            height=7,
        )
        tbl.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        tbl.set_rows(
            med["batches"],
            tag_fn=lambda b, idx: "danger" if b["status"] == "Expired" else ("muted" if b["quantity"] == 0 else ("even" if idx % 2 else "odd")),
            formatter=lambda col, val, _r: (
                f"{currency}{float(val):,.2f}" if col in ("purchase_price", "selling_price") else str(val or "-")
            ),
        )


class MedicinesView(ctk.CTkFrame):
    """Medicines search, filtering, sorting, and Admin CRUD interface."""

    def __init__(self, master: Any, services: ServiceContainer) -> None:
        super().__init__(master, fg_color=Theme.BG)
        self.services = services
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        user = self.services.auth.current_user
        self._can_manage = bool(user and user.has_permission(Permission.MANAGE_MEDICINES))
        self._categories: list[dict[str, Any]] = []

        # Toolbar
        toolbar = ctk.CTkFrame(self, fg_color=Theme.SURFACE, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        toolbar.grid_columnconfigure(0, weight=1)

        filters = ctk.CTkFrame(toolbar, fg_color="transparent")
        filters.grid(row=0, column=0, sticky="ew", padx=12, pady=10)

        self.search_entry = ctk.CTkEntry(
            filters,
            width=250,
            height=34,
            placeholder_text="Search name, barcode, ingredient...",
            fg_color=Theme.SURFACE_ALT,
            border_color=Theme.BORDER,
        )
        self.search_entry.pack(side="left", padx=(0, 8))
        self.search_entry.bind("<KeyRelease>", lambda _e: self.refresh())

        self.cat_filter = ctk.CTkComboBox(filters, width=155, height=34, values=["All Categories"], state="readonly", command=lambda _v: self.refresh())
        self.cat_filter.pack(side="left", padx=(0, 8))
        self.cat_filter.set("All Categories")

        self.stock_filter = ctk.CTkComboBox(
            filters,
            width=130,
            height=34,
            values=["All Stock", "In Stock", "Low Stock", "Out of Stock"],
            state="readonly",
            command=lambda _v: self.refresh(),
        )
        self.stock_filter.pack(side="left", padx=(0, 8))
        self.stock_filter.set("All Stock")

        self.status_filter = ctk.CTkComboBox(
            filters,
            width=110,
            height=34,
            values=["All", "Active", "Inactive"],
            state="readonly",
            command=lambda _v: self.refresh(),
        )
        self.status_filter.pack(side="left", padx=(0, 8))
        self.status_filter.set("All")

        self.sort_combo = ctk.CTkComboBox(
            filters,
            width=145,
            height=34,
            values=["Name (A-Z)", "Price (Low-High)", "Price (High-Low)", "Stock (Low-High)", "Newest First"],
            state="readonly",
            command=lambda _v: self.refresh(),
        )
        self.sort_combo.pack(side="left")
        self.sort_combo.set("Name (A-Z)")

        # Action bar
        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.grid(row=1, column=0, sticky="ew", pady=(0, 10))

        ctk.CTkButton(
            actions,
            text="View Details & Batches",
            height=34,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            command=self._view_details,
        ).pack(side="left", padx=(0, 8))

        if self._can_manage:
            ctk.CTkButton(
                actions,
                text="+ Add Medicine",
                height=34,
                fg_color=Theme.PRIMARY,
                hover_color=Theme.PRIMARY_HOVER,
                font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"),
                command=self._add_medicine,
            ).pack(side="left", padx=(0, 8))
            ctk.CTkButton(
                actions,
                text="Edit Selected",
                height=34,
                fg_color=Theme.SURFACE,
                hover_color="#E2E8F0",
                text_color=Theme.TEXT,
                border_width=1,
                border_color=Theme.BORDER,
                command=self._edit_medicine,
            ).pack(side="left", padx=(0, 8))
            ctk.CTkButton(
                actions,
                text="Toggle Active/Inactive",
                height=34,
                fg_color=Theme.WARNING_SOFT,
                hover_color="#FDE68A",
                text_color="#92400E",
                command=self._toggle_status,
            ).pack(side="left", padx=(0, 8))
            ctk.CTkButton(
                actions,
                text="Delete",
                height=34,
                fg_color=Theme.DANGER_SOFT,
                hover_color="#FECACA",
                text_color=Theme.DANGER,
                command=self._delete_medicine,
            ).pack(side="left")

        self.count_lbl = ctk.CTkLabel(
            actions,
            text="",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12),
            text_color=Theme.TEXT_MUTED,
        )
        self.count_lbl.pack(side="right")

        self.table = DataTable(
            self,
            columns=[
                ("medicine_id", "ID", 50, "center"),
                ("medicine_name", "Medicine Name", 210, "w"),
                ("barcode", "Barcode", 115, "center"),
                ("category_name", "Category", 120, "w"),
                ("active_ingredient", "Active Ingredient", 150, "w"),
                ("manufacturer", "Manufacturer", 115, "w"),
                ("selling_price", "Price", 80, "e"),
                ("current_stock_qty", "Stock", 70, "e"),
                ("min_stock_level", "Min", 55, "e"),
                ("storage_location", "Location", 85, "center"),
                ("status", "Status", 75, "center"),
            ],
            on_double_click=lambda _r: self._view_details(),
        )
        self.table.grid(row=2, column=0, sticky="nsew")

        self.refresh()

    def refresh(self) -> None:
        user = self.services.auth.current_user
        if not user:
            return
        self._categories = self.services.categories.list_categories(user)
        cat_names = ["All Categories"] + [c["category_name"] for c in self._categories]
        current_cat = self.cat_filter.get()
        self.cat_filter.configure(values=cat_names)
        if current_cat not in cat_names:
            self.cat_filter.set("All Categories")

        cat_id = None
        if self.cat_filter.get() != "All Categories":
            for c in self._categories:
                if c["category_name"] == self.cat_filter.get():
                    cat_id = int(c["category_id"])
                    break

        sort_choice = self.sort_combo.get()
        sort_map = {
            "Name (A-Z)": ("medicine_name", False),
            "Price (Low-High)": ("selling_price", False),
            "Price (High-Low)": ("selling_price", True),
            "Stock (Low-High)": ("current_stock_qty", False),
            "Newest First": ("medicine_id", True),
        }
        sort_by, sort_desc = sort_map.get(sort_choice, ("medicine_name", False))
        stock_f = self.stock_filter.get()
        stock_param = "All" if stock_f == "All Stock" else stock_f

        rows = self.services.medicines.list_medicines(
            user,
            search=self.search_entry.get(),
            category_id=cat_id,
            status=self.status_filter.get(),
            stock_filter=stock_param,
            sort_by=sort_by,
            sort_desc=sort_desc,
        )
        currency = self.services.settings.get_currency_symbol()

        def tag_fn(r: dict[str, Any], idx: int) -> str:
            if r["status"] == "Inactive":
                return "muted"
            if int(r["current_stock_qty"]) == 0:
                return "danger"
            if int(r["current_stock_qty"]) <= int(r["min_stock_level"]):
                return "warning"
            return "even" if idx % 2 else "odd"

        self.table.set_rows(
            rows,
            tag_fn=tag_fn,
            formatter=lambda col, val, _r: (
                f"{currency}{float(val):,.2f}" if col == "selling_price" else str(val or "-")
            ),
        )
        self.count_lbl.configure(text=f"Showing {len(rows)} medicine(s)")

    def _require_selected(self) -> dict[str, Any] | None:
        sel = self.table.get_selected()
        if not sel:
            show_info("Select Medicine", "Please select a medicine from the table first.")
            return None
        return sel

    def _view_details(self) -> None:
        sel = self._require_selected()
        if sel:
            MedicineDetailsDialog(self, self.services, int(sel["medicine_id"]))

    def _add_medicine(self) -> None:
        MedicineFormDialog(self, self.services, self._categories, medicine=None, on_saved=self.refresh)

    def _edit_medicine(self) -> None:
        sel = self._require_selected()
        if sel:
            MedicineFormDialog(self, self.services, self._categories, medicine=sel, on_saved=self.refresh)

    def _toggle_status(self) -> None:
        sel = self._require_selected()
        if not sel:
            return
        new_status = "Inactive" if sel["status"] == "Active" else "Active"
        if not ask_confirm("Confirm Status Change", f"Set '{sel['medicine_name']}' to {new_status}?"):
            return
        try:
            self.services.medicines.toggle_status(self.services.auth.current_user, int(sel["medicine_id"]), new_status)
            self.services.notify_change()
        except Exception as exc:
            show_error("Error", str(exc))

    def _delete_medicine(self) -> None:
        sel = self._require_selected()
        if not sel:
            return
        if not ask_confirm("Delete Medicine", f"Permanently delete '{sel['medicine_name']}'?"):
            return
        try:
            self.services.medicines.delete_medicine(self.services.auth.current_user, int(sel["medicine_id"]))
            self.services.notify_change()
        except Exception as exc:
            show_error("Cannot Delete", str(exc))
