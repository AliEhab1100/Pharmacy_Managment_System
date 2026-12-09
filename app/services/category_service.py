"""Medicine category management service."""

from __future__ import annotations

from typing import Any

from app.auth.permissions import Permission, UserSession, require_permission
from app.database.connection import DatabaseManager
from app.services.activity_service import record_activity
from app.services.exceptions import BusinessRuleError, NotFoundError, ValidationError


class CategoryService:
    """CRUD and query operations for medicine categories."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def list_categories(
        self, current_user: UserSession | None, search: str = ""
    ) -> list[dict[str, Any]]:
        """List categories with medicine count."""
        require_permission(current_user, Permission.VIEW_MEDICINES)

        clauses: list[str] = []
        params: list[Any] = []
        clean = search.strip()
        if clean:
            like = f"%{clean}%"
            clauses.append("(c.category_name LIKE ? OR c.description LIKE ?)")
            params.extend([like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT c.category_id, c.category_name, c.description, c.created_at,
                   COUNT(m.medicine_id) AS medicine_count
            FROM categories c
            LEFT JOIN medicines m ON m.category_id = c.category_id
            {where_sql}
            GROUP BY c.category_id
            ORDER BY c.category_name ASC
        """
        with self.db.read_only() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def create_category(
        self, current_user: UserSession | None, category_name: str, description: str = ""
    ) -> int:
        """Create a new medicine category (Admin only)."""
        require_permission(current_user, Permission.MANAGE_CATEGORIES)
        clean_name = category_name.strip()
        if not clean_name:
            raise ValidationError("Category name is required.")

        with self.db.transaction() as conn:
            dup = conn.execute(
                "SELECT category_id FROM categories WHERE lower(category_name) = lower(?)",
                (clean_name,),
            ).fetchone()
            if dup:
                raise ValidationError(f"Category '{clean_name}' already exists.")

            cur = conn.execute(
                "INSERT INTO categories (category_name, description) VALUES (?, ?)",
                (clean_name, description.strip()),
            )
            cat_id = int(cur.lastrowid)
            record_activity(
                conn,
                current_user,
                "Add Category",
                f"Created category '{clean_name}' (ID #{cat_id}).",
            )
            return cat_id

    def update_category(
        self,
        current_user: UserSession | None,
        category_id: int,
        category_name: str,
        description: str = "",
    ) -> None:
        """Update an existing medicine category (Admin only)."""
        require_permission(current_user, Permission.MANAGE_CATEGORIES)
        clean_name = category_name.strip()
        if not clean_name:
            raise ValidationError("Category name is required.")

        with self.db.transaction() as conn:
            existing = conn.execute(
                "SELECT category_id FROM categories WHERE category_id = ?",
                (category_id,),
            ).fetchone()
            if not existing:
                raise NotFoundError("Category not found.")

            dup = conn.execute(
                """
                SELECT category_id FROM categories
                WHERE lower(category_name) = lower(?) AND category_id != ?
                """,
                (clean_name, category_id),
            ).fetchone()
            if dup:
                raise ValidationError(f"Category '{clean_name}' already exists.")

            conn.execute(
                """
                UPDATE categories
                SET category_name = ?, description = ?
                WHERE category_id = ?
                """,
                (clean_name, description.strip(), category_id),
            )
            record_activity(
                conn,
                current_user,
                "Edit Category",
                f"Updated category #{category_id} to '{clean_name}'.",
            )

    def delete_category(self, current_user: UserSession | None, category_id: int) -> None:
        """Delete an unused category (Admin only)."""
        require_permission(current_user, Permission.MANAGE_CATEGORIES)

        with self.db.transaction() as conn:
            cat = conn.execute(
                "SELECT category_name FROM categories WHERE category_id = ?",
                (category_id,),
            ).fetchone()
            if not cat:
                raise NotFoundError("Category not found.")

            usage = conn.execute(
                "SELECT COUNT(*) AS cnt FROM medicines WHERE category_id = ?",
                (category_id,),
            ).fetchone()
            if usage and int(usage["cnt"]) > 0:
                raise BusinessRuleError(
                    f"Cannot delete '{cat['category_name']}': {usage['cnt']} medicine(s) are assigned to it."
                )

            conn.execute("DELETE FROM categories WHERE category_id = ?", (category_id,))
            record_activity(
                conn,
                current_user,
                "Delete Category",
                f"Deleted unused category '{cat['category_name']}' (#{category_id}).",
            )
