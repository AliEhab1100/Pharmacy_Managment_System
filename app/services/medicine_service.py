"""Medicine catalog management service."""

from __future__ import annotations

from typing import Any

from app.auth.permissions import Permission, UserSession, require_permission
from app.database.connection import DatabaseManager
from app.services.activity_service import record_activity
from app.services.exceptions import BusinessRuleError, NotFoundError, ValidationError
from app.services.notification_service import sync_inventory_alerts

ALLOWED_SORT_COLUMNS = {
    "medicine_id": "m.medicine_id",
    "medicine_name": "m.medicine_name",
    "barcode": "m.barcode",
    "category_name": "c.category_name",
    "selling_price": "m.selling_price",
    "current_stock_qty": "m.current_stock_qty",
    "min_stock_level": "m.min_stock_level",
    "status": "m.status",
}


class MedicineService:
    """CRUD, search, filter, and sorting for medicines."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    @staticmethod
    def _validate_payload(data: dict[str, Any]) -> dict[str, Any]:
        name = str(data.get("medicine_name", "")).strip()
        barcode = str(data.get("barcode", "")).strip()
        active_ingredient = str(data.get("active_ingredient", "")).strip()
        manufacturer = str(data.get("manufacturer", "")).strip()
        description = str(data.get("description", "")).strip()
        storage_location = str(data.get("storage_location", "")).strip()
        status = str(data.get("status", "Active")).strip()

        if not name:
            raise ValidationError("Medicine name is required.")
        if not barcode:
            raise ValidationError("Barcode is required.")
        if len(barcode) < 4:
            raise ValidationError("Barcode must be at least 4 characters.")
        if not active_ingredient:
            raise ValidationError("Active ingredient is required.")
        if not manufacturer:
            raise ValidationError("Manufacturer is required.")
        if status not in ("Active", "Inactive"):
            raise ValidationError("Status must be 'Active' or 'Inactive'.")

        try:
            category_id = int(data["category_id"])
        except (KeyError, TypeError, ValueError):
            raise ValidationError("Please select a valid category.")

        try:
            selling_price = float(data["selling_price"])
            if selling_price < 0:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise ValidationError("Selling price must be a valid non-negative number.")

        try:
            min_stock_level = int(data["min_stock_level"])
            if min_stock_level < 0:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise ValidationError("Minimum stock level must be a non-negative integer.")

        return {
            "medicine_name": name,
            "barcode": barcode,
            "category_id": category_id,
            "active_ingredient": active_ingredient,
            "manufacturer": manufacturer,
            "description": description,
            "selling_price": round(selling_price, 2),
            "min_stock_level": min_stock_level,
            "storage_location": storage_location,
            "status": status,
        }

    def list_medicines(
        self,
        current_user: UserSession | None,
        search: str = "",
        category_id: int | None = None,
        status: str = "All",
        stock_filter: str = "All",
        sort_by: str = "medicine_name",
        sort_desc: bool = False,
    ) -> list[dict[str, Any]]:
        """List medicines with search, category/stock filters, and sorting."""
        require_permission(current_user, Permission.VIEW_MEDICINES)

        clauses: list[str] = []
        params: list[Any] = []

        clean_search = search.strip()
        if clean_search:
            like = f"%{clean_search}%"
            clauses.append(
                "(m.medicine_name LIKE ? OR m.barcode LIKE ? OR m.active_ingredient LIKE ? OR m.manufacturer LIKE ?)"
            )
            params.extend([like, like, like, like])

        if category_id is not None:
            clauses.append("m.category_id = ?")
            params.append(int(category_id))

        if status in ("Active", "Inactive"):
            clauses.append("m.status = ?")
            params.append(status)

        if stock_filter == "Low Stock":
            clauses.append("m.current_stock_qty > 0 AND m.current_stock_qty <= m.min_stock_level")
        elif stock_filter == "Out of Stock":
            clauses.append("m.current_stock_qty = 0")
        elif stock_filter == "In Stock":
            clauses.append("m.current_stock_qty > 0")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sort_col = ALLOWED_SORT_COLUMNS.get(sort_by, "m.medicine_name")
        direction = "DESC" if sort_desc else "ASC"

        sql = f"""
            SELECT m.*, c.category_name
            FROM medicines m
            JOIN categories c ON c.category_id = m.category_id
            {where_sql}
            ORDER BY {sort_col} {direction}, m.medicine_id ASC
        """
        with self.db.read_only() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def get_medicine(self, current_user: UserSession | None, medicine_id: int) -> dict[str, Any]:
        """Return full medicine details along with its batches."""
        require_permission(current_user, Permission.VIEW_MEDICINES)
        with self.db.read_only() as conn:
            row = conn.execute(
                """
                SELECT m.*, c.category_name
                FROM medicines m
                JOIN categories c ON c.category_id = m.category_id
                WHERE m.medicine_id = ?
                """,
                (medicine_id,),
            ).fetchone()
            if not row:
                raise NotFoundError(f"Medicine #{medicine_id} not found.")
            med = dict(row)
            batches = conn.execute(
                """
                SELECT b.*, s.company_name AS supplier_name
                FROM batches b
                LEFT JOIN suppliers s ON s.supplier_id = b.supplier_id
                WHERE b.medicine_id = ?
                ORDER BY date(b.expiry_date) ASC, b.batch_id ASC
                """,
                (medicine_id,),
            ).fetchall()
            med["batches"] = [dict(b) for b in batches]
            return med

    def find_by_barcode(
        self, current_user: UserSession | None, barcode: str
    ) -> dict[str, Any] | None:
        """Find a single medicine by exact barcode."""
        require_permission(current_user, Permission.VIEW_MEDICINES)
        clean = barcode.strip()
        if not clean:
            return None
        with self.db.read_only() as conn:
            row = conn.execute(
                """
                SELECT m.*, c.category_name
                FROM medicines m
                JOIN categories c ON c.category_id = m.category_id
                WHERE m.barcode = ?
                """,
                (clean,),
            ).fetchone()
            return dict(row) if row else None

    def create_medicine(
        self, current_user: UserSession | None, data: dict[str, Any]
    ) -> int:
        """Create a new medicine (Admin only). Initial stock is 0 until batches/purchases arrive."""
        require_permission(current_user, Permission.MANAGE_MEDICINES)
        clean = self._validate_payload(data)

        with self.db.transaction() as conn:
            cat = conn.execute(
                "SELECT category_id FROM categories WHERE category_id = ?",
                (clean["category_id"],),
            ).fetchone()
            if not cat:
                raise ValidationError("Selected category does not exist.")

            dup = conn.execute(
                "SELECT medicine_id FROM medicines WHERE barcode = ?",
                (clean["barcode"],),
            ).fetchone()
            if dup:
                raise ValidationError(
                    f"Barcode '{clean['barcode']}' is already assigned to another medicine."
                )

            cur = conn.execute(
                """
                INSERT INTO medicines (
                    medicine_name, barcode, category_id, active_ingredient,
                    manufacturer, description, selling_price, min_stock_level,
                    current_stock_qty, storage_location, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                """,
                (
                    clean["medicine_name"],
                    clean["barcode"],
                    clean["category_id"],
                    clean["active_ingredient"],
                    clean["manufacturer"],
                    clean["description"],
                    clean["selling_price"],
                    clean["min_stock_level"],
                    clean["storage_location"],
                    clean["status"],
                ),
            )
            med_id = int(cur.lastrowid)
            record_activity(
                conn,
                current_user,
                "Add Medicine",
                f"Added medicine '{clean['medicine_name']}' (Barcode: {clean['barcode']}, ID #{med_id}).",
            )
            sync_inventory_alerts(conn)
            return med_id

    def update_medicine(
        self, current_user: UserSession | None, medicine_id: int, data: dict[str, Any]
    ) -> None:
        """Update medicine details (Admin only)."""
        require_permission(current_user, Permission.MANAGE_MEDICINES)
        clean = self._validate_payload(data)

        with self.db.transaction() as conn:
            existing = conn.execute(
                "SELECT medicine_id FROM medicines WHERE medicine_id = ?",
                (medicine_id,),
            ).fetchone()
            if not existing:
                raise NotFoundError(f"Medicine #{medicine_id} not found.")

            dup = conn.execute(
                "SELECT medicine_id FROM medicines WHERE barcode = ? AND medicine_id != ?",
                (clean["barcode"], medicine_id),
            ).fetchone()
            if dup:
                raise ValidationError(
                    f"Barcode '{clean['barcode']}' is already assigned to another medicine."
                )

            conn.execute(
                """
                UPDATE medicines
                SET medicine_name = ?, barcode = ?, category_id = ?, active_ingredient = ?,
                    manufacturer = ?, description = ?, selling_price = ?, min_stock_level = ?,
                    storage_location = ?, status = ?, updated_at = datetime('now', 'localtime')
                WHERE medicine_id = ?
                """,
                (
                    clean["medicine_name"],
                    clean["barcode"],
                    clean["category_id"],
                    clean["active_ingredient"],
                    clean["manufacturer"],
                    clean["description"],
                    clean["selling_price"],
                    clean["min_stock_level"],
                    clean["storage_location"],
                    clean["status"],
                    medicine_id,
                ),
            )
            record_activity(
                conn,
                current_user,
                "Edit Medicine",
                f"Updated medicine #{medicine_id} ('{clean['medicine_name']}').",
            )
            sync_inventory_alerts(conn)

    def toggle_status(
        self, current_user: UserSession | None, medicine_id: int, new_status: str
    ) -> None:
        """Activate or deactivate a medicine (Admin only)."""
        require_permission(current_user, Permission.MANAGE_MEDICINES)
        if new_status not in ("Active", "Inactive"):
            raise ValidationError("Status must be 'Active' or 'Inactive'.")

        with self.db.transaction() as conn:
            med = conn.execute(
                "SELECT medicine_name FROM medicines WHERE medicine_id = ?",
                (medicine_id,),
            ).fetchone()
            if not med:
                raise NotFoundError("Medicine not found.")
            conn.execute(
                "UPDATE medicines SET status = ?, updated_at = datetime('now', 'localtime') WHERE medicine_id = ?",
                (new_status, medicine_id),
            )
            action = "Activate Medicine" if new_status == "Active" else "Deactivate Medicine"
            record_activity(
                conn,
                current_user,
                action,
                f"Set medicine '{med['medicine_name']}' (#{medicine_id}) status to {new_status}.",
            )
            sync_inventory_alerts(conn)

    def delete_medicine(self, current_user: UserSession | None, medicine_id: int) -> None:
        """Delete a medicine if it has no sales/purchase history; otherwise suggest deactivation."""
        require_permission(current_user, Permission.MANAGE_MEDICINES)

        with self.db.transaction() as conn:
            med = conn.execute(
                "SELECT medicine_name FROM medicines WHERE medicine_id = ?",
                (medicine_id,),
            ).fetchone()
            if not med:
                raise NotFoundError("Medicine not found.")

            sale_ref = conn.execute(
                "SELECT COUNT(*) AS cnt FROM sale_items WHERE medicine_id = ?",
                (medicine_id,),
            ).fetchone()["cnt"]
            purchase_ref = conn.execute(
                "SELECT COUNT(*) AS cnt FROM purchase_items WHERE medicine_id = ?",
                (medicine_id,),
            ).fetchone()["cnt"]

            if sale_ref > 0 or purchase_ref > 0:
                raise BusinessRuleError(
                    f"'{med['medicine_name']}' has historical sales or purchase records and cannot be permanently deleted. Please deactivate it instead."
                )

            conn.execute("DELETE FROM medicines WHERE medicine_id = ?", (medicine_id,))
            record_activity(
                conn,
                current_user,
                "Delete Medicine",
                f"Deleted medicine '{med['medicine_name']}' (#{medicine_id}).",
            )
            sync_inventory_alerts(conn)
