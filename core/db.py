# core/db.py
import sqlite3
import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import DB_PATH

def get_connection(db_path=DB_PATH):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.row_factory = sqlite3.Row
    return conn

def init_db(db_path=DB_PATH):
    conn = get_connection(db_path)
    cursor = conn.cursor()

    # 1. Organizations
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS organizations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        type TEXT NOT NULL CHECK(type IN ('restaurant', 'supplier')),
        name TEXT NOT NULL,
        tax_code TEXT,
        phone TEXT,
        address TEXT,
        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('active', 'pending', 'locked', 'rejected'))
    );
    """)

    # 2. Users
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        org_id INTEGER,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        full_name TEXT NOT NULL,
        email TEXT,
        role TEXT NOT NULL CHECK(role IN ('admin', 'supplier', 'owner', 'manager', 'warehouse')),
        status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active', 'pending', 'locked', 'rejected')),
        failed_attempts INTEGER DEFAULT 0,
        locked_until TEXT,
        must_change_pw INTEGER DEFAULT 0,
        FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE
    );
    """)

    # 3. Ingredients
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS ingredients (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        org_id INTEGER NOT NULL,
        code TEXT NOT NULL,
        name TEXT NOT NULL,
        category TEXT,
        base_unit TEXT NOT NULL,
        min_stock REAL DEFAULT 0.0,
        shelf_life_days INTEGER DEFAULT 7,
        is_active INTEGER DEFAULT 1,
        FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE,
        UNIQUE(org_id, code)
    );
    """)

    # 4. Unit conversions
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS unit_conversions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ingredient_id INTEGER NOT NULL,
        unit TEXT NOT NULL,
        factor REAL NOT NULL,
        FOREIGN KEY (ingredient_id) REFERENCES ingredients(id) ON DELETE CASCADE
    );
    """)

    # 5. Supplier Products
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS supplier_products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        org_id INTEGER NOT NULL,
        sku TEXT NOT NULL,
        name TEXT NOT NULL,
        unit TEXT NOT NULL,
        price REAL NOT NULL,
        valid_from TEXT,
        is_active INTEGER DEFAULT 1,
        FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE
    );
    """)

    # 6. Ingredient Supplier Map
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS ingredient_supplier_map (
        ingredient_id INTEGER NOT NULL,
        supplier_product_id INTEGER NOT NULL,
        is_preferred INTEGER DEFAULT 0,
        PRIMARY KEY (ingredient_id, supplier_product_id),
        FOREIGN KEY (ingredient_id) REFERENCES ingredients(id) ON DELETE CASCADE,
        FOREIGN KEY (supplier_product_id) REFERENCES supplier_products(id) ON DELETE CASCADE
    );
    """)

    # 7. Purchase Orders
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS purchase_orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE NOT NULL,
        restaurant_org_id INTEGER NOT NULL,
        supplier_org_id INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT', 'PENDING', 'CONFIRMED', 'SHIPPING', 'PARTIAL', 'RECEIVED', 'CANCELLED', 'COMPLETED')),
        total REAL DEFAULT 0.0,
        expected_date TEXT,
        created_by INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        note TEXT,
        FOREIGN KEY (restaurant_org_id) REFERENCES organizations(id),
        FOREIGN KEY (supplier_org_id) REFERENCES organizations(id),
        FOREIGN KEY (created_by) REFERENCES users(id)
    );
    """)

    # 8. Purchase Order Lines
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS purchase_order_lines (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        po_id INTEGER NOT NULL,
        ingredient_id INTEGER NOT NULL,
        supplier_product_id INTEGER,
        qty_ordered REAL NOT NULL,
        qty_received REAL DEFAULT 0.0,
        unit_price REAL NOT NULL,
        FOREIGN KEY (po_id) REFERENCES purchase_orders(id) ON DELETE CASCADE,
        FOREIGN KEY (ingredient_id) REFERENCES ingredients(id)
    );
    """)

    # 9. Goods Receipts
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS goods_receipts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        po_id INTEGER NOT NULL,
        org_id INTEGER NOT NULL,
        received_by INTEGER NOT NULL,
        received_at TEXT NOT NULL,
        note TEXT,
        FOREIGN KEY (po_id) REFERENCES purchase_orders(id),
        FOREIGN KEY (org_id) REFERENCES organizations(id),
        FOREIGN KEY (received_by) REFERENCES users(id)
    );
    """)

    # 10. Goods Receipt Lines
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS goods_receipt_lines (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        receipt_id INTEGER NOT NULL,
        ingredient_id INTEGER NOT NULL,
        qty_received REAL NOT NULL,
        qty_damaged REAL DEFAULT 0.0,
        lot_no TEXT NOT NULL,
        expiry_date TEXT NOT NULL,
        unit_cost REAL NOT NULL,
        FOREIGN KEY (receipt_id) REFERENCES goods_receipts(id) ON DELETE CASCADE,
        FOREIGN KEY (ingredient_id) REFERENCES ingredients(id)
    );
    """)

    # 11. Stock Lots
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS stock_lots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ingredient_id INTEGER NOT NULL,
        receipt_line_id INTEGER,
        lot_no TEXT NOT NULL,
        qty_remaining REAL NOT NULL,
        unit_cost REAL NOT NULL,
        expiry_date TEXT NOT NULL,
        FOREIGN KEY (ingredient_id) REFERENCES ingredients(id) ON DELETE CASCADE,
        FOREIGN KEY (receipt_line_id) REFERENCES goods_receipt_lines(id)
    );
    """)

    # 12. Stock Issues
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS stock_issues (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        org_id INTEGER NOT NULL,
        reason TEXT NOT NULL CHECK(reason IN ('processing', 'damaged', 'transfer', 'other')),
        status TEXT NOT NULL DEFAULT 'APPROVED' CHECK(status IN ('PENDING', 'APPROVED', 'REJECTED')),
        total_value REAL DEFAULT 0.0,
        created_by INTEGER NOT NULL,
        approved_by INTEGER,
        created_at TEXT NOT NULL,
        note TEXT,
        FOREIGN KEY (org_id) REFERENCES organizations(id),
        FOREIGN KEY (created_by) REFERENCES users(id),
        FOREIGN KEY (approved_by) REFERENCES users(id)
    );
    """)

    # 13. Stock Issue Lines
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS stock_issue_lines (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        issue_id INTEGER NOT NULL,
        lot_id INTEGER NOT NULL,
        qty REAL NOT NULL,
        unit_cost REAL NOT NULL,
        FOREIGN KEY (issue_id) REFERENCES stock_issues(id) ON DELETE CASCADE,
        FOREIGN KEY (lot_id) REFERENCES stock_lots(id)
    );
    """)

    # 14. Stocktakes
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS stocktakes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        org_id INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'OPEN' CHECK(status IN ('OPEN', 'APPROVED', 'REJECTED')),
        opened_by INTEGER NOT NULL,
        approved_by INTEGER,
        opened_at TEXT NOT NULL,
        approved_at TEXT,
        note TEXT,
        FOREIGN KEY (org_id) REFERENCES organizations(id),
        FOREIGN KEY (opened_by) REFERENCES users(id),
        FOREIGN KEY (approved_by) REFERENCES users(id)
    );
    """)

    # 15. Stocktake Lines
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS stocktake_lines (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        stocktake_id INTEGER NOT NULL,
        ingredient_id INTEGER NOT NULL,
        system_qty REAL NOT NULL,
        counted_qty REAL NOT NULL,
        FOREIGN KEY (stocktake_id) REFERENCES stocktakes(id) ON DELETE CASCADE,
        FOREIGN KEY (ingredient_id) REFERENCES ingredients(id)
    );
    """)

    # 16. Stock Movements (Sổ cái biến động kho)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS stock_movements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ingredient_id INTEGER NOT NULL,
        lot_id INTEGER,
        type TEXT NOT NULL CHECK(type IN ('IN', 'OUT', 'ADJUST')),
        qty REAL NOT NULL,
        ref_type TEXT,
        ref_id INTEGER,
        created_by INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (ingredient_id) REFERENCES ingredients(id),
        FOREIGN KEY (lot_id) REFERENCES stock_lots(id),
        FOREIGN KEY (created_by) REFERENCES users(id)
    );
    """)

    # 17. Supplier Payments
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS supplier_payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        po_id INTEGER NOT NULL,
        amount REAL NOT NULL,
        paid_at TEXT NOT NULL,
        note TEXT,
        FOREIGN KEY (po_id) REFERENCES purchase_orders(id)
    );
    """)

    # 18. Audit Logs
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        org_id INTEGER,
        action TEXT NOT NULL,
        entity TEXT NOT NULL,
        entity_id INTEGER,
        old_value TEXT,
        new_value TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users(id)
    );
    """)

    # 19. Settings
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    """)

    # Insert default settings if not exist
    cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('APPROVAL_THRESHOLD', '500000.0');")
    cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('EXPIRY_WARNING_DAYS', '3');")

    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
    print("Database initialized successfully!")
