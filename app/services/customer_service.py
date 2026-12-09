"""Customer management and purchase history service."""

from __future__ import annotations

from typing import Any

from app.auth.permissions import Permission, UserSession, require_permission
from app.database.connection import DatabaseManager
from app.services.activity_service import record_activity
from app.services.exceptions import NotFoundError, ValidationError


class CustomerService:
    """Manage pharmacy customers and query customer purchase history."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    @staticmethod
    def _validate(data: dict[str, Any]) -> dict[str, str]:
        full_name = str(data.get("full_name", "")).strip()
        phone = str(data.get("phone_number", "")).strip()
        address = str(data.get("address", "")).strip()
        notes = str(data.get("notes", "")).strip()

        if not full_name:
            raise ValidationError("Customer full name is required.")
        if not phone:
            raise ValidationError("Phone number is required.")

        return {
            "full_name": full_name,
            "phone_number": phone,
            "address": address,
            "notes": notes,
        }

    def list_customers(
        self, current_user: UserSession | None, search: str = ""
    ) -> list[dict[str, Any]]:
        """List customers with basic stats (Admin & Sales view)."""
        require_permission(current_user, Permission.VIEW_CUSTOMERS)

        clauses: list[str] = []
        params: list[Any] = []
        clean = search.strip()
        if clean:
            like = f"%{clean}%"
            clauses.append("(c.full_name LIKE ? OR c.phone_number LIKE ? OR c.address LIKE ?)")
            params.extend([like, like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT c.*, COUNT(DISTINCT s.sale_id) AS sale_count,
                   COALESCE(SUM(CASE WHEN s.status = 'Completed' THEN s.total_amount ELSE 0 END), 0) AS total_spent
            FROM customers c
            LEFT JOIN sales s ON s.customer_id = c.customer_id
            {where_sql}
            GROUP BY c.customer_id
            ORDER BY c.full_name ASC
        """
        with self.db.read_only() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def create_customer(
        self, current_user: UserSession | None, data: dict[str, Any]
    ) -> int:
        """Create a new customer (Admin only)."""
        require_permission(current_user, Permission.MANAGE_CUSTOMERS)
        clean = self._validate(data)

        with self.db.transaction() as conn:
            cur = conn.execute(
                """
                INSERT INTO customers (full_name, phone_number, address, notes)
                VALUES (?, ?, ?, ?)
                """,
                (clean["full_name"], clean["phone_number"], clean["address"], clean["notes"]),
            )
            cust_id = int(cur.lastrowid)
            record_activity(
                conn,
                current_user,
                "Add Customer",
                f"Added customer '{clean['full_name']}' (ID #{cust_id}).",
            )
            return cust_id

    def update_customer(
        self, current_user: UserSession | None, customer_id: int, data: dict[str, Any]
    ) -> None:
        """Update customer details (Admin only)."""
        require_permission(current_user, Permission.MANAGE_CUSTOMERS)
        clean = self._validate(data)

        with self.db.transaction() as conn:
            existing = conn.execute(
                "SELECT customer_id FROM customers WHERE customer_id = ?",
                (customer_id,),
            ).fetchone()
            if not existing:
                raise NotFoundError("Customer not found.")

            conn.execute(
                """
                UPDATE customers
                SET full_name = ?, phone_number = ?, address = ?, notes = ?
                WHERE customer_id = ?
                """,
                (
                    clean["full_name"],
                    clean["phone_number"],
                    clean["address"],
                    clean["notes"],
                    customer_id,
                ),
            )
            record_activity(
                conn,
                current_user,
                "Edit Customer",
                f"Updated customer #{customer_id} ('{clean['full_name']}').",
            )

    def get_purchase_history(
        self, current_user: UserSession | None, customer_id: int
    ) -> list[dict[str, Any]]:
        """Return purchase/sale history for a specific customer."""
        require_permission(current_user, Permission.VIEW_CUSTOMERS)
        with self.db.read_only() as conn:
            rows = conn.execute(
                """
                SELECT s.sale_id, s.sale_date, s.status, s.total_amount,
                       GROUP_CONCAT(m.medicine_name || ' x' || si.quantity_sold, ', ') AS items_summary
                FROM sales s
                JOIN sale_items si ON si.sale_id = s.sale_id
                JOIN medicines m ON m.medicine_id = si.medicine_id
                WHERE s.customer_id = ?
                GROUP BY s.sale_id
                ORDER BY s.sale_id DESC
                """,
                (customer_id,),
            ).fetchall()
            return [dict(r) for r in rows]
