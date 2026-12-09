"""POS-style Sales interface (no invoices/payments) and Sales History view."""

from __future__ import annotations

from typing import Any

import customtkinter as ctk

from app.auth.permissions import Permission, require_permission
from app.services.container import ServiceContainer
from app.ui.theme import Theme
from app.ui.widgets.data_table import DataTable
from app.ui.widgets.dialogs import ModalDialog, ask_confirm, show_error, show_info


class CustomerInfoPopup(ModalDialog):
    """Read-only popup showing customer details and purchase history."""

    def __init__(
        self,
        master: Any,
        customer: dict[str, Any],
        history: list[dict[str, Any]],
        currency: str = "$",
    ) -> None:
        super().__init__(master, title=f"Customer Info — {customer['full_name']}", width=640, height=440)

        card = ctk.CTkFrame(self, fg_color=Theme.SURFACE, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        card.pack(fill="x", padx=16, pady=(16, 10))
        card.grid_columnconfigure(1, weight=1)

        rows = [
            ("Customer ID:", f"#{customer['customer_id']}"),
            ("Full Name:", customer["full_name"]),
            ("Phone:", customer["phone_number"]),
            ("Address:", customer.get("address") or "-"),
            ("Notes:", customer.get("notes") or "-"),
        ]
        for r, (lbl, val) in enumerate(rows):
            ctk.CTkLabel(card, text=lbl, font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"), text_color=Theme.TEXT_MUTED).grid(row=r, column=0, sticky="w", padx=12, pady=4)
            ctk.CTkLabel(card, text=str(val), font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12), wraplength=460, anchor="w", justify="left").grid(row=r, column=1, sticky="w", padx=8, pady=4)

        ctk.CTkLabel(self, text="Purchase History", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=13, weight="bold")).pack(anchor="w", padx=16, pady=(4, 4))
        tbl = DataTable(
            self,
            columns=[
                ("sale_id", "Sale ID", 65, "center"),
                ("sale_date", "Date/Time", 130, "center"),
                ("items_summary", "Medicines", 260, "w"),
                ("total_amount", "Total", 80, "e"),
                ("status", "Status", 80, "center"),
            ],
            height=6,
        )
        tbl.pack(fill="both", expand=True, padx=16, pady=(0, 14))
        tbl.set_rows(
            history,
            formatter=lambda col, val, _r: f"{currency}{float(val):,.2f}" if col == "total_amount" else str(val or "-"),
        )


class NewSalePanel(ctk.CTkFrame):
    """POS-style medicine dispensing screen without invoices or payment processing."""

    def __init__(self, master: Any, services: ServiceContainer) -> None:
        super().__init__(master, fg_color=Theme.BG)
        self.services = services
        require_permission(services.auth.current_user, Permission.CREATE_SALE)

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=3)
        self.grid_columnconfigure(1, weight=2)

        self._cart: dict[int, dict[str, Any]] = {}
        self._customers_map: dict[str, dict[str, Any] | None] = {"Walk-in Customer (Optional)": None}

        # Left side: Search + Available Medicines
        left = ctk.CTkFrame(self, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left.grid_rowconfigure(1, weight=1)
        left.grid_columnconfigure(0, weight=1)

        search_card = ctk.CTkFrame(left, fg_color=Theme.SURFACE, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        search_card.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        search_card.grid_columnconfigure(0, weight=1)
        search_card.grid_columnconfigure(1, weight=1)

        self.med_search_entry = ctk.CTkEntry(
            search_card,
            height=36,
            placeholder_text="Search medicine by name or ingredient...",
            fg_color=Theme.SURFACE_ALT,
            border_color=Theme.BORDER,
        )
        self.med_search_entry.grid(row=0, column=0, sticky="ew", padx=(12, 6), pady=10)
        self.med_search_entry.bind("<KeyRelease>", lambda _e: self.refresh_catalog())

        self.barcode_entry = ctk.CTkEntry(
            search_card,
            height=36,
            placeholder_text="Scan / Enter Barcode + Enter to add...",
            fg_color=Theme.SURFACE_ALT,
            border_color=Theme.BORDER,
        )
        self.barcode_entry.grid(row=0, column=1, sticky="ew", padx=(6, 12), pady=10)
        self.barcode_entry.bind("<Return>", self._add_by_barcode)

        add_bar = ctk.CTkFrame(search_card, fg_color="transparent")
        add_bar.grid(row=1, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 10))
        ctk.CTkLabel(add_bar, text="Qty to Add:", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold")).pack(side="left", padx=(0, 6))
        self.add_qty_entry = ctk.CTkEntry(add_bar, width=65, height=32)
        self.add_qty_entry.insert(0, "1")
        self.add_qty_entry.pack(side="left", padx=(0, 10))
        ctk.CTkButton(
            add_bar,
            text="+ Add Selected Medicine",
            height=32,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"),
            command=self._add_selected_medicine,
        ).pack(side="left")
        ctk.CTkLabel(
            add_bar,
            text="Tip: Double-click any medicine row to add 1 unit",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=11),
            text_color=Theme.TEXT_MUTED,
        ).pack(side="right")

        self.catalog_tbl = DataTable(
            left,
            columns=[
                ("medicine_id", "ID", 45, "center"),
                ("medicine_name", "Medicine Name", 200, "w"),
                ("barcode", "Barcode", 110, "center"),
                ("category_name", "Category", 110, "w"),
                ("selling_price", "Price", 75, "e"),
                ("current_stock_qty", "Available", 75, "e"),
                ("storage_location", "Shelf", 80, "center"),
            ],
            on_double_click=lambda _r: self._add_selected_medicine(qty_override=1),
        )
        self.catalog_tbl.grid(row=1, column=0, sticky="nsew")

        # Right side: Current Sale Cart
        right = ctk.CTkFrame(self, fg_color=Theme.SURFACE, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        right.grid_rowconfigure(2, weight=1)
        right.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            right,
            text="Current Sale Selection",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=15, weight="bold"),
            text_color=Theme.TEXT,
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(12, 6))

        # Optional customer row
        cust_row = ctk.CTkFrame(right, fg_color="transparent")
        cust_row.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 8))
        cust_row.grid_columnconfigure(0, weight=1)

        self.customer_combo = ctk.CTkComboBox(
            cust_row,
            values=["Walk-in Customer (Optional)"],
            height=34,
            state="readonly",
        )
        self.customer_combo.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.customer_combo.set("Walk-in Customer (Optional)")

        ctk.CTkButton(
            cust_row,
            text="Info",
            width=60,
            height=34,
            fg_color=Theme.SECONDARY_SOFT,
            hover_color="#DBEAFE",
            text_color=Theme.SECONDARY,
            command=self._show_customer_info,
        ).grid(row=0, column=1)

        self.cart_tbl = DataTable(
            right,
            columns=[
                ("medicine_name", "Medicine", 155, "w"),
                ("quantity", "Qty", 50, "center"),
                ("selling_price", "Price", 70, "e"),
                ("subtotal", "Subtotal", 80, "e"),
            ],
            height=10,
        )
        self.cart_tbl.grid(row=2, column=0, sticky="nsew", padx=12, pady=(0, 8))

        # Quantity adjustment controls
        qty_ctrl = ctk.CTkFrame(right, fg_color="transparent")
        qty_ctrl.grid(row=3, column=0, sticky="ew", padx=14, pady=(0, 8))
        ctk.CTkButton(qty_ctrl, text="-1", width=44, height=30, fg_color="#E2E8F0", hover_color="#CBD5E1", text_color=Theme.TEXT, command=lambda: self._step_cart_qty(-1)).pack(side="left", padx=(0, 4))
        ctk.CTkButton(qty_ctrl, text="+1", width=44, height=30, fg_color="#E2E8F0", hover_color="#CBD5E1", text_color=Theme.TEXT, command=lambda: self._step_cart_qty(1)).pack(side="left", padx=(0, 6))
        self.set_qty_entry = ctk.CTkEntry(qty_ctrl, width=55, height=30, placeholder_text="Qty")
        self.set_qty_entry.pack(side="left", padx=(0, 4))
        ctk.CTkButton(qty_ctrl, text="Set Qty", width=65, height=30, fg_color=Theme.SECONDARY, hover_color=Theme.SECONDARY_HOVER, command=self._set_cart_qty).pack(side="left", padx=(0, 6))
        ctk.CTkButton(qty_ctrl, text="Remove", width=75, height=30, fg_color=Theme.DANGER_SOFT, hover_color="#FECACA", text_color=Theme.DANGER, command=self._remove_cart_item).pack(side="right")

        self.notes_entry = ctk.CTkEntry(right, height=32, placeholder_text="Optional sale note...")
        self.notes_entry.grid(row=4, column=0, sticky="ew", padx=14, pady=(0, 8))

        # Informational Total display + Confirm Sale
        summary = ctk.CTkFrame(right, fg_color=Theme.SURFACE_ALT, corner_radius=10, border_width=1, border_color=Theme.BORDER)
        summary.grid(row=5, column=0, sticky="ew", padx=14, pady=(0, 10))
        summary.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            summary,
            text="Total Value (Informational Only · FEFO Auto-Batch)",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=11),
            text_color=Theme.TEXT_MUTED,
        ).grid(row=0, column=0, sticky="w", padx=12, pady=(8, 0))
        self.total_lbl = ctk.CTkLabel(
            summary,
            text="$0.00",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=22, weight="bold"),
            text_color=Theme.PRIMARY_HOVER,
        )
        self.total_lbl.grid(row=1, column=0, sticky="w", padx=12, pady=(0, 8))

        btn_footer = ctk.CTkFrame(right, fg_color="transparent")
        btn_footer.grid(row=6, column=0, sticky="ew", padx=14, pady=(0, 14))
        btn_footer.grid_columnconfigure(1, weight=1)

        ctk.CTkButton(
            btn_footer,
            text="Clear",
            width=85,
            height=40,
            fg_color="#E2E8F0",
            hover_color="#CBD5E1",
            text_color=Theme.TEXT,
            command=self._clear_cart,
        ).grid(row=0, column=0, padx=(0, 8))

        ctk.CTkButton(
            btn_footer,
            text="Confirm Sale",
            height=40,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=14, weight="bold"),
            command=self._confirm_sale,
        ).grid(row=0, column=1, sticky="ew")

        self.refresh()

    def refresh(self) -> None:
        self.refresh_catalog()
        self._refresh_customers()
        self._refresh_cart_table()

    def refresh_catalog(self) -> None:
        user = self.services.auth.current_user
        if not user:
            return
        rows = self.services.medicines.list_medicines(
            user, search=self.med_search_entry.get(), status="Active", sort_by="medicine_name"
        )
        currency = self.services.settings.get_currency_symbol()
        self.catalog_tbl.set_rows(
            rows,
            tag_fn=lambda r, idx: (
                "danger"
                if int(r["current_stock_qty"]) == 0
                else ("warning" if int(r["current_stock_qty"]) <= int(r["min_stock_level"]) else ("even" if idx % 2 else "odd"))
            ),
            formatter=lambda col, val, _r: f"{currency}{float(val):,.2f}" if col == "selling_price" else str(val or "-"),
        )

    def _refresh_customers(self) -> None:
        user = self.services.auth.current_user
        if not user:
            return
        customers = self.services.customers.list_customers(user)
        self._customers_map = {"Walk-in Customer (Optional)": None}
        for c in customers:
            label = f"{c['full_name']} ({c['phone_number']})"
            self._customers_map[label] = c
        current = self.customer_combo.get()
        names = list(self._customers_map.keys())
        self.customer_combo.configure(values=names)
        if current not in names:
            self.customer_combo.set(names[0])

    def _add_by_barcode(self, _event: Any = None) -> None:
        code = self.barcode_entry.get().strip()
        if not code:
            return
        med = self.services.medicines.find_by_barcode(self.services.auth.current_user, code)
        if not med:
            show_error("Not Found", f"No medicine found with barcode '{code}'.")
            return
        self._add_medicine_to_cart(med, 1)
        self.barcode_entry.delete(0, "end")

    def _add_selected_medicine(self, qty_override: int | None = None) -> None:
        sel = self.catalog_tbl.get_selected()
        if not sel:
            show_info("Select Medicine", "Please select a medicine from the available table.")
            return
        if qty_override is not None:
            qty = qty_override
        else:
            try:
                qty = int(self.add_qty_entry.get().strip())
                if qty <= 0:
                    raise ValueError
            except ValueError:
                show_error("Invalid Quantity", "Enter a positive whole number.")
                return
        self._add_medicine_to_cart(sel, qty)

    def _add_medicine_to_cart(self, med: dict[str, Any], qty: int) -> None:
        if med["status"] != "Active":
            show_error("Inactive Medicine", f"'{med['medicine_name']}' is inactive.")
            return
        med_id = int(med["medicine_id"])
        avail = int(med["current_stock_qty"])
        if avail <= 0:
            show_error("Out of Stock", f"'{med['medicine_name']}' has 0 available non-expired stock.")
            return

        current_in_cart = self._cart.get(med_id, {}).get("quantity", 0)
        new_qty = current_in_cart + qty
        if new_qty > avail:
            show_error(
                "Insufficient Stock",
                f"Only {avail} non-expired unit(s) available for '{med['medicine_name']}'.",
            )
            return

        self._cart[med_id] = {
            "medicine_id": med_id,
            "medicine_name": med["medicine_name"],
            "quantity": new_qty,
            "selling_price": float(med["selling_price"]),
            "available": avail,
            "subtotal": round(new_qty * float(med["selling_price"]), 2),
        }
        self._refresh_cart_table()

    def _step_cart_qty(self, delta: int) -> None:
        sel = self.cart_tbl.get_selected()
        if not sel:
            show_info("Select Item", "Select an item in the current sale list.")
            return
        med_id = int(sel["medicine_id"])
        item = self._cart[med_id]
        new_qty = item["quantity"] + delta
        if new_qty <= 0:
            del self._cart[med_id]
        elif new_qty > item["available"]:
            show_error("Insufficient Stock", f"Only {item['available']} unit(s) available.")
            return
        else:
            item["quantity"] = new_qty
            item["subtotal"] = round(new_qty * item["selling_price"], 2)
        self._refresh_cart_table()

    def _set_cart_qty(self) -> None:
        sel = self.cart_tbl.get_selected()
        if not sel:
            show_info("Select Item", "Select an item in the current sale list.")
            return
        try:
            qty = int(self.set_qty_entry.get().strip())
            if qty <= 0:
                raise ValueError
        except ValueError:
            show_error("Invalid Quantity", "Enter a positive whole number.")
            return
        med_id = int(sel["medicine_id"])
        item = self._cart[med_id]
        if qty > item["available"]:
            show_error("Insufficient Stock", f"Only {item['available']} unit(s) available.")
            return
        item["quantity"] = qty
        item["subtotal"] = round(qty * item["selling_price"], 2)
        self.set_qty_entry.delete(0, "end")
        self._refresh_cart_table()

    def _remove_cart_item(self) -> None:
        sel = self.cart_tbl.get_selected()
        if not sel:
            return
        self._cart.pop(int(sel["medicine_id"]), None)
        self._refresh_cart_table()

    def _clear_cart(self) -> None:
        self._cart.clear()
        self.notes_entry.delete(0, "end")
        self._refresh_cart_table()

    def _refresh_cart_table(self) -> None:
        currency = self.services.settings.get_currency_symbol()
        rows = list(self._cart.values())
        self.cart_tbl.set_rows(
            rows,
            formatter=lambda col, val, _r: (
                f"{currency}{float(val):,.2f}" if col in ("selling_price", "subtotal") else str(val)
            ),
        )
        total = sum(r["subtotal"] for r in rows)
        self.total_lbl.configure(text=f"{currency}{total:,.2f}")

    def _show_customer_info(self) -> None:
        cust = self._customers_map.get(self.customer_combo.get())
        if not cust:
            show_info("Walk-in Customer", "Select a registered customer to view their profile and purchase history.")
            return
        history = self.services.customers.get_purchase_history(self.services.auth.current_user, int(cust["customer_id"]))
        CustomerInfoPopup(self, cust, history, self.services.settings.get_currency_symbol())

    def _confirm_sale(self) -> None:
        if not self._cart:
            show_error("Empty Selection", "Add at least one medicine before confirming the sale.")
            return

        items = [{"medicine_id": m_id, "quantity": it["quantity"]} for m_id, it in self._cart.items()]
        cust = self._customers_map.get(self.customer_combo.get())
        cust_id = int(cust["customer_id"]) if cust else None

        try:
            result = self.services.sales.record_sale(
                self.services.auth.current_user,
                items=items,
                customer_id=cust_id,
                notes=self.notes_entry.get(),
            )
        except Exception as exc:
            show_error("Sale Failed", str(exc))
            return

        currency = self.services.settings.get_currency_symbol()
        self._clear_cart()
        self.services.notify_change()
        show_info(
            "Sale Recorded",
            f"Sale #{result['sale_id']} recorded successfully!\n"
            f"Units dispensed: {result['total_units']}\n"
            f"Total value: {currency}{result['total_amount']:,.2f}",
        )


class SalesHistoryPanel(ctk.CTkFrame):
    """Sales records history table (own sales for Sales role, all + returns for Admin)."""

    def __init__(self, master: Any, services: ServiceContainer) -> None:
        super().__init__(master, fg_color=Theme.BG)
        self.services = services
        user = services.auth.current_user
        self._can_return = bool(user and user.has_permission(Permission.RETURN_SALE))

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        bar = ctk.CTkFrame(self, fg_color=Theme.SURFACE, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))

        self.search_entry = ctk.CTkEntry(bar, width=250, height=34, placeholder_text="Search sale ID, medicine, batch, user...")
        self.search_entry.pack(side="left", padx=(12, 8), pady=10)
        self.search_entry.bind("<KeyRelease>", lambda _e: self.refresh())

        self.status_combo = ctk.CTkComboBox(bar, width=120, height=34, values=["All", "Completed", "Returned", "Cancelled"], state="readonly", command=lambda _v: self.refresh())
        self.status_combo.pack(side="left", padx=(0, 10), pady=10)
        self.status_combo.set("All")

        if self._can_return:
            ctk.CTkButton(
                bar,
                text="Return / Restore Stock",
                height=34,
                fg_color=Theme.WARNING_SOFT,
                hover_color="#FDE68A",
                text_color="#92400E",
                command=lambda: self._process_return("Returned"),
            ).pack(side="left", padx=(0, 8), pady=10)
            ctk.CTkButton(
                bar,
                text="Cancel Sale",
                height=34,
                fg_color=Theme.DANGER_SOFT,
                hover_color="#FECACA",
                text_color=Theme.DANGER,
                command=lambda: self._process_return("Cancelled"),
            ).pack(side="left", pady=10)

        self.count_lbl = ctk.CTkLabel(bar, text="", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12), text_color=Theme.TEXT_MUTED)
        self.count_lbl.pack(side="right", padx=14)

        self.table = DataTable(
            self,
            columns=[
                ("sale_id", "Sale ID", 60, "center"),
                ("medicine_id", "Med ID", 55, "center"),
                ("medicine_name", "Medicine", 175, "w"),
                ("batch_id", "Batch ID", 60, "center"),
                ("batch_number", "Batch #", 95, "w"),
                ("quantity_sold", "Qty", 50, "e"),
                ("selling_price", "Price", 70, "e"),
                ("total_value", "Total Value", 85, "e"),
                ("sales_user_id", "User ID", 55, "center"),
                ("cashier_username", "User", 85, "w"),
                ("customer_name", "Customer", 115, "w"),
                ("status", "Status", 80, "center"),
                ("sale_date", "Date & Time", 130, "center"),
            ],
        )
        self.table.grid(row=1, column=0, sticky="nsew")
        self.refresh()

    def refresh(self) -> None:
        user = self.services.auth.current_user
        if not user:
            return
        rows = self.services.sales.list_sale_records(
            user, search=self.search_entry.get(), status=self.status_combo.get()
        )
        currency = self.services.settings.get_currency_symbol()
        self.table.set_rows(
            rows,
            tag_fn=lambda r, idx: (
                "danger" if r["status"] == "Cancelled" else ("warning" if r["status"] == "Returned" else ("even" if idx % 2 else "odd"))
            ),
            formatter=lambda col, val, _r: (
                f"{currency}{float(val):,.2f}" if col in ("selling_price", "total_value") else str(val or "-")
            ),
        )
        self.count_lbl.configure(text=f"{len(rows)} record(s)")

    def _process_return(self, target_status: str) -> None:
        sel = self.table.get_selected()
        if not sel:
            show_info("Select Sale", "Select a Completed sale record first.")
            return
        sale_id = int(sel["sale_id"])
        if not ask_confirm(
            f"{target_status} Sale #{sale_id}",
            f"Mark Sale #{sale_id} as {target_status} and restore all its batch quantities to inventory?",
        ):
            return
        try:
            self.services.sales.return_sale(self.services.auth.current_user, sale_id, target_status=target_status)
            self.services.notify_change()
            show_info("Stock Restored", f"Sale #{sale_id} marked as {target_status} and stock restored.")
        except Exception as exc:
            show_error("Operation Failed", str(exc))


class SalesView(ctk.CTkFrame):
    """Unified Sales wrapper supporting tabbed mode (Admin) or direct mode (Sales POS/History)."""

    def __init__(
        self,
        master: Any,
        services: ServiceContainer,
        mode: str = "tabbed",
    ) -> None:
        super().__init__(master, fg_color=Theme.BG)
        self.services = services
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._panels: list[Any] = []
        if mode == "pos":
            pos = NewSalePanel(self, services)
            pos.grid(row=0, column=0, sticky="nsew")
            self._panels.append(pos)
        elif mode == "history":
            hist = SalesHistoryPanel(self, services)
            hist.grid(row=0, column=0, sticky="nsew")
            self._panels.append(hist)
        else:
            tabs = ctk.CTkTabview(
                self,
                fg_color=Theme.BG,
                segmented_button_fg_color="#E2E8F0",
                segmented_button_selected_color=Theme.PRIMARY,
                segmented_button_selected_hover_color=Theme.PRIMARY_HOVER,
                segmented_button_unselected_color="#E2E8F0",
                segmented_button_unselected_hover_color="#CBD5E1",
                text_color=Theme.TEXT,
            )
            tabs.grid(row=0, column=0, sticky="nsew")
            t1 = tabs.add("New Sale (POS)")
            t2 = tabs.add("Sales Records & Returns")
            t1.grid_rowconfigure(0, weight=1)
            t1.grid_columnconfigure(0, weight=1)
            t2.grid_rowconfigure(0, weight=1)
            t2.grid_columnconfigure(0, weight=1)

            pos = NewSalePanel(t1, services)
            pos.grid(row=0, column=0, sticky="nsew", pady=(6, 0))
            hist = SalesHistoryPanel(t2, services)
            hist.grid(row=0, column=0, sticky="nsew", pady=(6, 0))
            self._panels.extend([pos, hist])

    def refresh(self) -> None:
        for p in self._panels:
            p.refresh()
