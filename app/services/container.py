"""Application service container and reactive data-change dispatcher."""

from __future__ import annotations

from typing import Callable

from app.auth.session import AuthService
from app.database.connection import DatabaseManager
from app.services.activity_service import ActivityService
from app.services.category_service import CategoryService
from app.services.customer_service import CustomerService
from app.services.inventory_service import InventoryService
from app.services.medicine_service import MedicineService
from app.services.notification_service import NotificationService
from app.services.purchase_service import PurchaseService
from app.services.report_service import ReportService
from app.services.sales_service import SalesService
from app.services.settings_service import SettingsService
from app.services.supplier_service import SupplierService
from app.services.user_service import UserService


class ServiceContainer:
    """Holds instantiated domain services and broadcasts data-change events."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db
        self.auth = AuthService(db)
        self.settings = SettingsService(db)
        self.categories = CategoryService(db)
        self.medicines = MedicineService(db)
        self.inventory = InventoryService(db)
        self.sales = SalesService(db)
        self.purchases = PurchaseService(db)
        self.suppliers = SupplierService(db)
        self.customers = CustomerService(db)
        self.reports = ReportService(db)
        self.notifications = NotificationService(db)
        self.users = UserService(db)
        self.activity = ActivityService(db)
        self._listeners: list[Callable[[], None]] = []

    def subscribe(self, listener: Callable[[], None]) -> None:
        """Register a UI callback notified whenever database state changes."""
        if listener not in self._listeners:
            self._listeners.append(listener)

    def unsubscribe(self, listener: Callable[[], None]) -> None:
        """Remove a previously registered UI listener."""
        if listener in self._listeners:
            self._listeners.remove(listener)

    def notify_change(self) -> None:
        """Notify all active UI views to refresh their state."""
        for listener in list(self._listeners):
            try:
                listener()
            except Exception:
                # Ignore callbacks from destroyed widgets
                pass
