"""Inventory, batch, expiry, and stock movement management service."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta
from typing import Any

from app.auth.permissions import Permission, UserSession, require_permission
from app.config import DEFAULT_EXPIRY_WARNING_DAYS
from app.database.connection import DatabaseManager
from app.services.activity_service import record_activity
from app.services.exceptions import BusinessRuleError, NotFoundError, ValidationError
from app.services.notification_service import add_notification, sync_inventory_alerts


def parse_iso_date(value: str, field_name: str) -> date:
    """Parse YYYY-MM-DD string into a date object."""
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except (ValueError, AttributeError):
        raise ValidationError(f"{field_name} must be in YYYY-MM-DD format.")


def record_stock_movement(
    conn: sqlite3.Connection,
    medicine_id: int,
    batch_id: int | None,
    movement_type: str,
    previous_quantity: int,
    quantity_changed: int,
    new_quantity: int,
    user_id: int,
    notes: str = "",
) -> int:
    """Record a stock movement entry inside an active transaction."""
    if new_quantity < 0 or previous_quantity < 0:
        raise BusinessRuleError("Stock quantities cannot be negative.")
    cur = conn.execute(
        """
        INSERT INTO stock_movements (
            medicine_id, batch_id, movement_type, previous_quantity,
            quantity_changed, new_quantity, user_id, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            medicine_id,
            batch_id,
            movement_type,
            previous_quantity,
            quantity_changed,
            new_quantity,
            user_id,
            notes.strip(),
        ),
    )
    return int(cur.lastrowid)


def sync_medicine_stock(
    conn: sqlite3.Connection,
    medicine_id: int | None = None,
    expiry_warning_days: int = DEFAULT_EXPIRY_WARNING_DAYS,
    system_user_id: int | None = None,
) -> None:
    """Sync expired batch statuses, medicine available stock quantities, and alerts.

    Any batch whose expiry_date is before today is marked 'Expired' and excluded from
    available medicine stock.
    """
    today_str = date.today().isoformat()

    # Find batches that just transitioned to Expired so we can log/notify if needed
    med_filter = "AND medicine_id = ?" if medicine_id is not None else ""
    params: list[Any] = [today_str]
    if medicine_id is not None:
        params.append(medicine_id)

    newly_expired = conn.execute(
        f"""
        SELECT b.batch_id, b.medicine_id, b.batch_number, b.quantity, m.medicine_name
        FROM batches b
        JOIN medicines m ON m.medicine_id = b.medicine_id
        WHERE b.status != 'Expired' AND date(b.expiry_date) < date(?) {med_filter.replace('medicine_id', 'b.medicine_id')}
        """,
        params,
    ).fetchall()

    for b in newly_expired:
        conn.execute(
            "UPDATE batches SET status = 'Expired' WHERE batch_id = ?",
            (b["batch_id"],),
        )
        if b["quantity"] > 0 and system_user_id is not None:
            prev_med_qty = int(
                conn.execute(
                    "SELECT current_stock_qty FROM medicines WHERE medicine_id = ?",
                    (b["medicine_id"],),
                ).fetchone()["current_stock_qty"]
            )
            new_med_qty = max(0, prev_med_qty - int(b["quantity"]))
            record_stock_movement(
                conn,
                int(b["medicine_id"]),
                int(b["batch_id"]),
                "Adjustment",
                prev_med_qty,
                new_med_qty - prev_med_qty,
                new_med_qty,
                system_user_id,
                f"Batch {b['batch_number']} expired and removed from sellable stock.",
            )

    # Mark non-expired zero-qty batches as Depleted, and >0 non-expired as Active
    conn.execute(
        f"""
        UPDATE batches
        SET status = CASE
            WHEN date(expiry_date) < date(?) THEN 'Expired'
            WHEN quantity = 0 THEN 'Depleted'
            ELSE 'Active'
        END
        WHERE 1=1 {med_filter}
        """,
        params,
    )

    # Recalculate current_stock_qty strictly from non-expired Active batches
    if medicine_id is not None:
        conn.execute(
            """
            UPDATE medicines
            SET current_stock_qty = COALESCE((
                SELECT SUM(b.quantity)
                FROM batches b
                WHERE b.medicine_id = medicines.medicine_id
                  AND b.status = 'Active'
                  AND date(b.expiry_date) >= date(?)
            ), 0),
            updated_at = datetime('now', 'localtime')
            WHERE medicine_id = ?
            """,
            (today_str, medicine_id),
        )
    else:
        conn.execute(
            """
            UPDATE medicines
            SET current_stock_qty = COALESCE((
                SELECT SUM(b.quantity)
                FROM batches b
                WHERE b.medicine_id = medicines.medicine_id
                  AND b.status = 'Active'
                  AND date(b.expiry_date) >= date(?)
            ), 0)
            """,
            (today_str,),
        )

    sync_inventory_alerts(conn, expiry_warning_days)


class InventoryService:
    """Manages medicine batches, stock adjustments, FEFO lookup, and movements."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def refresh_expiry_states(self, current_user: UserSession | None = None) -> None:
        """Synchronize batch expiry states, available stock, and alerts."""
        uid = current_user.user_id if current_user else None
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT setting_value FROM settings WHERE setting_key = 'expiry_warning_days'"
            ).fetchone()
            warn_days = int(row["setting_value"]) if row else DEFAULT_EXPIRY_WARNING_DAYS
            sync_medicine_stock(conn, expiry_warning_days=warn_days, system_user_id=uid)

    def list_batches(
        self,
        current_user: UserSession | None,
        medicine_id: int | None = None,
        filter_mode: str = "All",
        search: str = "",
        expiry_days: int = DEFAULT_EXPIRY_WARNING_DAYS,
    ) -> list[dict[str, Any]]:
        """List batches with expiry classification (Admin & Sales read)."""
        require_permission(current_user, Permission.VIEW_MEDICINES)

        today_str = date.today().isoformat()
        warn_str = (date.today() + timedelta(days=expiry_days)).isoformat()

        clauses: list[str] = []
        params: list[Any] = [today_str, warn_str]

        if medicine_id is not None:
            clauses.append("b.medicine_id = ?")
            params.append(int(medicine_id))

        clean_search = search.strip()
        if clean_search:
            like = f"%{clean_search}%"
            clauses.append("(m.medicine_name LIKE ? OR b.batch_number LIKE ? OR m.barcode LIKE ?)")
            params.extend([like, like, like])

        if filter_mode == "Active":
            clauses.append("b.status = 'Active' AND b.quantity > 0 AND date(b.expiry_date) >= date(?)")
            params.append(today_str)
        elif filter_mode == "Expiring Soon":
            clauses.append(
                "b.status = 'Active' AND b.quantity > 0 AND date(b.expiry_date) >= date(?) AND date(b.expiry_date) <= date(?)"
            )
            params.extend([today_str, warn_str])
        elif filter_mode == "Expired":
            clauses.append("(b.status = 'Expired' OR date(b.expiry_date) < date(?))")
            params.append(today_str)
        elif filter_mode == "Depleted":
            clauses.append("b.quantity = 0")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT b.*, m.medicine_name, m.barcode, c.category_name,
                   COALESCE(s.company_name, 'Direct / N/A') AS supplier_name,
                   CASE
                       WHEN b.status = 'Expired' OR date(b.expiry_date) < date(?) THEN 'Expired'
                       WHEN b.quantity = 0 THEN 'Depleted'
                       WHEN date(b.expiry_date) <= date(?) THEN 'Expiring Soon'
                       ELSE 'Valid'
                   END AS expiry_state
            FROM batches b
            JOIN medicines m ON m.medicine_id = b.medicine_id
            JOIN categories c ON c.category_id = m.category_id
            LEFT JOIN suppliers s ON s.supplier_id = b.supplier_id
            {where_sql}
            ORDER BY date(b.expiry_date) ASC, b.batch_id ASC
        """
        with self.db.read_only() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def add_batch(self, current_user: UserSession | None, data: dict[str, Any]) -> int:
        """Create a new batch and record stock movement (Admin only)."""
        require_permission(current_user, Permission.MANAGE_INVENTORY)

        try:
            medicine_id = int(data["medicine_id"])
        except (KeyError, TypeError, ValueError):
            raise ValidationError("Please select a valid medicine.")

        batch_number = str(data.get("batch_number", "")).strip()
        if not batch_number:
            raise ValidationError("Batch number is required.")

        try:
            purchase_price = float(data["purchase_price"])
            selling_price = float(data["selling_price"])
            if purchase_price < 0 or selling_price < 0:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise ValidationError("Purchase and selling prices must be non-negative numbers.")

        try:
            quantity = int(data["quantity"])
            if quantity < 0:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise ValidationError("Quantity must be a non-negative integer.")

        mfg_date = parse_iso_date(str(data.get("manufacturing_date", "")), "Manufacturing Date")
        exp_date = parse_iso_date(str(data.get("expiry_date", "")), "Expiry Date")
        if exp_date <= mfg_date:
            raise ValidationError("Expiry date must be after manufacturing date.")

        supplier_id = data.get("supplier_id")
        supplier_id = int(supplier_id) if supplier_id not in (None, "", 0) else None

        with self.db.transaction() as conn:
            med = conn.execute(
                "SELECT medicine_name, current_stock_qty FROM medicines WHERE medicine_id = ?",
                (medicine_id,),
            ).fetchone()
            if not med:
                raise NotFoundError("Selected medicine not found.")

            dup = conn.execute(
                "SELECT batch_id FROM batches WHERE medicine_id = ? AND lower(batch_number) = lower(?)",
                (medicine_id, batch_number),
            ).fetchone()
            if dup:
                raise ValidationError(
                    f"Batch '{batch_number}' already exists for {med['medicine_name']}."
                )

            today = date.today()
            status = "Expired" if exp_date < today else ("Depleted" if quantity == 0 else "Active")

            cur = conn.execute(
                """
                INSERT INTO batches (
                    medicine_id, batch_number, purchase_price, selling_price,
                    quantity, manufacturing_date, expiry_date, supplier_id, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    medicine_id,
                    batch_number,
                    round(purchase_price, 2),
                    round(selling_price, 2),
                    quantity,
                    mfg_date.isoformat(),
                    exp_date.isoformat(),
                    supplier_id,
                    status,
                ),
            )
            batch_id = int(cur.lastrowid)

            prev_qty = int(med["current_stock_qty"])
            sync_medicine_stock(conn, medicine_id=medicine_id, system_user_id=current_user.user_id)
            new_qty = int(
                conn.execute(
                    "SELECT current_stock_qty FROM medicines WHERE medicine_id = ?",
                    (medicine_id,),
                ).fetchone()["current_stock_qty"]
            )

            if quantity > 0:
                record_stock_movement(
                    conn,
                    medicine_id,
                    batch_id,
                    "Adjustment",
                    prev_qty,
                    new_qty - prev_qty,
                    new_qty,
                    current_user.user_id,
                    f"Added new batch {batch_number} (+{quantity} units).",
                )

            record_activity(
                conn,
                current_user,
                "Add Batch",
                f"Added batch '{batch_number}' for '{med['medicine_name']}' (Qty: {quantity}, Exp: {exp_date.isoformat()}).",
            )
            return batch_id

    def update_batch(
        self, current_user: UserSession | None, batch_id: int, data: dict[str, Any]
    ) -> None:
        """Update batch metadata (Admin only)."""
        require_permission(current_user, Permission.MANAGE_INVENTORY)

        batch_number = str(data.get("batch_number", "")).strip()
        if not batch_number:
            raise ValidationError("Batch number is required.")

        try:
            purchase_price = float(data["purchase_price"])
            selling_price = float(data["selling_price"])
            if purchase_price < 0 or selling_price < 0:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise ValidationError("Prices must be non-negative numbers.")

        mfg_date = parse_iso_date(str(data.get("manufacturing_date", "")), "Manufacturing Date")
        exp_date = parse_iso_date(str(data.get("expiry_date", "")), "Expiry Date")
        if exp_date <= mfg_date:
            raise ValidationError("Expiry date must be after manufacturing date.")

        supplier_id = data.get("supplier_id")
        supplier_id = int(supplier_id) if supplier_id not in (None, "", 0) else None

        with self.db.transaction() as conn:
            existing = conn.execute(
                "SELECT batch_id, medicine_id, quantity FROM batches WHERE batch_id = ?",
                (batch_id,),
            ).fetchone()
            if not existing:
                raise NotFoundError("Batch not found.")

            dup = conn.execute(
                """
                SELECT batch_id FROM batches
                WHERE medicine_id = ? AND lower(batch_number) = lower(?) AND batch_id != ?
                """,
                (existing["medicine_id"], batch_number, batch_id),
            ).fetchone()
            if dup:
                raise ValidationError(f"Batch number '{batch_number}' already exists for this medicine.")

            conn.execute(
                """
                UPDATE batches
                SET batch_number = ?, purchase_price = ?, selling_price = ?,
                    manufacturing_date = ?, expiry_date = ?, supplier_id = ?
                WHERE batch_id = ?
                """,
                (
                    batch_number,
                    round(purchase_price, 2),
                    round(selling_price, 2),
                    mfg_date.isoformat(),
                    exp_date.isoformat(),
                    supplier_id,
                    batch_id,
                ),
            )
            sync_medicine_stock(
                conn, medicine_id=int(existing["medicine_id"]), system_user_id=current_user.user_id
            )
            record_activity(
                conn,
                current_user,
                "Edit Batch",
                f"Updated batch #{batch_id} ({batch_number}, Exp: {exp_date.isoformat()}).",
            )

    def adjust_stock(
        self,
        current_user: UserSession | None,
        batch_id: int,
        delta: int,
        notes: str = "",
    ) -> int:
        """Adjust stock quantity on a batch atomically and record movement (Admin only)."""
        require_permission(current_user, Permission.MANAGE_INVENTORY)

        try:
            delta_int = int(delta)
        except (TypeError, ValueError):
            raise ValidationError("Adjustment quantity must be a whole number.")

        if delta_int == 0:
            raise ValidationError("Adjustment quantity cannot be zero.")

        clean_notes = notes.strip()
        if not clean_notes:
            raise ValidationError("Please provide a reason/note for the stock adjustment.")

        with self.db.transaction() as conn:
            batch = conn.execute(
                """
                SELECT b.batch_id, b.medicine_id, b.batch_number, b.quantity, b.expiry_date, b.status,
                       m.medicine_name, m.current_stock_qty
                FROM batches b
                JOIN medicines m ON m.medicine_id = b.medicine_id
                WHERE b.batch_id = ?
                """,
                (batch_id,),
            ).fetchone()
            if not batch:
                raise NotFoundError("Batch not found.")

            is_expired = batch["status"] == "Expired" or date.fromisoformat(batch["expiry_date"]) < date.today()
            if delta_int > 0 and is_expired:
                raise BusinessRuleError(
                    f"Cannot add stock to expired batch '{batch['batch_number']}'."
                )

            old_batch_qty = int(batch["quantity"])
            new_batch_qty = old_batch_qty + delta_int
            if new_batch_qty < 0:
                raise BusinessRuleError(
                    f"Cannot remove {abs(delta_int)} units from batch '{batch['batch_number']}'; only {old_batch_qty} units in batch."
                )

            prev_med_qty = int(batch["current_stock_qty"])
            conn.execute(
                "UPDATE batches SET quantity = ? WHERE batch_id = ?",
                (new_batch_qty, batch_id),
            )
            sync_medicine_stock(
                conn, medicine_id=int(batch["medicine_id"]), system_user_id=current_user.user_id
            )
            new_med_qty = int(
                conn.execute(
                    "SELECT current_stock_qty FROM medicines WHERE medicine_id = ?",
                    (batch["medicine_id"],),
                ).fetchone()["current_stock_qty"]
            )

            # Record movement reflecting the stock change (even if expired write-off, record batch qty change)
            qty_diff_med = new_med_qty - prev_med_qty
            if is_expired and delta_int < 0:
                # Expired batch stock wasn't in sellable current_stock_qty; keep med qty unchanged and log note clearly
                record_stock_movement(
                    conn,
                    int(batch["medicine_id"]),
                    batch_id,
                    "Adjustment",
                    prev_med_qty,
                    0,
                    prev_med_qty,
                    current_user.user_id,
                    f"Expired batch {batch['batch_number']} disposal ({delta_int} units): {clean_notes}",
                )
            else:
                record_stock_movement(
                    conn,
                    int(batch["medicine_id"]),
                    batch_id,
                    "Adjustment",
                    prev_med_qty,
                    qty_diff_med,
                    new_med_qty,
                    current_user.user_id,
                    f"Batch {batch['batch_number']}: {clean_notes}",
                )

            if abs(delta_int) >= 10:
                add_notification(
                    conn,
                    f"Stock adjustment: {batch['medicine_name']} (Batch {batch['batch_number']}) adjusted by {delta_int:+d} units ({clean_notes}).",
                    "stock_adjustment",
                    "medicine",
                    int(batch["medicine_id"]),
                )

            record_activity(
                conn,
                current_user,
                "Stock Adjustment",
                f"Adjusted '{batch['medicine_name']}' Batch {batch['batch_number']} by {delta_int:+d} ({clean_notes}).",
            )
            return new_med_qty

    def list_stock_movements(
        self,
        current_user: UserSession | None,
        movement_type: str = "All",
        search: str = "",
        medicine_id: int | None = None,
        limit: int = 300,
    ) -> list[dict[str, Any]]:
        """List stock movements audit trail (Admin only)."""
        require_permission(current_user, Permission.VIEW_INVENTORY)

        clauses: list[str] = []
        params: list[Any] = []

        if movement_type and movement_type != "All":
            clauses.append("sm.movement_type = ?")
            params.append(movement_type)

        if medicine_id is not None:
            clauses.append("sm.medicine_id = ?")
            params.append(int(medicine_id))

        clean = search.strip()
        if clean:
            like = f"%{clean}%"
            clauses.append("(m.medicine_name LIKE ? OR b.batch_number LIKE ? OR u.username LIKE ? OR sm.notes LIKE ?)")
            params.extend([like, like, like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT sm.*, m.medicine_name, COALESCE(b.batch_number, '-') AS batch_number,
                   u.username AS performed_by
            FROM stock_movements sm
            JOIN medicines m ON m.medicine_id = sm.medicine_id
            LEFT JOIN batches b ON b.batch_id = sm.batch_id
            JOIN users u ON u.user_id = sm.user_id
            {where_sql}
            ORDER BY sm.movement_id DESC
            LIMIT ?
        """
        params.append(int(limit))
        with self.db.read_only() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]
