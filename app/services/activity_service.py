"""Activity logging service (Admin-only read, internal write helper)."""

from __future__ import annotations

import sqlite3
from typing import Any

from app.auth.permissions import Permission, UserSession, require_permission
from app.database.connection import DatabaseManager


def record_activity(
    conn: sqlite3.Connection,
    user: UserSession | None,
    action: str,
    description: str,
) -> None:
    """Insert an activity log row within an existing database transaction."""
    user_id = user.user_id if user else None
    username = user.username if user else "system"
    conn.execute(
        """
        INSERT INTO activity_logs (user_id, username, action, description)
        VALUES (?, ?, ?, ?)
        """,
        (user_id, username, action.strip(), description.strip()),
    )


class ActivityService:
    """Service for querying system audit and activity logs."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def list_logs(
        self,
        current_user: UserSession | None,
        search: str = "",
        action_filter: str = "All",
        limit: int = 300,
    ) -> list[dict[str, Any]]:
        """Return recent activity logs (Admin only)."""
        require_permission(current_user, Permission.VIEW_ACTIVITY_LOGS)

        clauses: list[str] = []
        params: list[Any] = []

        clean_search = search.strip()
        if clean_search:
            like = f"%{clean_search}%"
            clauses.append("(username LIKE ? OR action LIKE ? OR description LIKE ?)")
            params.extend([like, like, like])

        if action_filter and action_filter != "All":
            clauses.append("action = ?")
            params.append(action_filter)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT log_id, user_id, username, action, description, created_at
            FROM activity_logs
            {where_sql}
            ORDER BY log_id DESC
            LIMIT ?
        """
        params.append(int(limit))

        with self.db.read_only() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def list_action_types(self, current_user: UserSession | None) -> list[str]:
        """Return distinct logged action names for filtering."""
        require_permission(current_user, Permission.VIEW_ACTIVITY_LOGS)
        with self.db.read_only() as conn:
            rows = conn.execute(
                "SELECT DISTINCT action FROM activity_logs ORDER BY action ASC"
            ).fetchall()
            return [r["action"] for r in rows]
