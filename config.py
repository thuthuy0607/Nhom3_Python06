# config.py
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "kho_nguyen_lieu.db")

MAX_FAILED_ATTEMPTS = 5
LOCK_MINUTES = 15
SESSION_TIMEOUT_MINUTES = 30
DEFAULT_APPROVAL_THRESHOLD = 500000.0  # 500,000 VND
EXPIRY_WARNING_DAYS = 3

ROLE_PERMISSIONS = {
    "admin": {
        "user.approve", "user.lock", "catalog.manage", "price.view",
        "stats.view", "audit.view_all", "system.config"
    },
    "supplier": {
        "price.view", "price.manage", "order.respond", "order.ship",
        "order.view_own", "payment.view_own"
    },
    "owner": {
        "user.manage_sub", "ingredient.manage", "price.view", "order.create",
        "order.view_own", "receipt.create", "issue.create", "issue.approve",
        "stocktake.open", "stocktake.count", "stocktake.approve",
        "stock.view", "report.view", "payment.manage", "audit.view_org"
    },
    "manager": {
        "ingredient.manage", "price.view", "order.create", "order.view_own",
        "receipt.create", "issue.create", "issue.approve",
        "stocktake.open", "stocktake.count", "stocktake.approve",
        "stock.view", "report.view"
    },
    "warehouse": {
        "receipt.create", "issue.create", "stocktake.count", "stock.view"
    }
}
