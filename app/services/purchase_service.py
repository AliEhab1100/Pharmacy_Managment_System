"""Purchase order creation and receiving workflow service (Admin only)."""

from __future__ import annotations

from datetime import date
from typing import Any

from app.auth.permissions import Permission, UserSession, require_permission
from app.database.connection import DatabaseManager
from app.services.activity_service import record_activity
from app.services.exceptions import BusinessRuleError, NotFoundError, ValidationError
from app.services.inventory_service import (
    parse_iso_date,
    record_stock_movement,
    sync_medicine_stock,
)
from app.services.notification_service import add_notification


class PurchaseService:
    """Manages medicine purchase orders and stock reception."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def list_purchases(
        self,
        current_user: UserSession | None,
        status: str = "All",
        search: str = "",
    ) -> list[dict[str, Any]]:
        """List purchase orders (Admin only)."""
        require_permission(current_user, Permission.MANAGE_PURCHASES)

        clauses: list[str] = []
        params: list[Any] = []
        if status and status != "All":
            clauses.append("p.status = ?")
            params.append(status)

        clean = search.strip()
        if clean:
            like = f"%{clean}%"
            clauses.append(
                "(s.company_name LIKE ? OR s.supplier_name LIKE ? OR CAST(p.purchase_id AS TEXT) LIKE ? OR COALESCE(p.notes, '') LIKE ?)"
            )
            params.extend([like, like, like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT p.*, s.company_name AS supplier_company, s.supplier_name,
                   u.username AS created_by,
                   COUNT(pi.purchase_item_id) AS item_count,
                   COALESCE(SUM(pi.quantity), 0) AS total_units
            FROM purchases p
            JOIN suppliers s ON s.supplier_id = p.supplier_id
            JOIN users u ON u.user_id = p.user_id
            LEFT JOIN purchase_items pi ON pi.purchase_id = p.purchase_id
            {where_sql}
            GROUP BY p.purchase_id
            ORDER BY p.purchase_id DESC
        """
        with self.db.read_only() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def get_purchase_details(
        self, current_user: UserSession | None, purchase_id: int
    ) -> dict[str, Any]:
        """Return purchase header and line items (Admin only)."""
        require_permission(current_user, Permission.MANAGE_PURCHASES)
        with self.db.read_only() as conn:
            row = conn.execute(
                """
                SELECT p.*, s.company_name AS supplier_company, s.supplier_name, u.username AS created_by
                FROM purchases p
                JOIN suppliers s ON s.supplier_id = p.supplier_id
                JOIN users u ON u.user_id = p.user_id
                WHERE p.purchase_id = ?
                """,
                (purchase_id,),
            ).fetchone()
            if not row:
                raise NotFoundError(f"Purchase #{purchase_id} not found.")
            purchase = dict(row)
            items = conn.execute(
                """
                SELECT pi.*, m.medicine_name, m.barcode
                FROM purchase_items pi
                JOIN medicines m ON m.medicine_id = pi.medicine_id
                WHERE pi.purchase_id = ?
                ORDER BY pi.purchase_item_id ASC
                """,
                (purchase_id,),
            ).fetchall()
            purchase["items"] = [dict(i) for i in items]
            return purchase

    def create_purchase(
        self,
        current_user: UserSession | None,
        supplier_id: int,
        items: list[dict[str, Any]],
        notes: str = "",
    ) -> int:
        """Create a Pending purchase order without modifying inventory (Admin only)."""
        require_permission(current_user, Permission.MANAGE_PURCHASES)

        try:
            sup_id = int(supplier_id)
        except (TypeError, ValueError):
            raise ValidationError("Please select a valid supplier.")

        if not items:
            raise ValidationError("Add at least one medicine item to the purchase order.")

        validated_items: list[dict[str, Any]] = []
        total_cost = 0.0
        seen_batches: set[tuple[int, str]] = set()

        for item in items:
            try:
                med_id = int(item["medicine_id"])
                qty = int(item["quantity"])
                p_price = float(item["purchase_price"])
                s_price = float(item["selling_price"])
            except (KeyError, TypeError, ValueError):
                raise ValidationError("Each purchase item needs valid medicine, quantity, and prices.")

            batch_no = str(item.get("batch_number", "")).strip()
            if not batch_no:
                raise ValidationError("Batch number is required for every purchase item.")
            if qty <= 0:
                raise ValidationError("Purchase quantity must be greater than zero.")
            if p_price < 0 or s_price < 0:
                raise ValidationError("Prices must be non-negative.")

            mfg_d = parse_iso_date(str(item.get("manufacturing_date", "")), "Manufacturing Date")
            exp_d = parse_iso_date(str(item.get("expiry_date", "")), "Expiry Date")
            if exp_d <= mfg_d:
                raise ValidationError(f"Expiry date must be after manufacturing date for batch {batch_no}.")
            if exp_d <= date.today():
                raise ValidationError(f"Cannot purchase already expired batch '{batch_no}'.")

            key = (med_id, batch_no.lower())
            if key in seen_batches:
                raise ValidationError(f"Duplicate batch '{batch_no}' in the same purchase order.")
            seen_batches.add(key)

            total_cost += qty * p_price
            validated_items.append(
                {
                    "medicine_id": med_id,
                    "batch_number": batch_no,
                    "quantity": qty,
                    "purchase_price": round(p_price, 2),
                    "selling_price": round(s_price, 2),
                    "manufacturing_date": mfg_d.isoformat(),
                    "expiry_date": exp_d.isoformat(),
                }
            )

        with self.db.transaction() as conn:
            sup = conn.execute(
                "SELECT company_name FROM suppliers WHERE supplier_id = ?",
                (sup_id,),
            ).fetchone()
            if not sup:
                raise NotFoundError("Selected supplier not found.")

            cur = conn.execute(
                """
                INSERT INTO purchases (supplier_id, user_id, total_cost, status, notes)
                VALUES (?, ?, ?, 'Pending', ?)
                """,
                (sup_id, current_user.user_id, round(total_cost, 2), notes.strip()),
            )
            purchase_id = int(cur.lastrowid)

            for it in validated_items:
                med = conn.execute(
                    "SELECT medicine_id FROM medicines WHERE medicine_id = ?",
                    (it["medicine_id"],),
                ).fetchone()
                if not med:
                    raise NotFoundError(f"Medicine #{it['medicine_id']} not found.")
                conn.execute(
                    """
                    INSERT INTO purchase_items (
                        purchase_id, medicine_id, batch_number, quantity,
                        purchase_price, selling_price, manufacturing_date, expiry_date
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        purchase_id,
                        it["medicine_id"],
                        it["batch_number"],
                        it["quantity"],
                        it["purchase_price"],
                        it["selling_price"],
                        it["manufacturing_date"],
                        it["expiry_date"],
                    ),
                )

            record_activity(
                conn,
                current_user,
                "Create Purchase",
                f"Created Pending Purchase #{purchase_id} from '{sup['company_name']}' (Cost: {total_cost:.2f}).",
            )
            return purchase_id

    def mark_received(self, current_user: UserSession | None, purchase_id: int) -> None:
        """Mark a Pending purchase as Received and update batches, stock, movements, and alerts."""
        require_permission(current_user, Permission.MANAGE_PURCHASES)

        with self.db.transaction() as conn:
            purchase = conn.execute(
                """
                SELECT p.purchase_id, p.supplier_id, p.status, s.company_name
                FROM purchases p
                JOIN suppliers s ON s.supplier_id = p.supplier_id
                WHERE p.purchase_id = ?
                """,
                (purchase_id,),
            ).fetchone()
            if not purchase:
                raise NotFoundError(f"Purchase #{purchase_id} not found.")
            if purchase["status"] != "Pending":
                raise BusinessRuleError(
                    f"Purchase #{purchase_id} is '{purchase['status']}' and cannot be received."
                )

            items = conn.execute(
                "SELECT * FROM purchase_items WHERE purchase_id = ?",
                (purchase_id,),
            ).fetchall()
            if not items:
                raise BusinessRuleError("Cannot receive a purchase with no items.")

            today = date.today()
            for it in items:
                med_id = int(it["medicine_id"])
                qty = int(it["quantity"])
                batch_no = it["batch_number"]
                exp_date = date.fromisoformat(it["expiry_date"])

                med_row = conn.execute(
                    "SELECT current_stock_qty FROM medicines WHERE medicine_id = ?",
                    (med_id,),
                ).fetchone()
                prev_med_qty = int(med_row["current_stock_qty"])

                existing_batch = conn.execute(
                    """
                    SELECT batch_id, quantity FROM batches
                    WHERE medicine_id = ? AND lower(batch_number) = lower(?)
                    """,
                    (med_id, batch_no),
                ).fetchone()

                batch_status = "Expired" if exp_date < today else "Active"
                if existing_batch:
                    batch_id = int(existing_batch["batch_id"])
                    conn.execute(
                        """
                        UPDATE batches
                        SET quantity = quantity + ?,
                            purchase_price = ?,
                            selling_price = ?,
                            manufacturing_date = ?,
                            expiry_date = ?,
                            supplier_id = ?,
                            status = ?
                        WHERE batch_id = ?
                        """,
                        (
                            qty,
                            it["purchase_price"],
                            it["selling_price"],
                            it["manufacturing_date"],
                            it["expiry_date"],
                            purchase["supplier_id"],
                            batch_status,
                            batch_id,
                        ),
                    )
                else:
                    b_cur = conn.execute(
                        """
                        INSERT INTO batches (
                            medicine_id, batch_number, purchase_price, selling_price,
                            quantity, manufacturing_date, expiry_date, supplier_id, status
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            med_id,
                            batch_no,
                            it["purchase_price"],
                            it["selling_price"],
                            qty,
                            it["manufacturing_date"],
                            it["expiry_date"],
                            purchase["supplier_id"],
                            batch_status,
                        ),
                    )
                    batch_id = int(b_cur.lastrowid)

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
                    "Purchase",
                    prev_med_qty,
                    new_med_qty - prev_med_qty,
                    new_med_qty,
                    current_user.user_id,
                    f"Received Purchase #{purchase_id} (Batch {batch_no})",
                )

            conn.execute(
                """
                UPDATE purchases
                SET status = 'Received', received_date = datetime('now', 'localtime')
                WHERE purchase_id = ?
                """,
                (purchase_id,),
            )

            add_notification(
                conn,
                f"Purchase #{purchase_id} from {purchase['company_name']} was received and added to inventory.",
                "purchase_received",
                "purchase",
                purchase_id,
            )
            record_activity(
                conn,
                current_user,
                "Receive Purchase",
                f"Marked Purchase #{purchase_id} from '{purchase['company_name']}' as Received.",
            )

    def cancel_purchase(self, current_user: UserSession | None, purchase_id: int) -> None:
        """Cancel a Pending purchase order (Admin only)."""
        require_permission(current_user, Permission.MANAGE_PURCHASES)

        with self.db.transaction() as conn:
            purchase = conn.execute(
                "SELECT status FROM purchases WHERE purchase_id = ?",
                (purchase_id,),
            ).fetchone()
            if not purchase:
                raise NotFoundError(f"Purchase #{purchase_id} not found.")
            if purchase["status"] != "Pending":
                raise BusinessRuleError("Only Pending purchase orders can be cancelled.")

            conn.execute(
                "UPDATE purchases SET status = 'Cancelled' WHERE purchase_id = ?",
                (purchase_id,),
            )
            record_activity(
                conn,
                current_user,
                "Cancel Purchase",
                f"Cancelled Pending Purchase #{purchase_id}.",
            )
