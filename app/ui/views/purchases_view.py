"""Purchase order creation and reception view (Admin only)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import customtkinter as ctk

from app.services.container import ServiceContainer
from app.ui.theme import Theme
from app.ui.widgets.data_table import DataTable
from app.ui.widgets.dialogs import ModalDialog, ask_confirm, show_error, show_info


class PurchaseFormDialog(ModalDialog):
    """Modal dialog to create a Pending purchase order with multiple batch items."""

    def __init__(self, master: Any, services: ServiceContainer) -> None:
        super().__init__(master, title="Create Purchase Order", width=840, height=640)
        self.services = services
        self._items: list[dict[str, Any]] = []

        user = services.auth.current_user
        suppliers = services.suppliers.list_suppliers(user)
        medicines = services.medicines.list_medicines(user, status="Active", sort_by="medicine_name")

        self._sup_map = {f"{s['company_name']} ({s['supplier_name']})": s["supplier_id"] for s in suppliers}
        self._med_map = {f"{m['medicine_name']} ({m['barcode']})": m for m in medicines}

        top = ctk.CTkFrame(self, fg_color=Theme.SURFACE, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        top.pack(fill="x", padx=16, pady=(14, 8))
        top.grid_columnconfigure(1, weight=1)
        top.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(top, text="Supplier *", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold")).grid(row=0, column=0, sticky="w", padx=12, pady=10)
        sup_names = list(self._sup_map.keys())
        self.sup_combo = ctk.CTkComboBox(top, values=sup_names, height=34, state="readonly")
        self.sup_combo.grid(row=0, column=1, sticky="ew", padx=(0, 12), pady=10)
        if sup_names:
            self.sup_combo.set(sup_names[0])

        ctk.CTkLabel(top, text="Notes", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold")).grid(row=0, column=2, sticky="w", padx=12, pady=10)
        self.notes_entry = ctk.CTkEntry(top, height=34, placeholder_text="PO reference or delivery notes")
        self.notes_entry.grid(row=0, column=3, sticky="ew", padx=(0, 12), pady=10)

        # Item builder card
        item_card = ctk.CTkFrame(self, fg_color=Theme.SURFACE, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        item_card.pack(fill="x", padx=16, pady=(0, 8))
        item_card.grid_columnconfigure((0, 1, 2, 3), weight=1)

        ctk.CTkLabel(item_card, text="Medicine *", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=11, weight="bold")).grid(row=0, column=0, sticky="w", padx=10, pady=(8, 2))
        ctk.CTkLabel(item_card, text="Batch # *", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=11, weight="bold")).grid(row=0, column=1, sticky="w", padx=10, pady=(8, 2))
        ctk.CTkLabel(item_card, text="Qty *", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=11, weight="bold")).grid(row=0, column=2, sticky="w", padx=10, pady=(8, 2))
        ctk.CTkLabel(item_card, text="Buy Price *", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=11, weight="bold")).grid(row=0, column=3, sticky="w", padx=10, pady=(8, 2))

        med_names = list(self._med_map.keys())
        self.med_combo = ctk.CTkComboBox(item_card, values=med_names, height=32, state="readonly", command=self._on_med_select)
        self.med_combo.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 8))
        if med_names:
            self.med_combo.set(med_names[0])

        self.batch_entry = ctk.CTkEntry(item_card, height=32)
        self.batch_entry.insert(0, f"PO-{date.today().strftime('%m%d')}-01")
        self.batch_entry.grid(row=1, column=1, sticky="ew", padx=10, pady=(0, 8))

        self.qty_entry = ctk.CTkEntry(item_card, height=32)
        self.qty_entry.insert(0, "25")
        self.qty_entry.grid(row=1, column=2, sticky="ew", padx=10, pady=(0, 8))

        self.buy_entry = ctk.CTkEntry(item_card, height=32)
        self.buy_entry.grid(row=1, column=3, sticky="ew", padx=10, pady=(0, 8))

        ctk.CTkLabel(item_card, text="Sell Price *", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=11, weight="bold")).grid(row=2, column=0, sticky="w", padx=10, pady=(0, 2))
        ctk.CTkLabel(item_card, text="Mfg Date (YYYY-MM-DD) *", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=11, weight="bold")).grid(row=2, column=1, sticky="w", padx=10, pady=(0, 2))
        ctk.CTkLabel(item_card, text="Expiry Date (YYYY-MM-DD) *", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=11, weight="bold")).grid(row=2, column=2, sticky="w", padx=10, pady=(0, 2))

        self.sell_entry = ctk.CTkEntry(item_card, height=32)
        self.sell_entry.grid(row=3, column=0, sticky="ew", padx=10, pady=(0, 10))

        self.mfg_entry = ctk.CTkEntry(item_card, height=32)
        self.mfg_entry.insert(0, (date.today() - timedelta(days=15)).isoformat())
        self.mfg_entry.grid(row=3, column=1, sticky="ew", padx=10, pady=(0, 10))

        self.exp_entry = ctk.CTkEntry(item_card, height=32)
        self.exp_entry.insert(0, (date.today() + timedelta(days=420)).isoformat())
        self.exp_entry.grid(row=3, column=2, sticky="ew", padx=10, pady=(0, 10))

        ctk.CTkButton(
            item_card,
            text="+ Add Item",
            height=32,
            fg_color=Theme.SECONDARY,
            hover_color=Theme.SECONDARY_HOVER,
            command=self._add_item,
        ).grid(row=3, column=3, sticky="ew", padx=10, pady=(0, 10))

        if med_names:
            self._on_med_select(med_names[0])

        self.items_tbl = DataTable(
            self,
            columns=[
                ("medicine_name", "Medicine", 190, "w"),
                ("batch_number", "Batch #", 110, "w"),
                ("quantity", "Qty", 60, "e"),
                ("purchase_price", "Buy Price", 80, "e"),
                ("selling_price", "Sell Price", 80, "e"),
                ("expiry_date", "Expiry", 95, "center"),
                ("line_cost", "Line Cost", 85, "e"),
            ],
            height=6,
        )
        self.items_tbl.pack(fill="both", expand=True, padx=16, pady=(0, 10))

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=16, pady=(0, 14))

        ctk.CTkButton(footer, text="Remove Selected Item", height=34, fg_color=Theme.DANGER_SOFT, hover_color="#FECACA", text_color=Theme.DANGER, command=self._remove_item).pack(side="left")

        self.total_lbl = ctk.CTkLabel(footer, text="Order Total: $0.00", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=14, weight="bold"), text_color=Theme.TEXT)
        self.total_lbl.pack(side="left", padx=20)

        ctk.CTkButton(footer, text="Cancel", width=95, fg_color="#E2E8F0", hover_color="#CBD5E1", text_color=Theme.TEXT, command=self.destroy).pack(side="right", padx=(8, 0))
        ctk.CTkButton(footer, text="Save Purchase Order (Pending)", width=210, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=13, weight="bold"), command=self._save_order).pack(side="right")

    def _on_med_select(self, label: str) -> None:
        med = self._med_map.get(label)
        if not med:
            return
        sell = float(med["selling_price"])
        self.sell_entry.delete(0, "end")
        self.sell_entry.insert(0, f"{sell:.2f}")
        self.buy_entry.delete(0, "end")
        self.buy_entry.insert(0, f"{sell * 0.62:.2f}")

    def _add_item(self) -> None:
        med = self._med_map.get(self.med_combo.get())
        if not med:
            return
        try:
            qty = int(self.qty_entry.get())
            buy = float(self.buy_entry.get())
            sell = float(self.sell_entry.get())
            if qty <= 0 or buy < 0 or sell < 0:
                raise ValueError
        except ValueError:
            show_error("Invalid Item", "Enter valid positive quantity and non-negative prices.")
            return

        batch_no = self.batch_entry.get().strip()
        if not batch_no:
            show_error("Invalid Batch", "Batch number is required.")
            return

        self._items.append(
            {
                "medicine_id": int(med["medicine_id"]),
                "medicine_name": med["medicine_name"],
                "batch_number": batch_no,
                "quantity": qty,
                "purchase_price": round(buy, 2),
                "selling_price": round(sell, 2),
                "manufacturing_date": self.mfg_entry.get().strip(),
                "expiry_date": self.exp_entry.get().strip(),
                "line_cost": round(qty * buy, 2),
            }
        )
        self._refresh_items()

    def _remove_item(self) -> None:
        sel = self.items_tbl.get_selected()
        if not sel:
            return
        self._items = [
            it
            for it in self._items
            if not (it["medicine_id"] == sel["medicine_id"] and it["batch_number"] == sel["batch_number"])
        ]
        self._refresh_items()

    def _refresh_items(self) -> None:
        currency = self.services.settings.get_currency_symbol()
        self.items_tbl.set_rows(
            self._items,
            formatter=lambda col, val, _r: (
                f"{currency}{float(val):,.2f}" if col in ("purchase_price", "selling_price", "line_cost") else str(val)
            ),
        )
        total = sum(it["line_cost"] for it in self._items)
        self.total_lbl.configure(text=f"Order Total: {currency}{total:,.2f}")

    def _save_order(self) -> None:
        sup_id = self._sup_map.get(self.sup_combo.get())
        if not sup_id:
            show_error("Validation Error", "Please select a supplier.")
            return
        try:
            pid = self.services.purchases.create_purchase(
                self.services.auth.current_user,
                supplier_id=sup_id,
                items=self._items,
                notes=self.notes_entry.get(),
            )
        except Exception as exc:
            show_error("Purchase Error", str(exc))
            return

        self.services.notify_change()
        show_info(
            "Purchase Created",
            f"Purchase #{pid} saved as Pending.\nStock will increase once marked as Received.",
        )
        self.destroy()


class PurchaseDetailsDialog(ModalDialog):
    """Modal displaying purchase items and quick Receive button when Pending."""

    def __init__(self, master: Any, services: ServiceContainer, purchase_id: int) -> None:
        super().__init__(master, title=f"Purchase Order #{purchase_id}", width=760, height=500)
        self.services = services
        self.purchase_id = purchase_id

        data = services.purchases.get_purchase_details(services.auth.current_user, purchase_id)
        currency = services.settings.get_currency_symbol()

        info = ctk.CTkFrame(self, fg_color=Theme.SURFACE, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        info.pack(fill="x", padx=16, pady=(16, 10))
        info.grid_columnconfigure((1, 3), weight=1)

        pairs = [
            ("Purchase ID:", f"#{data['purchase_id']}", "Status:", data["status"]),
            ("Supplier:", data["supplier_company"], "Contact:", data["supplier_name"]),
            ("Order Date:", data["purchase_date"], "Received Date:", data["received_date"] or "-"),
            ("Total Cost:", f"{currency}{float(data['total_cost']):,.2f}", "Created By:", data["created_by"]),
        ]
        for r, (l1, v1, l2, v2) in enumerate(pairs):
            ctk.CTkLabel(info, text=l1, font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"), text_color=Theme.TEXT_MUTED).grid(row=r, column=0, sticky="w", padx=12, pady=4)
            ctk.CTkLabel(info, text=str(v1), font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12)).grid(row=r, column=1, sticky="w", padx=8, pady=4)
            ctk.CTkLabel(info, text=l2, font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"), text_color=Theme.TEXT_MUTED).grid(row=r, column=2, sticky="w", padx=12, pady=4)
            ctk.CTkLabel(info, text=str(v2), font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12)).grid(row=r, column=3, sticky="w", padx=8, pady=4)

        tbl = DataTable(
            self,
            columns=[
                ("medicine_name", "Medicine", 190, "w"),
                ("batch_number", "Batch #", 110, "w"),
                ("quantity", "Qty", 60, "e"),
                ("purchase_price", "Buy Price", 80, "e"),
                ("selling_price", "Sell Price", 80, "e"),
                ("manufacturing_date", "Mfg Date", 90, "center"),
                ("expiry_date", "Expiry Date", 90, "center"),
            ],
            height=8,
        )
        tbl.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        tbl.set_rows(
            data["items"],
            formatter=lambda col, val, _r: (
                f"{currency}{float(val):,.2f}" if col in ("purchase_price", "selling_price") else str(val)
            ),
        )

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=(0, 14))
        ctk.CTkButton(btns, text="Close", width=100, fg_color="#E2E8F0", hover_color="#CBD5E1", text_color=Theme.TEXT, command=self.destroy).pack(side="right")
        if data["status"] == "Pending":
            ctk.CTkButton(
                btns,
                text="Mark as Received & Add Stock",
                width=220,
                fg_color=Theme.PRIMARY,
                hover_color=Theme.PRIMARY_HOVER,
                font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=13, weight="bold"),
                command=self._mark_received,
            ).pack(side="right", padx=(0, 10))

    def _mark_received(self) -> None:
        try:
            self.services.purchases.mark_received(self.services.auth.current_user, self.purchase_id)
        except Exception as exc:
            show_error("Receive Error", str(exc))
            return
        self.services.notify_change()
        show_info("Purchase Received", f"Purchase #{self.purchase_id} received! Batches and stock updated.")
        self.destroy()


class PurchasesView(ctk.CTkFrame):
    """Admin purchase orders view."""

    def __init__(self, master: Any, services: ServiceContainer) -> None:
        super().__init__(master, fg_color=Theme.BG)
        self.services = services
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        bar = ctk.CTkFrame(self, fg_color=Theme.SURFACE, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))

        self.search_entry = ctk.CTkEntry(bar, width=250, height=34, placeholder_text="Search purchase ID, supplier, notes...")
        self.search_entry.pack(side="left", padx=10, pady=10)
        self.search_entry.bind("<KeyRelease>", lambda _e: self.refresh())

        self.status_filter = ctk.CTkComboBox(
            bar,
            width=135,
            height=34,
            values=["All", "Pending", "Received", "Cancelled"],
            state="readonly",
            command=lambda _v: self.refresh(),
        )
        self.status_filter.pack(side="left", pady=10)
        self.status_filter.set("All")

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.grid(row=1, column=0, sticky="ew", pady=(0, 10))

        ctk.CTkButton(btns, text="+ Create Purchase Order", height=34, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"), command=lambda: PurchaseFormDialog(self, self.services)).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="View Items", height=34, fg_color=Theme.SECONDARY, hover_color=Theme.SECONDARY_HOVER, command=self._view_details).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="✓ Mark as Received", height=34, fg_color="#059669", hover_color="#047857", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"), command=self._mark_received).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="Cancel Pending", height=34, fg_color=Theme.DANGER_SOFT, hover_color="#FECACA", text_color=Theme.DANGER, command=self._cancel_purchase).pack(side="left")

        self.table = DataTable(
            self,
            columns=[
                ("purchase_id", "PO #", 60, "center"),
                ("supplier_company", "Supplier Company", 200, "w"),
                ("supplier_name", "Contact", 130, "w"),
                ("item_count", "Lines", 55, "center"),
                ("total_units", "Units", 65, "e"),
                ("total_cost", "Total Cost", 95, "e"),
                ("status", "Status", 90, "center"),
                ("purchase_date", "Created Date", 140, "center"),
                ("received_date", "Received Date", 140, "center"),
                ("notes", "Notes", 180, "w"),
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
        rows = self.services.purchases.list_purchases(
            user, status=self.status_filter.get(), search=self.search_entry.get()
        )
        self.table.set_rows(
            rows,
            tag_fn=lambda r, idx: (
                "warning" if r["status"] == "Pending" else ("success" if r["status"] == "Received" else "muted")
            ),
            formatter=lambda col, val, _r: (
                f"{currency}{float(val):,.2f}" if col == "total_cost" else str(val or "-")
            ),
        )

    def _view_details(self) -> None:
        sel = self.table.get_selected()
        if not sel:
            show_info("Select Purchase", "Select a purchase order first.")
            return
        PurchaseDetailsDialog(self, self.services, int(sel["purchase_id"]))

    def _mark_received(self) -> None:
        sel = self.table.get_selected()
        if not sel:
            show_info("Select Purchase", "Select a Pending purchase order to mark as received.")
            return
        if sel["status"] != "Pending":
            show_info("Status Check", f"Purchase #{sel['purchase_id']} is already '{sel['status']}'.")
            return
        if not ask_confirm(
            "Receive Purchase",
            f"Mark Purchase #{sel['purchase_id']} from {sel['supplier_company']} as Received and add its batches to inventory?",
        ):
            return
        try:
            self.services.purchases.mark_received(self.services.auth.current_user, int(sel["purchase_id"]))
            self.services.notify_change()
            show_info("Received", f"Purchase #{sel['purchase_id']} received and inventory updated.")
        except Exception as exc:
            show_error("Error", str(exc))

    def _cancel_purchase(self) -> None:
        sel = self.table.get_selected()
        if not sel:
            show_info("Select Purchase", "Select a Pending purchase order to cancel.")
            return
        if not ask_confirm("Cancel Purchase", f"Cancel Pending Purchase #{sel['purchase_id']}?"):
            return
        try:
            self.services.purchases.cancel_purchase(self.services.auth.current_user, int(sel["purchase_id"]))
            self.services.notify_change()
        except Exception as exc:
            show_error("Cannot Cancel", str(exc))
