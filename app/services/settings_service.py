"""System settings management service."""

from __future__ import annotations

from typing import Any

from app.auth.permissions import Permission, UserSession, require_permission
from app.config import DEFAULT_SETTINGS
from app.database.connection import DatabaseManager
from app.services.activity_service import record_activity
from app.services.exceptions import ValidationError


class SettingsService:
    """Reads and updates persistent application settings."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def get_all_settings(self) -> dict[str, str]:
        """Return all settings merged with defaults."""
        result = dict(DEFAULT_SETTINGS)
        with self.db.read_only() as conn:
            rows = conn.execute("SELECT setting_key, setting_value FROM settings").fetchall()
            for r in rows:
                result[r["setting_key"]] = r["setting_value"]
        return result

    def get_int(self, key: str, default: int) -> int:
        """Read an integer setting safely."""
        settings = self.get_all_settings()
        try:
            return int(settings.get(key, default))
        except (TypeError, ValueError):
            return default

    def get_currency_symbol(self) -> str:
        """Return configured currency symbol."""
        return self.get_all_settings().get("currency_symbol", "$") or "$"

    def update_settings(
        self, current_user: UserSession | None, updates: dict[str, Any]
    ) -> dict[str, str]:
        """Validate and persist updated settings (Admin only)."""
        require_permission(current_user, Permission.MANAGE_SETTINGS)

        pharmacy_name = str(updates.get("pharmacy_name", "")).strip()
        if not pharmacy_name:
            raise ValidationError("Pharmacy name cannot be empty.")

        currency = str(updates.get("currency_symbol", "$")).strip()
        if not currency or len(currency) > 5:
            raise ValidationError("Currency symbol must be 1 to 5 characters.")

        try:
            expiry_days = int(updates.get("expiry_warning_days", 30))
            if expiry_days < 1 or expiry_days > 365:
                raise ValueError
        except (TypeError, ValueError):
            raise ValidationError("Expiry warning days must be between 1 and 365.")

        try:
            min_stock = int(updates.get("default_min_stock", 15))
            if min_stock < 0 or min_stock > 10000:
                raise ValueError
        except (TypeError, ValueError):
            raise ValidationError("Default minimum stock must be 0 or greater.")

        clean_payload = {
            "pharmacy_name": pharmacy_name,
            "pharmacy_address": str(updates.get("pharmacy_address", "")).strip(),
            "pharmacy_phone": str(updates.get("pharmacy_phone", "")).strip(),
            "currency_symbol": currency,
            "expiry_warning_days": str(expiry_days),
            "default_min_stock": str(min_stock),
            "allow_sales_view_customers": "1"
            if str(updates.get("allow_sales_view_customers", "1")) in ("1", "True", "true")
            else "0",
        }

        with self.db.transaction() as conn:
            for key, val in clean_payload.items():
                conn.execute(
                    """
                    INSERT INTO settings (setting_key, setting_value, updated_at)
                    VALUES (?, ?, datetime('now', 'localtime'))
                    ON CONFLICT(setting_key) DO UPDATE SET
                        setting_value = excluded.setting_value,
                        updated_at = datetime('now', 'localtime')
                    """,
                    (key, val),
                )
            record_activity(
                conn,
                current_user,
                "Update Settings",
                f"Updated pharmacy system settings for '{pharmacy_name}'.",
            )

        return self.get_all_settings()
