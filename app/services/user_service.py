"""User and role management service (Admin only)."""

from __future__ import annotations

from typing import Any

from app.auth.permissions import Permission, UserSession, require_permission
from app.auth.security import hash_password
from app.database.connection import DatabaseManager
from app.services.activity_service import record_activity
from app.services.exceptions import BusinessRuleError, NotFoundError, ValidationError


class UserService:
    """Manage user accounts, roles, activation status, and password resets."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def list_roles(self, current_user: UserSession | None) -> list[dict[str, Any]]:
        """Return available roles."""
        require_permission(current_user, Permission.MANAGE_USERS)
        with self.db.read_only() as conn:
            return [
                dict(r)
                for r in conn.execute("SELECT role_id, role_name, description FROM roles ORDER BY role_id").fetchall()
            ]

    def list_users(
        self, current_user: UserSession | None, search: str = ""
    ) -> list[dict[str, Any]]:
        """List all user accounts (Admin only)."""
        require_permission(current_user, Permission.MANAGE_USERS)

        clauses: list[str] = []
        params: list[Any] = []
        clean = search.strip()
        if clean:
            like = f"%{clean}%"
            clauses.append("(u.username LIKE ? OR u.full_name LIKE ? OR u.email LIKE ? OR r.role_name LIKE ?)")
            params.extend([like, like, like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT u.user_id, u.username, u.full_name, u.email, u.role_id,
                   r.role_name, u.is_active, u.created_at, u.updated_at
            FROM users u
            JOIN roles r ON r.role_id = u.role_id
            {where_sql}
            ORDER BY u.user_id ASC
        """
        with self.db.read_only() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def create_user(
        self, current_user: UserSession | None, data: dict[str, Any]
    ) -> int:
        """Create a new user account (Admin only)."""
        require_permission(current_user, Permission.MANAGE_USERS)

        username = str(data.get("username", "")).strip()
        full_name = str(data.get("full_name", "")).strip()
        email = str(data.get("email", "")).strip()
        password = str(data.get("password", ""))
        is_active = 1 if bool(data.get("is_active", True)) else 0

        if len(username) < 3 or " " in username:
            raise ValidationError("Username must be at least 3 characters without spaces.")
        if not full_name:
            raise ValidationError("Full name is required.")
        if len(password) < 6:
            raise ValidationError("Password must be at least 6 characters.")
        if email and "@" not in email:
            raise ValidationError("Please enter a valid email address.")

        try:
            role_id = int(data["role_id"])
        except (KeyError, TypeError, ValueError):
            raise ValidationError("Please select a valid role.")

        with self.db.transaction() as conn:
            dup = conn.execute(
                "SELECT user_id FROM users WHERE lower(username) = lower(?)",
                (username,),
            ).fetchone()
            if dup:
                raise ValidationError(f"Username '{username}' is already taken.")

            role = conn.execute(
                "SELECT role_name FROM roles WHERE role_id = ?",
                (role_id,),
            ).fetchone()
            if not role:
                raise ValidationError("Selected role does not exist.")

            cur = conn.execute(
                """
                INSERT INTO users (username, password_hash, full_name, email, role_id, is_active)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (username, hash_password(password), full_name, email, role_id, is_active),
            )
            uid = int(cur.lastrowid)
            record_activity(
                conn,
                current_user,
                "Create User",
                f"Created user '{username}' with role '{role['role_name']}'.",
            )
            return uid

    def update_user(
        self, current_user: UserSession | None, user_id: int, data: dict[str, Any]
    ) -> None:
        """Update user profile, role, and active status while protecting the last active Admin."""
        require_permission(current_user, Permission.MANAGE_USERS)

        full_name = str(data.get("full_name", "")).strip()
        email = str(data.get("email", "")).strip()
        is_active = 1 if bool(data.get("is_active", True)) else 0

        if not full_name:
            raise ValidationError("Full name is required.")
        if email and "@" not in email:
            raise ValidationError("Please enter a valid email address.")

        try:
            role_id = int(data["role_id"])
        except (KeyError, TypeError, ValueError):
            raise ValidationError("Please select a valid role.")

        with self.db.transaction() as conn:
            existing = conn.execute(
                """
                SELECT u.user_id, u.username, u.is_active, r.role_name
                FROM users u
                JOIN roles r ON r.role_id = u.role_id
                WHERE u.user_id = ?
                """,
                (user_id,),
            ).fetchone()
            if not existing:
                raise NotFoundError("User not found.")

            new_role = conn.execute(
                "SELECT role_name FROM roles WHERE role_id = ?",
                (role_id,),
            ).fetchone()
            if not new_role:
                raise ValidationError("Selected role does not exist.")

            # Protect last active Admin
            if existing["role_name"] == "Admin" and existing["is_active"] == 1:
                if new_role["role_name"] != "Admin" or is_active == 0:
                    active_admins = conn.execute(
                        """
                        SELECT COUNT(*) AS cnt
                        FROM users u
                        JOIN roles r ON r.role_id = u.role_id
                        WHERE r.role_name = 'Admin' AND u.is_active = 1
                        """
                    ).fetchone()["cnt"]
                    if active_admins <= 1:
                        raise BusinessRuleError(
                            "Cannot deactivate or demote the last active Admin account."
                        )

            conn.execute(
                """
                UPDATE users
                SET full_name = ?, email = ?, role_id = ?, is_active = ?,
                    updated_at = datetime('now', 'localtime')
                WHERE user_id = ?
                """,
                (full_name, email, role_id, is_active, user_id),
            )
            record_activity(
                conn,
                current_user,
                "Edit User",
                f"Updated user '{existing['username']}' (Role: {new_role['role_name']}, Active: {bool(is_active)}).",
            )

    def set_user_active(
        self, current_user: UserSession | None, user_id: int, active: bool
    ) -> None:
        """Activate or deactivate a user account (Admin only)."""
        require_permission(current_user, Permission.MANAGE_USERS)

        with self.db.transaction() as conn:
            row = conn.execute(
                """
                SELECT u.user_id, u.username, u.is_active, r.role_name
                FROM users u
                JOIN roles r ON r.role_id = u.role_id
                WHERE u.user_id = ?
                """,
                (user_id,),
            ).fetchone()
            if not row:
                raise NotFoundError("User not found.")

            if not active and row["role_name"] == "Admin" and row["is_active"] == 1:
                active_admins = conn.execute(
                    """
                    SELECT COUNT(*) AS cnt
                    FROM users u
                    JOIN roles r ON r.role_id = u.role_id
                    WHERE r.role_name = 'Admin' AND u.is_active = 1
                    """
                ).fetchone()["cnt"]
                if active_admins <= 1:
                    raise BusinessRuleError(
                        "Cannot deactivate the last active Admin account."
                    )

            conn.execute(
                "UPDATE users SET is_active = ?, updated_at = datetime('now', 'localtime') WHERE user_id = ?",
                (1 if active else 0, user_id),
            )
            action = "Activate User" if active else "Deactivate User"
            record_activity(
                conn,
                current_user,
                action,
                f"{'Activated' if active else 'Deactivated'} user '{row['username']}'.",
            )

    def reset_password(
        self, current_user: UserSession | None, user_id: int, new_password: str
    ) -> None:
        """Reset a user's password (Admin only)."""
        require_permission(current_user, Permission.MANAGE_USERS)
        if len(new_password) < 6:
            raise ValidationError("New password must be at least 6 characters.")

        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT username FROM users WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            if not row:
                raise NotFoundError("User not found.")

            conn.execute(
                """
                UPDATE users
                SET password_hash = ?, updated_at = datetime('now', 'localtime')
                WHERE user_id = ?
                """,
                (hash_password(new_password), user_id),
            )
            record_activity(
                conn,
                current_user,
                "Reset Password",
                f"Reset password for user '{row['username']}'.",
            )

    def get_user_activity(
        self, current_user: UserSession | None, user_id: int, limit: int = 50
    ) -> list[dict[str, Any]]:
        """Return activity logs for a specific user (Admin only)."""
        require_permission(current_user, Permission.MANAGE_USERS)
        with self.db.read_only() as conn:
            rows = conn.execute(
                """
                SELECT log_id, action, description, created_at
                FROM activity_logs
                WHERE user_id = ?
                ORDER BY log_id DESC
                LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()
            return [dict(r) for r in rows]
