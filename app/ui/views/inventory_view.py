"""Inventory, Batch & Expiry, and Stock Movement management view (Admin)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import customtkinter as ctk

from app.auth.permissions import Permission
from app.services.container import ServiceContainer
from app.ui.theme import Theme
from app.ui.widgets.data_table import DataTable
from app.ui.widgets.dialogs import ModalDialog, show_error, show_info


class BatchFormDialog(ModalDialog):
    """Modal dialog for adding or editing a medicine batch."""

    def __init__(
        self,
        master: Any,
        services: ServiceContainer,
        batch: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(master, title="Edit Batch" if batch else "Add New Batch", width=520, height=560)
        self.services = services
        self.batch = batch

        user = services.auth.current_user
        meds = services.medicines.list_medicines(user, status="Active", sort_by="medicine_name")
        sups = services.suppliers.list_suppliers(user)
        self._med_map = {f"{m['medicine_name']} ({m['barcode']})": m for m in meds}
        self._sup_map = {"Direct / N/A": None}
        for s in sups:
            self._sup_map[s["company_name"]] = s["supplier_id"]

        form = ctk.CTkScrollableFrame(self, fg_color=Theme.SURFACE, corner_radius=12)
        form.pack(fill="both", expand=True, padx=16, pady=16)
        form.grid_columnconfigure(1, weight=1)

        row = 0
        ctk.CTkLabel(form, text="Medicine *", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold")).grid(row=row, column=0, sticky="w", padx=12, pady=8)
        med_labels = list(self._med_map.keys())
        self.med_combo = ctk.CTkComboBox(
            form,
            values=med_labels or ["No active medicines"],
            height=34,
            state="disabled" if batch else "readonly",
            command=self._on_med_change,
        )
        self.med_combo.grid(row=row, column=1, sticky="ew", padx=12, pady=8)
        if batch:
            for lbl, m in self._med_map.items():
                if int(m["medicine_id"]) == int(batch["medicine_id"]):
                    self.med_combo.set(lbl)
                    break
        elif med_labels:
            self.med_combo.set(med_labels[0])
        row += 1

        defaults = {
            "batch_number": batch["batch_number"] if batch else f"BCH-{date.today().strftime('%y%m%d')}-01",
            "purchase_price": str(batch["purchase_price"]) if batch else "",
            "selling_price": str(batch["selling_price"]) if batch else "",
            "quantity": str(batch["quantity"]) if batch else "20",
            "manufacturing_date": batch["manufacturing_date"] if batch else (date.today() - timedelta(days=30)).isoformat(),
            "expiry_date": batch["expiry_date"] if batch else (date.today() + timedelta(days=365)).isoformat(),
        }
        self._entries: dict[str, ctk.CTkEntry] = {}
        labels = [
            ("batch_number", "Batch Number *"),
            ("purchase_price", "Purchase Price *"),
            ("selling_price", "Selling Price *"),
            ("quantity", "Quantity *" + (" (use Adjust Stock to change)" if batch else "")),
            ("manufacturing_date", "Mfg Date (YYYY-MM-DD) *"),
            ("expiry_date", "Expiry Date (YYYY-MM-DD) *"),
        ]
        for key, lbl in labels:
            ctk.CTkLabel(form, text=lbl, font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold")).grid(row=row, column=0, sticky="w", padx=12, pady=8)
            ent = ctk.CTkEntry(form, height=34, fg_color=Theme.SURFACE_ALT, border_color=Theme.BORDER)
            ent.grid(row=row, column=1, sticky="ew", padx=12, pady=8)
            ent.insert(0, defaults[key])
            if batch and key == "quantity":
                ent.configure(state="disabled")
            self._entries[key] = ent
            row += 1

        if not batch and med_labels:
            self._on_med_change(med_labels[0])

        ctk.CTkLabel(form, text="Supplier", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold")).grid(row=row, column=0, sticky="w", padx=12, pady=8)
        sup_names = list(self._sup_map.keys())
        self.sup_combo = ctk.CTkComboBox(form, values=sup_names, height=34, state="readonly")
        self.sup_combo.grid(row=row, column=1, sticky="ew", padx=12, pady=8)
        if batch and batch.get("supplier_name") in sup_names:
            self.sup_combo.set(batch["supplier_name"])
        else:
            self.sup_combo.set("Direct / N/A")

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=(0, 14))
        ctk.CTkButton(btns, text="Cancel", width=100, fg_color="#E2E8F0", hover_color="#CBD5E1", text_color=Theme.TEXT, command=self.destroy).pack(side="right", padx=(8, 0))
        ctk.CTkButton(btns, text="Save Batch", width=140, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=13, weight="bold"), command=self._save).pack(side="right")

    def _on_med_change(self, label: str) -> None:
        med = self._med_map.get(label)
        if not med or self.batch:
            return
        sell = float(med["selling_price"])
        self._entries["selling_price"].delete(0, "end")
        self._entries["selling_price"].insert(0, f"{sell:.2f}")
        self._entries["purchase_price"].delete(0, "end")
        self._entries["purchase_price"].insert(0, f"{sell * 0.62:.2f}")

    def _save(self) -> None:
        user = self.services.auth.current_user
        payload = {k: e.get() for k, e in self._entries.items()}
        payload["supplier_id"] = self._sup_map.get(self.sup_combo.get())
        try:
            if self.batch:
                self.services.inventory.update_batch(user, int(self.batch["batch_id"]), payload)
            else:
                med = self._med_map.get(self.med_combo.get())
                if not med:
                    raise ValueError("Please select a medicine.")
                payload["medicine_id"] = med["medicine_id"]
                self.services.inventory.add_batch(user, payload)
        except Exception as exc:
            show_error("Batch Error", str(exc))
            return

        self.services.notify_change()
        self.destroy()


class StockAdjustDialog(ModalDialog):
    """Modal dialog for adding or removing stock on a batch with audit reason."""

    def __init__(self, master: Any, services: ServiceContainer, batch: dict[str, Any]) -> None:
        super().__init__(master, title="Adjust Batch Stock", width=460, height=390)
        self.services = services
        self.batch = batch

        card = ctk.CTkFrame(self, fg_color=Theme.SURFACE, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        card.pack(fill="both", expand=True, padx=16, pady=16)
        card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(card, text=batch["medicine_name"], font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=15, weight="bold"), text_color=Theme.TEXT).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(14, 2))
        ctk.CTkLabel(card, text=f"Batch: {batch['batch_number']}  |  Current Qty: {batch['quantity']}  |  Exp: {batch['expiry_date']}", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12), text_color=Theme.TEXT_MUTED).grid(row=1, column=0, columnspan=2, sticky="w", padx=14, pady=(0, 14))

        ctk.CTkLabel(card, text="Operation", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold")).grid(row=2, column=0, sticky="w", padx=14, pady=8)
        self.op_combo = ctk.CTkComboBox(card, values=["Add Stock (+)", "Remove Stock (-)"], state="readonly", height=34)
        self.op_combo.grid(row=2, column=1, sticky="ew", padx=14, pady=8)
        self.op_combo.set("Remove Stock (-)" if batch["expiry_state"] == "Expired" else "Add Stock (+)")

        ctk.CTkLabel(card, text="Quantity *", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold")).grid(row=3, column=0, sticky="w", padx=14, pady=8)
        self.qty_entry = ctk.CTkEntry(card, height=34, placeholder_text="Positive whole number")
        self.qty_entry.grid(row=3, column=1, sticky="ew", padx=14, pady=8)

        ctk.CTkLabel(card, text="Reason / Notes *", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold")).grid(row=4, column=0, sticky="nw", padx=14, pady=8)
        self.notes_entry = ctk.CTkEntry(card, height=34, placeholder_text="e.g. Damaged units, Cycle count, Restock")
        self.notes_entry.grid(row=4, column=1, sticky="ew", padx=14, pady=8)

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=(0, 14))
        ctk.CTkButton(btns, text="Cancel", width=100, fg_color="#E2E8F0", hover_color="#CBD5E1", text_color=Theme.TEXT, command=self.destroy).pack(side="right", padx=(8, 0))
        ctk.CTkButton(btns, text="Apply Adjustment", width=150, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=13, weight="bold"), command=self._apply).pack(side="right")

    def _apply(self) -> None:
        try:
            qty = int(self.qty_entry.get())
            if qty <= 0:
                raise ValueError
        except ValueError:
            show_error("Invalid Quantity", "Enter a positive whole number for quantity.")
            return

        delta = qty if self.op_combo.get().startswith("Add") else -qty
        try:
            self.services.inventory.adjust_stock(
                self.services.auth.current_user,
                int(self.batch["batch_id"]),
                delta,
                self.notes_entry.get(),
            )
        except Exception as exc:
            show_error("Adjustment Failed", str(exc))
            return

        self.services.notify_change()
        self.destroy()


class InventoryView(ctk.CTkFrame):
    """Admin inventory, batches, expiry tracking, and stock movement history."""

    def __init__(self, master: Any, services: ServiceContainer) -> None:
        super().__init__(master, fg_color=Theme.BG)
        self.services = services
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.tabs = ctk.CTkTabview(
            self,
            fg_color=Theme.BG,
            segmented_button_fg_color=Theme.SURFACE,
            segmented_button_selected_color=Theme.PRIMARY,
            segmented_button_selected_hover_color=Theme.PRIMARY_HOVER,
            segmented_button_unselected_color=Theme.SURFACE,
            segmented_button_unselected_hover_color="#E2E8F0",
            text_color=Theme.TEXT,
        )
        self.tabs.grid(row=0, column=0, sticky="nsew")

        tab_batches = self.tabs.add("Batches & Expiry")
        tab_alerts = self.tabs.add("Low Stock & Expired Alerts")
        tab_movements = self.tabs.add("Stock Movements History")

        self._build_batches_tab(tab_batches)
        self._build_alerts_tab(tab_alerts)
        self._build_movements_tab(tab_movements)
        self.refresh()

    def _build_batches_tab(self, parent: ctk.CTkFrame) -> None:
        parent.grid_rowconfigure(2, weight=1)
        parent.grid_columnconfigure(0, weight=1)

        bar = ctk.CTkFrame(parent, fg_color=Theme.SURFACE, corner_radius=10, border_width=1, border_color=Theme.BORDER)
        bar.grid(row=0, column=0, sticky="ew", pady=(6, 8))

        self.batch_search = ctk.CTkEntry(bar, width=250, height=34, placeholder_text="Search medicine, batch #, barcode...")
        self.batch_search.pack(side="left", padx=10, pady=10)
        self.batch_search.bind("<KeyRelease>", lambda _e: self.refresh())

        self.batch_filter = ctk.CTkComboBox(
            bar,
            width=155,
            height=34,
            values=["All", "Active", "Expiring Soon", "Expired", "Depleted"],
            state="readonly",
            command=lambda _v: self.refresh(),
        )
        self.batch_filter.pack(side="left", padx=(0, 8), pady=10)
        self.batch_filter.set("All")

        btns = ctk.CTkFrame(parent, fg_color="transparent")
        btns.grid(row=1, column=0, sticky="ew", pady=(0, 8))

        ctk.CTkButton(btns, text="+ Add Batch", height=34, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"), command=lambda: BatchFormDialog(self, self.services)).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="Edit Selected Batch", height=34, fg_color=Theme.SURFACE, hover_color="#E2E8F0", text_color=Theme.TEXT, border_width=1, border_color=Theme.BORDER, command=self._edit_batch).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="± Adjust Stock", height=34, fg_color=Theme.SECONDARY, hover_color=Theme.SECONDARY_HOVER, command=self._adjust_stock).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="Sync Expiry Status", height=34, fg_color=Theme.WARNING_SOFT, hover_color="#FDE68A", text_color="#92400E", command=self._sync_expiry).pack(side="left")

        self.batches_tbl = DataTable(
            parent,
            columns=[
                ("batch_id", "ID", 50, "center"),
                ("medicine_name", "Medicine", 200, "w"),
                ("batch_number", "Batch #", 120, "w"),
                ("quantity", "Qty", 65, "e"),
                ("purchase_price", "Buy Price", 80, "e"),
                ("selling_price", "Sell Price", 80, "e"),
                ("manufacturing_date", "Mfg Date", 95, "center"),
                ("expiry_date", "Expiry Date", 95, "center"),
                ("expiry_state", "Condition", 105, "center"),
                ("supplier_name", "Supplier", 145, "w"),
            ],
            on_double_click=lambda _r: self._adjust_stock(),
        )
        self.batches_tbl.grid(row=2, column=0, sticky="nsew")

    def _build_alerts_tab(self, parent: ctk.CTkFrame) -> None:
        parent.grid_rowconfigure(1, weight=1)
        parent.grid_columnconfigure((0, 1), weight=1, uniform="inv_alert")

        ctk.CTkLabel(parent, text="Low & Out-of-Stock Medicines", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=14, weight="bold"), text_color=Theme.TEXT).grid(row=0, column=0, sticky="w", padx=6, pady=(8, 4))
        ctk.CTkLabel(parent, text="Expired & Expiring Soon Batches", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=14, weight="bold"), text_color=Theme.TEXT).grid(row=0, column=1, sticky="w", padx=6, pady=(8, 4))

        self.low_tbl = DataTable(
            parent,
            columns=[
                ("medicine_id", "ID", 45, "center"),
                ("medicine_name", "Medicine", 190, "w"),
                ("current_stock_qty", "Stock", 65, "e"),
                ("min_stock_level", "Min", 55, "e"),
                ("storage_location", "Location", 85, "center"),
            ],
        )
        self.low_tbl.grid(row=1, column=0, sticky="nsew", padx=(0, 6), pady=(0, 6))

        self.exp_tbl = DataTable(
            parent,
            columns=[
                ("medicine_name", "Medicine", 170, "w"),
                ("batch_number", "Batch #", 110, "w"),
                ("quantity", "Qty", 55, "e"),
                ("expiry_date", "Expiry", 90, "center"),
                ("expiry_state", "State", 100, "center"),
            ],
        )
        self.exp_tbl.grid(row=1, column=1, sticky="nsew", padx=(6, 0), pady=(0, 6))

    def _build_movements_tab(self, parent: ctk.CTkFrame) -> None:
        parent.grid_rowconfigure(1, weight=1)
        parent.grid_columnconfigure(0, weight=1)

        bar = ctk.CTkFrame(parent, fg_color=Theme.SURFACE, corner_radius=10, border_width=1, border_color=Theme.BORDER)
        bar.grid(row=0, column=0, sticky="ew", pady=(6, 8))

        self.mov_search = ctk.CTkEntry(bar, width=260, height=34, placeholder_text="Search medicine, batch, user, notes...")
        self.mov_search.pack(side="left", padx=10, pady=10)
        self.mov_search.bind("<KeyRelease>", lambda _e: self.refresh())

        self.mov_type = ctk.CTkComboBox(
            bar,
            width=150,
            height=34,
            values=["All", "Purchase", "Sale", "Return", "Adjustment"],
            state="readonly",
            command=lambda _v: self.refresh(),
        )
        self.mov_type.pack(side="left", padx=(0, 8), pady=10)
        self.mov_type.set("All")

        self.mov_tbl = DataTable(
            parent,
            columns=[
                ("movement_id", "ID", 50, "center"),
                ("medicine_name", "Medicine", 180, "w"),
                ("batch_number", "Batch #", 105, "w"),
                ("movement_type", "Type", 90, "center"),
                ("previous_quantity", "Prev", 60, "e"),
                ("quantity_changed", "Delta", 65, "e"),
                ("new_quantity", "New Qty", 70, "e"),
                ("performed_by", "User", 85, "w"),
                ("movement_date", "Date & Time", 145, "center"),
                ("notes", "Notes", 220, "w"),
            ],
        )
        self.mov_tbl.grid(row=1, column=0, sticky="nsew")

    def refresh(self) -> None:
        user = self.services.auth.current_user
        if not user or not user.has_permission(Permission.VIEW_INVENTORY):
            return
        currency = self.services.settings.get_currency_symbol()
        warn_days = self.services.settings.get_int("expiry_warning_days", 30)

        batches = self.services.inventory.list_batches(
            user,
            filter_mode=self.batch_filter.get(),
            search=self.batch_search.get(),
            expiry_days=warn_days,
        )

        def b_tag(b: dict[str, Any], idx: int) -> str:
            if b["expiry_state"] == "Expired":
                return "danger"
            if b["expiry_state"] == "Expiring Soon":
                return "warning"
            if b["expiry_state"] == "Depleted":
                return "muted"
            return "even" if idx % 2 else "odd"

        self.batches_tbl.set_rows(
            batches,
            tag_fn=b_tag,
            formatter=lambda col, val, _r: (
                f"{currency}{float(val):,.2f}" if col in ("purchase_price", "selling_price") else str(val or "-")
            ),
        )

        # Alerts tab
        low = self.services.medicines.list_medicines(user, status="Active", stock_filter="Low Stock", sort_by="current_stock_qty")
        oos = self.services.medicines.list_medicines(user, status="Active", stock_filter="Out of Stock", sort_by="medicine_name")
        self.low_tbl.set_rows(
            oos + low,
            tag_fn=lambda r, _i: "danger" if int(r["current_stock_qty"]) == 0 else "warning",
        )

        exp_all = self.services.inventory.list_batches(user, filter_mode="Expired", expiry_days=warn_days) + \
                  self.services.inventory.list_batches(user, filter_mode="Expiring Soon", expiry_days=warn_days)
        self.exp_tbl.set_rows(
            [b for b in exp_all if int(b["quantity"]) > 0],
            tag_fn=lambda b, _i: "danger" if b["expiry_state"] == "Expired" else "warning",
        )

        # Movements tab
        movs = self.services.inventory.list_stock_movements(
            user,
            movement_type=self.mov_type.get(),
            search=self.mov_search.get(),
        )
        self.mov_tbl.set_rows(
            movs,
            tag_fn=lambda r, _i: "success" if int(r["quantity_changed"]) > 0 else ("danger" if r["movement_type"] == "Sale" else "warning"),
            formatter=lambda col, val, _r: (
                f"{int(val):+d}" if col == "quantity_changed" else str(val or "-")
            ),
        )

    def _edit_batch(self) -> None:
        sel = self.batches_tbl.get_selected()
        if not sel:
            show_info("Select Batch", "Please select a batch to edit.")
            return
        BatchFormDialog(self, self.services, batch=sel)

    def _adjust_stock(self) -> None:
        sel = self.batches_tbl.get_selected()
        if not sel:
            show_info("Select Batch", "Please select a batch to adjust stock.")
            return
        StockAdjustDialog(self, self.services, sel)

    def _sync_expiry(self) -> None:
        try:
            self.services.inventory.refresh_expiry_states(self.services.auth.current_user)
            self.services.notify_change()
            show_info("Inventory Synced", "Batch expiration statuses and available stock quantities have been synchronized.")
        except Exception as exc:
            show_error("Sync Error", str(exc))
