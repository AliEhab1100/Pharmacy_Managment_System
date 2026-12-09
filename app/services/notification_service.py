"""In-app notification generation and management service."""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from typing import Any

from app.auth.permissions import Permission, UserSession, require_permission
from app.config import DEFAULT_EXPIRY_WARNING_DAYS
from app.database.connection import DatabaseManager


def add_notification(
    conn: sqlite3.Connection,
    message: str,
    notif_type: str,
    related_entity: str = "",
    related_id: int | None = None,
) -> None:
    """Insert a notification within an existing transaction."""
    conn.execute(
        """
        INSERT INTO notifications (message, type, related_entity, related_id, is_read)
        VALUES (?, ?, ?, ?, 0)
        """,
        (message.strip(), notif_type, related_entity, related_id),
    )


def _insert_if_no_unread(
    conn: sqlite3.Connection,
    message: str,
    notif_type: str,
    related_entity: str,
    related_id: int,
) -> None:
    """Create a system alert notification only if an identical unread one doesn't exist."""
    existing = conn.execute(
        """
        SELECT notification_id FROM notifications
        WHERE type = ? AND related_entity = ? AND related_id = ? AND is_read = 0
        """,
        (notif_type, related_entity, related_id),
    ).fetchone()
    if existing:
        conn.execute(
            "UPDATE notifications SET message = ? WHERE notification_id = ?",
            (message, existing["notification_id"]),
        )
    else:
        add_notification(conn, message, notif_type, related_entity, related_id)


def sync_inventory_alerts(
    conn: sqlite3.Connection, expiry_warning_days: int = DEFAULT_EXPIRY_WARNING_DAYS
) -> None:
    """Refresh inventory notifications for low stock, out of stock, expiring, and expired items."""
    today = date.today()
    warn_limit = (today + timedelta(days=expiry_warning_days)).isoformat()
    today_str = today.isoformat()

    # Auto-resolve stale unread low_stock / out_of_stock alerts when stock is replenished
    conn.execute(
        """
        DELETE FROM notifications
        WHERE type = 'out_of_stock' AND related_entity = 'medicine' AND is_read = 0
          AND related_id IN (SELECT medicine_id FROM medicines WHERE current_stock_qty > 0 OR status = 'Inactive')
        """
    )
    conn.execute(
        """
        DELETE FROM notifications
        WHERE type = 'low_stock' AND related_entity = 'medicine' AND is_read = 0
          AND related_id IN (
              SELECT medicine_id FROM medicines
              WHERE current_stock_qty = 0 OR current_stock_qty > min_stock_level OR status = 'Inactive'
          )
        """
    )

    # Low stock
    low_rows = conn.execute(
        """
        SELECT medicine_id, medicine_name, current_stock_qty, min_stock_level
        FROM medicines
        WHERE status = 'Active' AND current_stock_qty > 0 AND current_stock_qty <= min_stock_level
        """
    ).fetchall()
    for r in low_rows:
        _insert_if_no_unread(
            conn,
            f"Low stock alert: {r['medicine_name']} has {r['current_stock_qty']} units remaining (min {r['min_stock_level']}).",
            "low_stock",
            "medicine",
            int(r["medicine_id"]),
        )

    # Out of stock
    oos_rows = conn.execute(
        """
        SELECT medicine_id, medicine_name
        FROM medicines
        WHERE status = 'Active' AND current_stock_qty = 0
        """
    ).fetchall()
    for r in oos_rows:
        _insert_if_no_unread(
            conn,
            f"Out of stock: {r['medicine_name']} has 0 available units.",
            "out_of_stock",
            "medicine",
            int(r["medicine_id"]),
        )

    # Expiring soon
    exp_soon = conn.execute(
        """
        SELECT b.batch_id, b.batch_number, b.expiry_date, m.medicine_name
        FROM batches b
        JOIN medicines m ON m.medicine_id = b.medicine_id
        WHERE b.status = 'Active' AND b.quantity > 0
          AND date(b.expiry_date) >= date(?)
          AND date(b.expiry_date) <= date(?)
        """,
        (today_str, warn_limit),
    ).fetchall()
    for b in exp_soon:
        _insert_if_no_unread(
            conn,
            f"Expiring soon: {b['medicine_name']} (Batch {b['batch_number']}) expires on {b['expiry_date']}.",
            "expiring_soon",
            "batch",
            int(b["batch_id"]),
        )

    # Expired
    expired_rows = conn.execute(
        """
        SELECT b.batch_id, b.batch_number, b.expiry_date, b.quantity, m.medicine_name
        FROM batches b
        JOIN medicines m ON m.medicine_id = b.medicine_id
        WHERE (b.status = 'Expired' OR date(b.expiry_date) < date(?)) AND b.quantity > 0
        """,
        (today_str,),
    ).fetchall()
    for b in expired_rows:
        _insert_if_no_unread(
            conn,
            f"Expired batch: {b['medicine_name']} (Batch {b['batch_number']}, {b['quantity']} units) expired on {b['expiry_date']} and is blocked from sale.",
            "expired",
            "batch",
            int(b["batch_id"]),
        )


class NotificationService:
    """Service for viewing and acknowledging in-app notifications."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def refresh_alerts(self, expiry_warning_days: int = DEFAULT_EXPIRY_WARNING_DAYS) -> None:
        """Synchronize inventory alert notifications with current database state."""
        with self.db.transaction() as conn:
            sync_inventory_alerts(conn, expiry_warning_days)

    def list_notifications(
        self,
        current_user: UserSession | None,
        status_filter: str = "All",
        type_filter: str = "All",
    ) -> list[dict[str, Any]]:
        """List notifications filtered by read status and type."""
        require_permission(current_user, Permission.VIEW_NOTIFICATIONS)

        clauses: list[str] = []
        params: list[Any] = []
        if status_filter == "Unread":
            clauses.append("is_read = 0")
        elif status_filter == "Read":
            clauses.append("is_read = 1")

        if type_filter and type_filter != "All":
            clauses.append("type = ?")
            params.append(type_filter)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT notification_id, message, type, related_entity, related_id, is_read, created_at
            FROM notifications
            {where_sql}
            ORDER BY is_read ASC, notification_id DESC
            LIMIT 250
        """
        with self.db.read_only() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def get_unread_count(self, current_user: UserSession | None) -> int:
        """Return count of unread notifications."""
        require_permission(current_user, Permission.VIEW_NOTIFICATIONS)
        with self.db.read_only() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM notifications WHERE is_read = 0"
            ).fetchone()
            return int(row["cnt"]) if row else 0

    def mark_read(self, current_user: UserSession | None, notification_id: int) -> None:
        """Mark a single notification as read."""
        require_permission(current_user, Permission.MANAGE_NOTIFICATIONS)
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE notifications SET is_read = 1 WHERE notification_id = ?",
                (notification_id,),
            )

    def mark_all_read(self, current_user: UserSession | None) -> None:
        """Mark all unread notifications as read."""
        require_permission(current_user, Permission.MANAGE_NOTIFICATIONS)
        with self.db.transaction() as conn:
            conn.execute("UPDATE notifications SET is_read = 1 WHERE is_read = 0")
