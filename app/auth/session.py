"""Authentication service managing login and logout flows."""

from __future__ import annotations

from app.auth.permissions import UserSession
from app.auth.security import verify_password
from app.database.connection import DatabaseManager


class AuthenticationError(ValueError):
    """Raised when login fails due to invalid credentials or inactive account."""


class AuthService:
    """Handles user authentication and session lifecycle."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db
        self.current_user: UserSession | None = None

    def login(self, username: str, password: str) -> UserSession:
        """Authenticate username and password against SQLite and start a session."""
        clean_username = (username or "").strip()
        if not clean_username or not password:
            raise AuthenticationError("Username and password are required.")

        with self.db.transaction() as conn:
            row = conn.execute(
                """
                SELECT u.user_id, u.username, u.password_hash, u.full_name,
                       u.email, u.role_id, r.role_name, u.is_active
                FROM users u
                JOIN roles r ON r.role_id = u.role_id
                WHERE lower(u.username) = lower(?)
                """,
                (clean_username,),
            ).fetchone()

            if not row or not verify_password(password, row["password_hash"]):
                raise AuthenticationError("Invalid username or password.")

            if not bool(row["is_active"]):
                raise AuthenticationError(
                    "This account has been deactivated. Please contact an administrator."
                )

            session = UserSession(
                user_id=int(row["user_id"]),
                username=row["username"],
                full_name=row["full_name"],
                email=row["email"] or "",
                role_id=int(row["role_id"]),
                role_name=row["role_name"],
                is_active=True,
            )
            self.current_user = session

            conn.execute(
                """
                INSERT INTO activity_logs (user_id, username, action, description)
                VALUES (?, ?, ?, ?)
                """,
                (
                    session.user_id,
                    session.username,
                    "User Login",
                    f"User '{session.username}' ({session.role_name}) signed in.",
                ),
            )
            return session

    def logout(self) -> None:
        """Record logout in activity logs and clear current session."""
        if self.current_user is None:
            return
        user = self.current_user
        self.current_user = None
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO activity_logs (user_id, username, action, description)
                VALUES (?, ?, ?, ?)
                """,
                (
                    user.user_id,
                    user.username,
                    "User Logout",
                    f"User '{user.username}' signed out.",
                ),
            )
