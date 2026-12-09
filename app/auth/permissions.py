"""Role-based access control (RBAC) permissions and enforcement."""

from __future__ import annotations

from dataclasses import dataclass
from typing import FrozenSet


class AuthorizationError(PermissionError):
    """Raised when a user attempts an action outside their role permissions."""


class Permission:
    """Application permission constants."""

    VIEW_ADMIN_DASHBOARD = "view_admin_dashboard"
    VIEW_SALES_DASHBOARD = "view_sales_dashboard"

    VIEW_MEDICINES = "view_medicines"
    MANAGE_MEDICINES = "manage_medicines"
    MANAGE_CATEGORIES = "manage_categories"

    VIEW_INVENTORY = "view_inventory"
    MANAGE_INVENTORY = "manage_inventory"

    CREATE_SALE = "create_sale"
    RETURN_SALE = "return_sale"
    VIEW_ALL_SALES = "view_all_sales"
    VIEW_OWN_SALES = "view_own_sales"

    MANAGE_PURCHASES = "manage_purchases"
    MANAGE_SUPPLIERS = "manage_suppliers"

    VIEW_CUSTOMERS = "view_customers"
    MANAGE_CUSTOMERS = "manage_customers"

    VIEW_REPORTS = "view_reports"
    VIEW_NOTIFICATIONS = "view_notifications"
    MANAGE_NOTIFICATIONS = "manage_notifications"

    MANAGE_USERS = "manage_users"
    VIEW_ACTIVITY_LOGS = "view_activity_logs"
    MANAGE_SETTINGS = "manage_settings"


ROLE_PERMISSIONS: dict[str, FrozenSet[str]] = {
    "Admin": frozenset(
        {
            Permission.VIEW_ADMIN_DASHBOARD,
            Permission.VIEW_SALES_DASHBOARD,
            Permission.VIEW_MEDICINES,
            Permission.MANAGE_MEDICINES,
            Permission.MANAGE_CATEGORIES,
            Permission.VIEW_INVENTORY,
            Permission.MANAGE_INVENTORY,
            Permission.CREATE_SALE,
            Permission.RETURN_SALE,
            Permission.VIEW_ALL_SALES,
            Permission.VIEW_OWN_SALES,
            Permission.MANAGE_PURCHASES,
            Permission.MANAGE_SUPPLIERS,
            Permission.VIEW_CUSTOMERS,
            Permission.MANAGE_CUSTOMERS,
            Permission.VIEW_REPORTS,
            Permission.VIEW_NOTIFICATIONS,
            Permission.MANAGE_NOTIFICATIONS,
            Permission.MANAGE_USERS,
            Permission.VIEW_ACTIVITY_LOGS,
            Permission.MANAGE_SETTINGS,
        }
    ),
    "Sales": frozenset(
        {
            Permission.VIEW_SALES_DASHBOARD,
            Permission.VIEW_MEDICINES,
            Permission.CREATE_SALE,
            Permission.VIEW_OWN_SALES,
            Permission.VIEW_CUSTOMERS,
            Permission.VIEW_NOTIFICATIONS,
            Permission.MANAGE_NOTIFICATIONS,
        }
    ),
}


@dataclass(frozen=True)
class UserSession:
    """Authenticated user identity and role."""

    user_id: int
    username: str
    full_name: str
    email: str
    role_id: int
    role_name: str
    is_active: bool

    def has_permission(self, permission: str) -> bool:
        """Return True if the user is active and holds the requested permission."""
        if not self.is_active:
            return False
        perms = ROLE_PERMISSIONS.get(self.role_name, frozenset())
        return permission in perms


def require_permission(user: UserSession | None, permission: str) -> UserSession:
    """Validate that `user` is authenticated and holds `permission`."""
    if user is None:
        raise AuthorizationError("Authentication is required to perform this action.")
    if not user.is_active:
        raise AuthorizationError("Your account is deactivated. Contact an administrator.")
    if not user.has_permission(permission):
        raise AuthorizationError(
            f"Access denied: role '{user.role_name}' does not have '{permission}' permission."
        )
    return user
