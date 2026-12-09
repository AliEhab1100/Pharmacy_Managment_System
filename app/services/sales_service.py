"""Sales recording, FEFO batch allocation, returns, and sales history service."""

from __future__ import annotations

from datetime import date
from typing import Any

from app.auth.permissions import Permission, UserSession, require_permission
from app.database.connection import DatabaseManager
from app.services.activity_service import record_activity
from app.services.exceptions import BusinessRuleError, NotFoundError, ValidationError
from app.services.inventory_service import record_stock_movement, sync_medicine_stock


class SalesService:
    """POS sales operations with FEFO stock deduction (no invoices/payments)."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def record_sale(
        self,
        current_user: UserSession | None,
        items: list[dict[str, Any]],
        customer_id: int | None = None,
        notes: str = "",
    ) -> dict[str, Any]:
        """Record a medicine sale using FEFO batch allocation.

        `items` is a list of dicts: `{"medicine_id": int, "quantity": int}`.
        Returns a summary dict with `sale_id`, `total_amount`, and `items_count`.
        """
        require_permission(current_user, Permission.CREATE_SALE)

        if not items:
            raise ValidationError("Please select at least one medicine to record a sale.")

        # Aggregate duplicate medicine lines cleanly
        aggregated: dict[int, int] = {}
        for item in items:
            try:
                med_id = int(item["medicine_id"])
                qty = int(item["quantity"])
            except (KeyError, TypeError, ValueError):
                raise ValidationError("Invalid medicine or quantity in sale selection.")
            if qty <= 0:
                raise ValidationError("Sale quantity must be greater than zero.")
            aggregated[med_id] = aggregated.get(med_id, 0) + qty

        today_str = date.today().isoformat()

        with self.db.transaction() as conn:
            # Ensure expired batches are marked and excluded before selling
            sync_medicine_stock(conn, system_user_id=current_user.user_id)

            if customer_id is not None:
                cust = conn.execute(
                    "SELECT customer_id FROM customers WHERE customer_id = ?",
                    (int(customer_id),),
                ).fetchone()
                if not cust:
                    raise ValidationError("Selected customer does not exist.")

            cur = conn.execute(
                """
                INSERT INTO sales (customer_id, sales_user_id, total_amount, status, notes)
                VALUES (?, ?, 0, 'Completed', ?)
                """,
                (int(customer_id) if customer_id else None, current_user.user_id, notes.strip()),
            )
            sale_id = int(cur.lastrowid)
            grand_total = 0.0
            total_units = 0

            for med_id, requested_qty in aggregated.items():
                med = conn.execute(
                    """
                    SELECT medicine_id, medicine_name, selling_price, current_stock_qty, status
                    FROM medicines
                    WHERE medicine_id = ?
                    """,
                    (med_id,),
                ).fetchone()
                if not med:
                    raise NotFoundError(f"Medicine #{med_id} not found.")
                if med["status"] != "Active":
                    raise BusinessRuleError(
                        f"'{med['medicine_name']}' is inactive and cannot be sold."
                    )

                # Select ONLY valid non-expired active batches ordered by earliest expiry (FEFO)
                fefo_batches = conn.execute(
                    """
                    SELECT batch_id, batch_number, quantity, selling_price, expiry_date
                    FROM batches
                    WHERE medicine_id = ?
                      AND status = 'Active'
                      AND quantity > 0
                      AND date(expiry_date) >= date(?)
                    ORDER BY date(expiry_date) ASC, batch_id ASC
                    """,
                    (med_id, today_str),
                ).fetchall()

                available_valid = sum(int(b["quantity"]) for b in fefo_batches)
                if available_valid < requested_qty:
                    expired_qty = int(
                        conn.execute(
                            """
                            SELECT COALESCE(SUM(quantity), 0) AS eq
                            FROM batches
                            WHERE medicine_id = ? AND (status = 'Expired' OR date(expiry_date) < date(?))
                            """,
                            (med_id, today_str),
                        ).fetchone()["eq"]
                    )
                    if expired_qty > 0:
                        raise BusinessRuleError(
                            f"Insufficient non-expired stock for '{med['medicine_name']}': "
                            f"available {available_valid}, requested {requested_qty} "
                            f"({expired_qty} expired unit(s) blocked from sale)."
                        )
                    raise BusinessRuleError(
                        f"Insufficient stock for '{med['medicine_name']}': "
                        f"available {available_valid}, requested {requested_qty}."
                    )

                remaining_to_allocate = requested_qty
                running_med_qty = int(med["current_stock_qty"])

                for batch in fefo_batches:
                    if remaining_to_allocate <= 0:
                        break
                    batch_avail = int(batch["quantity"])
                    take = min(batch_avail, remaining_to_allocate)
                    new_batch_qty = batch_avail - take
                    unit_price = float(med["selling_price"])
                    line_value = round(take * unit_price, 2)

                    conn.execute(
                        "UPDATE batches SET quantity = ? WHERE batch_id = ?",
                        (new_batch_qty, batch["batch_id"]),
                    )
                    conn.execute(
                        """
                        INSERT INTO sale_items (
                            sale_id, medicine_id, batch_id, quantity_sold, selling_price, total_value
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (sale_id, med_id, batch["batch_id"], take, unit_price, line_value),
                    )

                    new_med_qty = running_med_qty - take
                    record_stock_movement(
                        conn,
                        med_id,
                        int(batch["batch_id"]),
                        "Sale",
                        running_med_qty,
                        -take,
                        new_med_qty,
                        current_user.user_id,
                        f"Sale #{sale_id} (FEFO Batch {batch['batch_number']})",
                    )
                    running_med_qty = new_med_qty
                    remaining_to_allocate -= take
                    grand_total += line_value
                    total_units += take

                sync_medicine_stock(conn, medicine_id=med_id, system_user_id=current_user.user_id)

            grand_total = round(grand_total, 2)
            conn.execute(
                "UPDATE sales SET total_amount = ? WHERE sale_id = ?",
                (grand_total, sale_id),
            )
            record_activity(
                conn,
                current_user,
                "Record Sale",
                f"Recorded Sale #{sale_id} ({total_units} unit(s), total {grand_total:.2f}).",
            )
            return {
                "sale_id": sale_id,
                "total_amount": grand_total,
                "total_units": total_units,
            }

    def return_sale(
        self,
        current_user: UserSession | None,
        sale_id: int,
        target_status: str = "Returned",
        notes: str = "",
    ) -> None:
        """Cancel or return a completed sale and restore batch quantities (Admin only)."""
        require_permission(current_user, Permission.RETURN_SALE)
        if target_status not in ("Returned", "Cancelled"):
            raise ValidationError("Status must be 'Returned' or 'Cancelled'.")

        with self.db.transaction() as conn:
            sale = conn.execute(
                "SELECT sale_id, status FROM sales WHERE sale_id = ?",
                (sale_id,),
            ).fetchone()
            if not sale:
                raise NotFoundError(f"Sale #{sale_id} not found.")
            if sale["status"] != "Completed":
                raise BusinessRuleError(
                    f"Sale #{sale_id} is already '{sale['status']}' and cannot be restored again."
                )

            items = conn.execute(
                """
                SELECT si.medicine_id, si.batch_id, si.quantity_sold,
                       b.batch_number, m.current_stock_qty
                FROM sale_items si
                JOIN batches b ON b.batch_id = si.batch_id
                JOIN medicines m ON m.medicine_id = si.medicine_id
                WHERE si.sale_id = ?
                """,
                (sale_id,),
            ).fetchall()

            for item in items:
                med_id = int(item["medicine_id"])
                batch_id = int(item["batch_id"])
                qty_restore = int(item["quantity_sold"])

                prev_med_qty = int(
                    conn.execute(
                        "SELECT current_stock_qty FROM medicines WHERE medicine_id = ?",
                        (med_id,),
                    ).fetchone()["current_stock_qty"]
                )
                conn.execute(
                    "UPDATE batches SET quantity = quantity + ? WHERE batch_id = ?",
                    (qty_restore, batch_id),
                )
                sync_medicine_stock(conn, medicine_id=med_id, system_user_id=current_user.user_id)
                new_med_qty = int(
                    conn.execute(
                        "SELECT current_stock_qty FROM medicines WHERE medicine_id = ?",
                        (med_id,),
                    ).fetchone()["current_stock_qty"]
                )
                record_stock_movement(
                    conn,
                    med_id,
                    batch_id,
                    "Return",
                    prev_med_qty,
                    new_med_qty - prev_med_qty,
                    new_med_qty,
                    current_user.user_id,
                    f"{target_status} Sale #{sale_id} (Batch {item['batch_number']}): {notes.strip() or 'Stock restored'}",
                )

            conn.execute(
                "UPDATE sales SET status = ?, notes = COALESCE(NULLIF(?, ''), notes) WHERE sale_id = ?",
                (target_status, notes.strip(), sale_id),
            )
            record_activity(
                conn,
                current_user,
                "Return Sale",
                f"Marked Sale #{sale_id} as {target_status} and restored stock.",
            )

    def list_sale_records(
        self,
        current_user: UserSession | None,
        search: str = "",
        status: str = "All",
        limit: int = 300,
    ) -> list[dict[str, Any]]:
        """List flattened sale item records. Sales role sees only their own sales."""
        if current_user and current_user.has_permission(Permission.VIEW_ALL_SALES):
            own_only = False
        else:
            require_permission(current_user, Permission.VIEW_OWN_SALES)
            own_only = True

        clauses: list[str] = []
        params: list[Any] = []

        if own_only and current_user is not None:
            clauses.append("s.sales_user_id = ?")
            params.append(current_user.user_id)

        if status and status != "All":
            clauses.append("s.status = ?")
            params.append(status)

        clean = search.strip()
        if clean:
            like = f"%{clean}%"
            clauses.append(
                "(m.medicine_name LIKE ? OR b.batch_number LIKE ? OR u.username LIKE ? OR CAST(s.sale_id AS TEXT) LIKE ? OR COALESCE(c.full_name, '') LIKE ?)"
            )
            params.extend([like, like, like, like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT s.sale_id, si.sale_item_id, si.medicine_id, m.medicine_name,
                   si.batch_id, b.batch_number, si.quantity_sold, si.selling_price,
                   si.total_value, s.sales_user_id, u.username AS cashier_username,
                   COALESCE(c.full_name, 'Walk-in') AS customer_name,
                   s.status, s.sale_date
            FROM sale_items si
            JOIN sales s ON s.sale_id = si.sale_id
            JOIN medicines m ON m.medicine_id = si.medicine_id
            JOIN batches b ON b.batch_id = si.batch_id
            JOIN users u ON u.user_id = s.sales_user_id
            LEFT JOIN customers c ON c.customer_id = s.customer_id
            {where_sql}
            ORDER BY s.sale_id DESC, si.sale_item_id ASC
            LIMIT ?
        """
        params.append(int(limit))
        with self.db.read_only() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]
