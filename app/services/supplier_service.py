"""Supplier management service (Admin only)."""

from __future__ import annotations

from typing import Any

from app.auth.permissions import Permission, UserSession, require_permission
from app.database.connection import DatabaseManager
from app.services.activity_service import record_activity
from app.services.exceptions import BusinessRuleError, NotFoundError, ValidationError


class SupplierService:
    """CRUD and purchase history queries for suppliers."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    @staticmethod
    def _validate(data: dict[str, Any]) -> dict[str, str]:
        supplier_name = str(data.get("supplier_name", "")).strip()
        company_name = str(data.get("company_name", "")).strip()
        phone = str(data.get("phone_number", "")).strip()
        email = str(data.get("email", "")).strip()
        address = str(data.get("address", "")).strip()
        notes = str(data.get("notes", "")).strip()

        if not supplier_name:
            raise ValidationError("Supplier contact name is required.")
        if not company_name:
            raise ValidationError("Company name is required.")
        if not phone:
            raise ValidationError("Phone number is required.")
        if email and "@" not in email:
            raise ValidationError("Please enter a valid email address.")

        return {
            "supplier_name": supplier_name,
            "company_name": company_name,
            "phone_number": phone,
            "email": email,
            "address": address,
            "notes": notes,
        }

    def list_suppliers(
        self, current_user: UserSession | None, search: str = ""
    ) -> list[dict[str, Any]]:
        """List all suppliers with optional search (Admin only)."""
        require_permission(current_user, Permission.MANAGE_SUPPLIERS)

        clauses: list[str] = []
        params: list[Any] = []
        clean = search.strip()
        if clean:
            like = f"%{clean}%"
            clauses.append(
                "(s.supplier_name LIKE ? OR s.company_name LIKE ? OR s.phone_number LIKE ? OR s.email LIKE ?)"
            )
            params.extend([like, like, like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT s.*, COUNT(p.purchase_id) AS purchase_count,
                   COALESCE(SUM(CASE WHEN p.status = 'Received' THEN p.total_cost ELSE 0 END), 0) AS total_purchased
            FROM suppliers s
            LEFT JOIN purchases p ON p.supplier_id = s.supplier_id
            {where_sql}
            GROUP BY s.supplier_id
            ORDER BY s.company_name ASC
        """
        with self.db.read_only() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def create_supplier(
        self, current_user: UserSession | None, data: dict[str, Any]
    ) -> int:
        """Create a new supplier (Admin only)."""
        require_permission(current_user, Permission.MANAGE_SUPPLIERS)
        clean = self._validate(data)

        with self.db.transaction() as conn:
            cur = conn.execute(
                """
                INSERT INTO suppliers (supplier_name, phone_number, email, address, company_name, notes)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    clean["supplier_name"],
                    clean["phone_number"],
                    clean["email"],
                    clean["address"],
                    clean["company_name"],
                    clean["notes"],
                ),
            )
            sup_id = int(cur.lastrowid)
            record_activity(
                conn,
                current_user,
                "Add Supplier",
                f"Added supplier '{clean['company_name']}' (Contact: {clean['supplier_name']}, ID #{sup_id}).",
            )
            return sup_id

    def update_supplier(
        self, current_user: UserSession | None, supplier_id: int, data: dict[str, Any]
    ) -> None:
        """Update supplier information (Admin only)."""
        require_permission(current_user, Permission.MANAGE_SUPPLIERS)
        clean = self._validate(data)

        with self.db.transaction() as conn:
            existing = conn.execute(
                "SELECT supplier_id FROM suppliers WHERE supplier_id = ?",
                (supplier_id,),
            ).fetchone()
            if not existing:
                raise NotFoundError("Supplier not found.")

            conn.execute(
                """
                UPDATE suppliers
                SET supplier_name = ?, phone_number = ?, email = ?,
                    address = ?, company_name = ?, notes = ?
                WHERE supplier_id = ?
                """,
                (
                    clean["supplier_name"],
                    clean["phone_number"],
                    clean["email"],
                    clean["address"],
                    clean["company_name"],
                    clean["notes"],
                    supplier_id,
                ),
            )
            record_activity(
                conn,
                current_user,
                "Edit Supplier",
                f"Updated supplier #{supplier_id} ('{clean['company_name']}').",
            )

    def delete_supplier(self, current_user: UserSession | None, supplier_id: int) -> None:
        """Delete supplier if no purchase orders reference it (Admin only)."""
        require_permission(current_user, Permission.MANAGE_SUPPLIERS)

        with self.db.transaction() as conn:
            sup = conn.execute(
                "SELECT company_name FROM suppliers WHERE supplier_id = ?",
                (supplier_id,),
            ).fetchone()
            if not sup:
                raise NotFoundError("Supplier not found.")

            ref = conn.execute(
                "SELECT COUNT(*) AS cnt FROM purchases WHERE supplier_id = ?",
                (supplier_id,),
            ).fetchone()["cnt"]
            if ref > 0:
                raise BusinessRuleError(
                    f"Cannot delete '{sup['company_name']}': it has {ref} purchase record(s)."
                )

            conn.execute("DELETE FROM suppliers WHERE supplier_id = ?", (supplier_id,))
            record_activity(
                conn,
                current_user,
                "Delete Supplier",
                f"Deleted supplier '{sup['company_name']}' (#{supplier_id}).",
            )

    def get_purchase_history(
        self, current_user: UserSession | None, supplier_id: int
    ) -> list[dict[str, Any]]:
        """Return purchase orders for a supplier (Admin only)."""
        require_permission(current_user, Permission.MANAGE_SUPPLIERS)
        with self.db.read_only() as conn:
            rows = conn.execute(
                """
                SELECT p.purchase_id, p.purchase_date, p.received_date, p.status,
                       p.total_cost, p.notes, COUNT(pi.purchase_item_id) AS item_count
                FROM purchases p
                LEFT JOIN purchase_items pi ON pi.purchase_id = p.purchase_id
                WHERE p.supplier_id = ?
                GROUP BY p.purchase_id
                ORDER BY p.purchase_id DESC
                """,
                (supplier_id,),
            ).fetchall()
            return [dict(r) for r in rows]
