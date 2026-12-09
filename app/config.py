"""Application configuration and constants."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "pharmacy.db"

APP_NAME = "PharmaCare Pro"
APP_SUBTITLE = "Pharmacy Management System"
APP_VERSION = "1.0.0"

DEFAULT_EXPIRY_WARNING_DAYS = 30
DEFAULT_CURRENCY_SYMBOL = "$"
DEFAULT_LOW_STOCK_THRESHOLD = 15

# Default settings persisted in database
DEFAULT_SETTINGS = {
    "pharmacy_name": "PharmaCare Pro Pharmacy",
    "pharmacy_address": "420 Health Avenue, Medical District",
    "pharmacy_phone": "+1 (555) 234-8910",
    "currency_symbol": "$",
    "expiry_warning_days": "30",
    "default_min_stock": "15",
    "allow_sales_view_customers": "1",
}
