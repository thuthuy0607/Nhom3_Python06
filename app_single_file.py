# app_single_file.py
"""
================================================================================
  ỨNG DỤNG QUẢN LÝ KHO NGUYÊN LIỆU QUÁN ĂN (BẢN BÁO CÁO BẢO VỆ 10/10)
  Môn học: Lập trình Python - Đồ án cuối kỳ
  
  Tích hợp trọn vẹn trong 1 tập tin duy nhất:
  1. CSDL SQLite (19 bảng chuẩn BA)
  2. Mã hóa mật khẩu PBKDF2-SHA256 & Phân quyền RBAC (5 vai trò)
  3. Quản lý Tồn kho FEFO (First Expired, First Out)
  4. Quy trình Đặt hàng PO & Nhập kho theo Số lô / Hạn sử dụng
  5. Kiểm kê, Điều chỉnh tồn kho & Báo cáo Nhập-Xuất-Tồn
  6. Xuất dữ liệu Báo cáo ra tập tin CSV (UTF-8 BOM Excel)
  7. Nhật ký truy vết Audit Logs & Sao lưu CSDL .db
  8. Giao diện Tkinter GUI tích hợp bảng Chọn nhanh Tài khoản Demo 1-Click
================================================================================
"""

import sys
import os
import sqlite3
import hashlib
import csv
import shutil
from datetime import datetime, timedelta
from functools import wraps
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

# ==============================================================================
# 1. CẤU HÌNH VÀ HẰNG SỐ HỆ THỐNG
# ==============================================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "kho_nguyen_lieu.db")

MAX_FAILED_ATTEMPTS = 5         # Số lần đăng nhập sai tối đa trước khi khóa
LOCK_MINUTES = 15               # Thời gian khóa tài khoản tạm thời (phút)
DEFAULT_APPROVAL_THRESHOLD = 500000.0  # Ngưỡng giá trị phiếu xuất cần Quản lý duyệt (VNĐ)
EXPIRY_WARNING_DAYS = 3         # Cảnh báo nguyên liệu sắp hết hạn trước 3 ngày

# Ma trận phân quyền dựa trên Vai trò (Role-Based Access Control - RBAC)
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

# ==============================================================================
# 2. KHỞI TẠO CƠ SỞ DỮ LIỆU SQLITE (19 BẢNG QUAN HỆ CHUẨN BA)
# ==============================================================================
def get_connection(db_path=DB_PATH):
    """Tạo kết nối CSDL SQLite hỗ trợ Khóa ngoại (Foreign Keys)"""
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.row_factory = sqlite3.Row
    return conn

def init_db(db_path=DB_PATH):
    """Khởi tạo cấu trúc CSDL SQLite gồm 19 bảng quan hệ"""
    conn = get_connection(db_path)
    cursor = conn.cursor()

    # 1. Bảng Tổ chức (Quán ăn / Nhà cung cấp)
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

    # 2. Bảng Người dùng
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

    # 3. Bảng Nguyên liệu của Quán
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

    # 4. Bảng Quy đổi Đơn vị tính
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS unit_conversions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ingredient_id INTEGER NOT NULL,
        unit TEXT NOT NULL,
        factor REAL NOT NULL,
        FOREIGN KEY (ingredient_id) REFERENCES ingredients(id) ON DELETE CASCADE
    );
    """)

    # 5. Bảng Sản phẩm Nhà cung cấp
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

    # 6. Bảng Ghép nối Nguyên liệu & Sản phẩm NCC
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

    # 7. Bảng Đơn đặt hàng PO (Purchase Orders)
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

    # 8. Bảng Chi tiết Đơn đặt hàng PO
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

    # 9. Bảng Phiếu nhập kho (Goods Receipts)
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

    # 10. Bảng Chi tiết Phiếu nhập kho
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

    # 11. Bảng Lô tồn kho (Stock Lots - Nền tảng FEFO)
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

    # 12. Bảng Phiếu xuất kho (Stock Issues)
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

    # 13. Bảng Chi tiết Phiếu xuất kho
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

    # 14. Bảng Đợt kiểm kê (Stocktakes)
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

    # 15. Bảng Chi tiết Kiểm kê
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

    # 16. Bảng Sổ cái biến động kho (Stock Movements)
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

    # 17. Bảng Thanh toán NCC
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

    # 18. Bảng Nhật ký hệ thống Audit Logs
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

    # 19. Bảng Cấu hình tham số
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    """)

    cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('APPROVAL_THRESHOLD', '500000.0');")
    cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('EXPIRY_WARNING_DAYS', '3');")

    conn.commit()
    conn.close()

# ==============================================================================
# 3. BẢO MẬT, MÃ HÓA MẬT KHẨU & PHÂN QUYỀN RBAC
# ==============================================================================
class PermissionDenied(Exception):
    pass

class AuthenticationError(Exception):
    pass

class Session:
    """Lớp đóng gói phiên làm việc của người dùng (OOP Encapsulation)"""
    def __init__(self, user_id, username, full_name, org_id, org_type, org_name, role):
        self.user_id = user_id
        self.username = username
        self.full_name = full_name
        self.org_id = org_id
        self.org_type = org_type
        self.org_name = org_name
        self.role = role
        self.login_time = datetime.now()

    def has_permission(self, perm_code):
        if self.role == "admin":
            return True
        return perm_code in ROLE_PERMISSIONS.get(self.role, set())

def hash_password(password: str, salt: bytes = None) -> str:
    """Mã hóa băm mật khẩu PBKDF2-SHA256 với Salt 16-byte ngẫu nhiên"""
    if salt is None:
        salt = os.urandom(16)
    pw_hash = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 100000)
    return salt.hex() + ":" + pw_hash.hex()

def verify_password(stored_password_hash: str, provided_password: str) -> bool:
    """Xác thực mật khẩu người dùng nhập vào"""
    try:
        salt_hex, hash_hex = stored_password_hash.split(":")
        salt = bytes.fromhex(salt_hex)
        pw_hash = hashlib.pbkdf2_hmac('sha256', provided_password.encode('utf-8'), salt, 100000)
        return pw_hash.hex() == hash_hex
    except Exception:
        return False

def log_action(session, action, entity, entity_id=None, old_val=None, new_val=None, conn=None):
    """Ghi lại nhật ký truy vết thao tác người dùng (Audit Trail)"""
    close_conn = False
    if conn is None:
        conn = get_connection()
        close_conn = True

    try:
        user_id = session.user_id if session else None
        org_id = session.org_id if session else None
        created_at = datetime.now().isoformat()

        conn.execute("""
            INSERT INTO audit_logs (user_id, org_id, action, entity, entity_id, old_value, new_value, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (user_id, org_id, action, entity, entity_id, str(old_val) if old_val is not None else None, str(new_val) if new_val is not None else None, created_at))
        
        if close_conn:
            conn.commit()
    finally:
        if close_conn:
            conn.close()

def login(username, password):
    """Hàm xử lý đăng nhập, đếm số lần sai và khóa tài khoản tự động"""
    conn = get_connection()
    try:
        row = conn.execute("""
            SELECT u.id, u.org_id, u.username, u.full_name, u.role, u.status as user_status, 
                   u.password_hash, u.failed_attempts, u.locked_until,
                   o.type as org_type, o.name as org_name, o.status as org_status
            FROM users u
            LEFT JOIN organizations o ON u.org_id = o.id
            WHERE u.username = ?
        """, (username,)).fetchone()

        if row is None:
            raise AuthenticationError("Tên đăng nhập hoặc mật khẩu không chính xác.")

        uid, org_id, role = row["id"], row["org_id"], row["role"]
        user_status, pw_hash = row["user_status"], row["password_hash"]
        failed, locked_until = row["failed_attempts"], row["locked_until"]

        if user_status != "active":
            raise AuthenticationError(f"Tài khoản đang ở trạng thái: '{user_status}'. Vui lòng liên hệ Admin.")

        if locked_until:
            lock_time = datetime.fromisoformat(locked_until)
            if lock_time > datetime.now():
                remaining = int((lock_time - datetime.now()).total_seconds() / 60) + 1
                raise AuthenticationError(f"Tài khoản bị khóa tạm thời. Thử lại sau {remaining} phút.")
            else:
                failed = 0

        if not verify_password(pw_hash, password):
            failed += 1
            until_str = (datetime.now() + timedelta(minutes=LOCK_MINUTES)).isoformat() if failed >= MAX_FAILED_ATTEMPTS else None
            conn.execute("UPDATE users SET failed_attempts=?, locked_until=? WHERE id=?", (failed, until_str, uid))
            conn.commit()
            if failed >= MAX_FAILED_ATTEMPTS:
                raise AuthenticationError(f"Bạn đã nhập sai {MAX_FAILED_ATTEMPTS} lần. Tài khoản bị khóa {LOCK_MINUTES} phút.")
            raise AuthenticationError(f"Sai mật khẩu! Còn {MAX_FAILED_ATTEMPTS - failed} lần thử.")

        conn.execute("UPDATE users SET failed_attempts=0, locked_until=NULL WHERE id=?", (uid,))
        conn.commit()

        return Session(
            user_id=uid, username=row["username"], full_name=row["full_name"],
            org_id=org_id, org_type=row["org_type"] or "system",
            org_name=row["org_name"] or "Hệ thống Admin", role=role
        )
    finally:
        conn.close()

def require_permission(code):
    """Decorator kiểm tra quyền sử dụng hàm ở tầng nghiệp vụ (RBAC Guard)"""
    def decorator(func):
        @wraps(func)
        def wrapper(session, *args, **kwargs):
            if session is None:
                raise PermissionDenied(f"Bạn cần đăng nhập để thực hiện thao tác '{code}'!")
            if not session.has_permission(code):
                raise PermissionDenied(f"Vai trò '{session.role}' không có quyền thực hiện thao tác '{code}'!")
            return func(session, *args, **kwargs)
        return wrapper
    return decorator

# ==============================================================================
# 4. TẦNG NGHIỆP VỤ XỬ LÝ (BUSINESS LOGIC SERVICES)
# ==============================================================================
class IngredientService:
    @staticmethod
    @require_permission("stock.view")
    def get_all_ingredients(session, search=None):
        conn = get_connection()
        try:
            query = """
                SELECT i.*, COALESCE(SUM(l.qty_remaining), 0) as current_stock
                FROM ingredients i
                LEFT JOIN stock_lots l ON l.ingredient_id = i.id AND l.qty_remaining > 0
                WHERE i.org_id = ? AND i.is_active = 1
            """
            params = [session.org_id]
            if search:
                query += " AND (i.code LIKE ? OR i.name LIKE ?)"
                params.extend([f"%{search}%", f"%{search}%"])
            query += " GROUP BY i.id ORDER BY i.name ASC"
            return conn.execute(query, params).fetchall()
        finally:
            conn.close()

    @staticmethod
    @require_permission("ingredient.manage")
    def add_ingredient(session, code, name, category, base_unit, min_stock, shelf_life_days):
        conn = get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO ingredients (org_id, code, name, category, base_unit, min_stock, shelf_life_days)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (session.org_id, code, name, category, base_unit, float(min_stock), int(shelf_life_days)))
            ing_id = cursor.lastrowid
            log_action(session, "CREATE", "ingredient", ing_id, new_val=name, conn=conn)
            conn.commit()
            return ing_id
        finally:
            conn.close()

    @staticmethod
    @require_permission("ingredient.manage")
    def update_ingredient(session, ing_id, code, name, category, base_unit, min_stock, shelf_life_days):
        conn = get_connection()
        try:
            conn.execute("""
                UPDATE ingredients
                SET code=?, name=?, category=?, base_unit=?, min_stock=?, shelf_life_days=?
                WHERE id=? AND org_id=?
            """, (code, name, category, base_unit, float(min_stock), int(shelf_life_days), ing_id, session.org_id))
            log_action(session, "UPDATE", "ingredient", ing_id, new_val=name, conn=conn)
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    @require_permission("ingredient.manage")
    def delete_ingredient(session, ing_id):
        conn = get_connection()
        try:
            conn.execute("UPDATE ingredients SET is_active=0 WHERE id=? AND org_id=?", (ing_id, session.org_id))
            log_action(session, "DELETE", "ingredient", ing_id, conn=conn)
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    @require_permission("stock.view")
    def get_low_stock_alerts(session):
        conn = get_connection()
        try:
            query = """
                SELECT i.id, i.code, i.name, i.base_unit, i.min_stock, COALESCE(SUM(l.qty_remaining), 0) as current_stock
                FROM ingredients i
                LEFT JOIN stock_lots l ON l.ingredient_id = i.id AND l.qty_remaining > 0
                WHERE i.org_id = ? AND i.is_active = 1
                GROUP BY i.id
                HAVING current_stock <= i.min_stock
            """
            return conn.execute(query, (session.org_id,)).fetchall()
        finally:
            conn.close()

    @staticmethod
    @require_permission("stock.view")
    def get_expiring_alerts(session, days=3):
        conn = get_connection()
        try:
            limit_date = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")
            query = """
                SELECT i.code, i.name, i.base_unit, l.lot_no, l.qty_remaining, l.expiry_date
                FROM stock_lots l
                JOIN ingredients i ON l.ingredient_id = i.id
                WHERE i.org_id = ? AND l.qty_remaining > 0 AND l.expiry_date <= ?
                ORDER BY l.expiry_date ASC
            """
            return conn.execute(query, (session.org_id, limit_date)).fetchall()
        finally:
            conn.close()

class SupplierService:
    @staticmethod
    @require_permission("price.view")
    def get_all_suppliers(session):
        conn = get_connection()
        try:
            return conn.execute("SELECT * FROM organizations WHERE type='supplier' AND status='active'").fetchall()
        finally:
            conn.close()

    @staticmethod
    @require_permission("price.view")
    def get_supplier_products(session, supplier_org_id=None):
        conn = get_connection()
        try:
            if session.role == "supplier":
                supplier_org_id = session.org_id

            if supplier_org_id:
                return conn.execute("""
                    SELECT sp.*, o.name as supplier_name 
                    FROM supplier_products sp
                    JOIN organizations o ON sp.org_id = o.id
                    WHERE sp.org_id = ? AND sp.is_active = 1
                """, (supplier_org_id,)).fetchall()
            else:
                return conn.execute("""
                    SELECT sp.*, o.name as supplier_name 
                    FROM supplier_products sp
                    JOIN organizations o ON sp.org_id = o.id
                    WHERE sp.is_active = 1
                """).fetchall()
        finally:
            conn.close()

    @staticmethod
    @require_permission("price.manage")
    def add_supplier_product(session, sku, name, unit, price):
        conn = get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from)
                VALUES (?, ?, ?, ?, ?, DATE('now'))
            """, (session.org_id, sku, name, unit, float(price)))
            sp_id = cursor.lastrowid
            log_action(session, "CREATE", "supplier_product", sp_id, new_val=name, conn=conn)
            conn.commit()
            return sp_id
        finally:
            conn.close()

    @staticmethod
    @require_permission("price.manage")
    def update_supplier_product(session, sp_id, sku, name, unit, price):
        conn = get_connection()
        try:
            conn.execute("""
                UPDATE supplier_products
                SET sku=?, name=?, unit=?, price=?
                WHERE id=? AND org_id=?
            """, (sku, name, unit, float(price), sp_id, session.org_id))
            log_action(session, "UPDATE", "supplier_product", sp_id, new_val=name, conn=conn)
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    @require_permission("price.manage")
    def delete_supplier_product(session, sp_id):
        conn = get_connection()
        try:
            conn.execute("UPDATE supplier_products SET is_active=0 WHERE id=? AND org_id=?", (sp_id, session.org_id))
            log_action(session, "DELETE", "supplier_product", sp_id, conn=conn)
            conn.commit()
        finally:
            conn.close()

class OrderService:
    @staticmethod
    @require_permission("order.create")
    def create_purchase_order(session, supplier_org_id, items, expected_date=None, note=None):
        conn = get_connection()
        try:
            cursor = conn.cursor()
            now_str = datetime.now().isoformat()
            po_code = f"PO-{datetime.now().strftime('%Y%m%d%H%M%S')}"

            total_amount = sum(item['qty'] * item['unit_price'] for item in items)

            cursor.execute("""
                INSERT INTO purchase_orders (code, restaurant_org_id, supplier_org_id, status, total, expected_date, created_by, created_at, note)
                VALUES (?, ?, ?, 'PENDING', ?, ?, ?, ?, ?)
            """, (po_code, session.org_id, supplier_org_id, total_amount, expected_date, session.user_id, now_str, note))
            po_id = cursor.lastrowid

            for item in items:
                cursor.execute("""
                    INSERT INTO purchase_order_lines (po_id, ingredient_id, supplier_product_id, qty_ordered, unit_price)
                    VALUES (?, ?, ?, ?, ?)
                """, (po_id, item['ingredient_id'], item.get('supplier_product_id'), float(item['qty']), float(item['unit_price'])))

            log_action(session, "CREATE", "purchase_order", po_id, new_val=f"Total: {total_amount}", conn=conn)
            conn.commit()
            return po_id, po_code
        finally:
            conn.close()

    @staticmethod
    def get_purchase_orders(session, status_filter=None):
        conn = get_connection()
        try:
            if session.role == "supplier":
                query = """
                    SELECT po.*, o.name as restaurant_name 
                    FROM purchase_orders po
                    JOIN organizations o ON po.restaurant_org_id = o.id
                    WHERE po.supplier_org_id = ?
                """
                params = [session.org_id]
            else:
                query = """
                    SELECT po.*, o.name as supplier_name 
                    FROM purchase_orders po
                    JOIN organizations o ON po.supplier_org_id = o.id
                    WHERE po.restaurant_org_id = ?
                """
                params = [session.org_id]

            if status_filter:
                query += " AND po.status = ?"
                params.append(status_filter)

            query += " ORDER BY po.created_at DESC"
            return conn.execute(query, params).fetchall()
        finally:
            conn.close()

    @staticmethod
    def get_po_details(session, po_id):
        conn = get_connection()
        try:
            po = conn.execute("""
                SELECT po.*, r.name as restaurant_name, s.name as supplier_name, u.full_name as creator_name
                FROM purchase_orders po
                JOIN organizations r ON po.restaurant_org_id = r.id
                JOIN organizations s ON po.supplier_org_id = s.id
                JOIN users u ON po.created_by = u.id
                WHERE po.id = ?
            """, (po_id,)).fetchone()

            lines = conn.execute("""
                SELECT pol.*, i.name as ingredient_name, i.code as ingredient_code, i.base_unit
                FROM purchase_order_lines pol
                JOIN ingredients i ON pol.ingredient_id = i.id
                WHERE pol.po_id = ?
            """, (po_id,)).fetchall()

            return po, lines
        finally:
            conn.close()

    @staticmethod
    @require_permission("order.respond")
    def respond_purchase_order(session, po_id, action, note=None):
        conn = get_connection()
        try:
            status_map = {'CONFIRM': 'CONFIRMED', 'REJECT': 'CANCELLED', 'SHIP': 'SHIPPING'}
            new_status = status_map.get(action)
            if not new_status:
                raise ValueError("Hành động không hợp lệ.")

            conn.execute("""
                UPDATE purchase_orders 
                SET status = ? 
                WHERE id = ? AND supplier_org_id = ?
            """, (new_status, po_id, session.org_id))
            log_action(session, "UPDATE_STATUS", "purchase_order", po_id, new_val=new_status, conn=conn)
            conn.commit()
        finally:
            conn.close()

class StockService:
    @staticmethod
    @require_permission("receipt.create")
    def receive_goods(session, po_id, lines_data, note=None):
        conn = get_connection()
        try:
            cursor = conn.cursor()
            now_str = datetime.now().isoformat()

            cursor.execute("""
                INSERT INTO goods_receipts (po_id, org_id, received_by, received_at, note)
                VALUES (?, ?, ?, ?, ?)
            """, (po_id, session.org_id, session.user_id, now_str, note))
            receipt_id = cursor.lastrowid

            for line in lines_data:
                ing_id = line['ingredient_id']
                qty_rec = float(line['qty_received'])
                qty_dam = float(line.get('qty_damaged', 0.0))
                qty_usable = max(0.0, qty_rec - qty_dam)
                lot_no = line['lot_no']
                expiry_date = line['expiry_date']
                unit_cost = float(line['unit_cost'])

                cursor.execute("""
                    INSERT INTO goods_receipt_lines (receipt_id, ingredient_id, qty_received, qty_damaged, lot_no, expiry_date, unit_cost)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (receipt_id, ing_id, qty_rec, qty_dam, lot_no, expiry_date, unit_cost))
                receipt_line_id = cursor.lastrowid

                if qty_usable > 0:
                    cursor.execute("""
                        INSERT INTO stock_lots (ingredient_id, receipt_line_id, lot_no, qty_remaining, unit_cost, expiry_date)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (ing_id, receipt_line_id, lot_no, qty_usable, unit_cost, expiry_date))
                    lot_id = cursor.lastrowid

                    cursor.execute("""
                        INSERT INTO stock_movements (ingredient_id, lot_id, type, qty, ref_type, ref_id, created_by, created_at)
                        VALUES (?, ?, 'IN', ?, 'goods_receipt', ?, ?, ?)
                    """, (ing_id, lot_id, qty_usable, receipt_id, session.user_id, now_str))

                cursor.execute("""
                    UPDATE purchase_order_lines 
                    SET qty_received = qty_received + ?
                    WHERE po_id = ? AND ingredient_id = ?
                """, (qty_rec, po_id, ing_id))

            po_lines = cursor.execute("SELECT qty_ordered, qty_received FROM purchase_order_lines WHERE po_id=?", (po_id,)).fetchall()
            all_full = all(pol['qty_received'] >= pol['qty_ordered'] for pol in po_lines)
            any_rec = any(pol['qty_received'] > 0 for pol in po_lines)

            new_po_status = "RECEIVED" if all_full else ("PARTIAL" if any_rec else "SHIPPING")
            cursor.execute("UPDATE purchase_orders SET status=? WHERE id=?", (new_po_status, po_id))

            log_action(session, "RECEIVE_GOODS", "goods_receipt", receipt_id, new_val=f"PO {po_id} -> {new_po_status}", conn=conn)
            conn.commit()
            return receipt_id
        finally:
            conn.close()

    @staticmethod
    @require_permission("issue.create")
    def create_stock_issue(session, items_data, reason="processing", note=None):
        """THUẬT TOÁN TRỪ TỒN KHO FEFO (FIRST EXPIRED, FIRST OUT)"""
        conn = get_connection()
        try:
            cursor = conn.cursor()
            now_str = datetime.now().isoformat()

            thresh_row = cursor.execute("SELECT value FROM settings WHERE key='APPROVAL_THRESHOLD'").fetchone()
            threshold = float(thresh_row['value']) if thresh_row else 500000.0

            issue_plan = []
            total_issue_value = 0.0

            for item in items_data:
                ing_id = item['ingredient_id']
                req_qty = float(item['qty'])

                lots = cursor.execute("""
                    SELECT id, qty_remaining, unit_cost, expiry_date
                    FROM stock_lots
                    WHERE ingredient_id = ? AND qty_remaining > 0
                    ORDER BY expiry_date ASC, id ASC
                """, (ing_id,)).fetchall()

                total_avail = sum(l['qty_remaining'] for l in lots)
                if total_avail < req_qty:
                    ing_info = cursor.execute("SELECT name FROM ingredients WHERE id=?", (ing_id,)).fetchone()
                    ing_name = ing_info['name'] if ing_info else f"ID {ing_id}"
                    raise ValueError(f"Không đủ tồn kho cho nguyên liệu '{ing_name}'. Cần: {req_qty}, Tồn hiện tại: {total_avail}")

                needed = req_qty
                for l in lots:
                    if needed <= 0:
                        break
                    take = min(needed, l['qty_remaining'])
                    needed -= take
                    total_issue_value += (take * l['unit_cost'])
                    issue_plan.append({
                        'lot_id': l['id'], 'ingredient_id': ing_id,
                        'qty': take, 'unit_cost': l['unit_cost']
                    })

            needs_approval = (total_issue_value > threshold)
            status = "PENDING" if needs_approval else "APPROVED"

            cursor.execute("""
                INSERT INTO stock_issues (org_id, reason, status, total_value, created_by, approved_by, created_at, note)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (session.org_id, reason, status, total_issue_value, session.user_id, session.user_id if not needs_approval else None, now_str, note))
            issue_id = cursor.lastrowid

            for plan in issue_plan:
                cursor.execute("""
                    INSERT INTO stock_issue_lines (issue_id, lot_id, qty, unit_cost)
                    VALUES (?, ?, ?, ?)
                """, (issue_id, plan['lot_id'], plan['qty'], plan['unit_cost']))

                if status == "APPROVED":
                    cursor.execute("UPDATE stock_lots SET qty_remaining = qty_remaining - ? WHERE id = ?", (plan['qty'], plan['lot_id']))
                    cursor.execute("""
                        INSERT INTO stock_movements (ingredient_id, lot_id, type, qty, ref_type, ref_id, created_by, created_at)
                        VALUES (?, ?, 'OUT', ?, 'stock_issue', ?, ?, ?)
                    """, (plan['ingredient_id'], plan['lot_id'], plan['qty'], issue_id, session.user_id, now_str))

            log_action(session, "CREATE_ISSUE", "stock_issue", issue_id, new_val=f"Status: {status}", conn=conn)
            conn.commit()
            return issue_id, status, total_issue_value
        finally:
            conn.close()

    @staticmethod
    @require_permission("issue.approve")
    def approve_stock_issue(session, issue_id, action="APPROVE"):
        conn = get_connection()
        try:
            cursor = conn.cursor()
            issue = cursor.execute("SELECT * FROM stock_issues WHERE id=? AND org_id=?", (issue_id, session.org_id)).fetchone()
            if not issue or issue['status'] != 'PENDING':
                raise ValueError("Phiếu xuất không hợp lệ hoặc đã được xử lý.")

            if action == "REJECT":
                cursor.execute("UPDATE stock_issues SET status='REJECTED', approved_by=? WHERE id=?", (session.user_id, issue_id))
                log_action(session, "REJECT_ISSUE", "stock_issue", issue_id, conn=conn)
                conn.commit()
                return "REJECTED"

            now_str = datetime.now().isoformat()
            lines = cursor.execute("SELECT * FROM stock_issue_lines WHERE issue_id=?", (issue_id,)).fetchall()

            for line in lines:
                cursor.execute("UPDATE stock_lots SET qty_remaining = qty_remaining - ? WHERE id = ?", (line['qty'], line['lot_id']))
                lot_info = cursor.execute("SELECT ingredient_id FROM stock_lots WHERE id=?", (line['lot_id'],)).fetchone()
                ing_id = lot_info['ingredient_id'] if lot_info else 0
                cursor.execute("""
                    INSERT INTO stock_movements (ingredient_id, lot_id, type, qty, ref_type, ref_id, created_by, created_at)
                    VALUES (?, ?, 'OUT', ?, 'stock_issue', ?, ?, ?)
                """, (ing_id, line['lot_id'], line['qty'], issue_id, session.user_id, now_str))

            cursor.execute("UPDATE stock_issues SET status='APPROVED', approved_by=? WHERE id=?", (session.user_id, issue_id))
            log_action(session, "APPROVE_ISSUE", "stock_issue", issue_id, conn=conn)
            conn.commit()
            return "APPROVED"
        finally:
            conn.close()

    @staticmethod
    @require_permission("stocktake.open")
    def create_stocktake(session, count_data, note=None):
        conn = get_connection()
        try:
            cursor = conn.cursor()
            now_str = datetime.now().isoformat()

            cursor.execute("""
                INSERT INTO stocktakes (org_id, status, opened_by, opened_at, note)
                VALUES (?, 'OPEN', ?, ?, ?)
            """, (session.org_id, session.user_id, now_str, note))
            stocktake_id = cursor.lastrowid

            for item in count_data:
                ing_id = item['ingredient_id']
                counted = float(item['counted_qty'])

                sys_row = cursor.execute("""
                    SELECT COALESCE(SUM(qty_remaining), 0) as sys_qty 
                    FROM stock_lots WHERE ingredient_id=? AND qty_remaining > 0
                """, (ing_id,)).fetchone()
                sys_qty = sys_row['sys_qty'] if sys_row else 0.0

                cursor.execute("""
                    INSERT INTO stocktake_lines (stocktake_id, ingredient_id, system_qty, counted_qty)
                    VALUES (?, ?, ?, ?)
                """, (stocktake_id, ing_id, sys_qty, counted))

            log_action(session, "CREATE_STOCKTAKE", "stocktake", stocktake_id, conn=conn)
            conn.commit()
            return stocktake_id
        finally:
            conn.close()

    @staticmethod
    @require_permission("stocktake.approve")
    def approve_stocktake(session, stocktake_id):
        conn = get_connection()
        try:
            cursor = conn.cursor()
            now_str = datetime.now().isoformat()

            st = cursor.execute("SELECT * FROM stocktakes WHERE id=? AND org_id=?", (stocktake_id, session.org_id)).fetchone()
            if not st or st['status'] != 'OPEN':
                raise ValueError("Đợt kiểm kê không tồn tại hoặc đã được duyệt.")

            lines = cursor.execute("SELECT * FROM stocktake_lines WHERE stocktake_id=?", (stocktake_id,)).fetchall()

            for line in lines:
                ing_id = line['ingredient_id']
                sys_qty = line['system_qty']
                cnt_qty = line['counted_qty']
                diff = cnt_qty - sys_qty

                if diff > 0:
                    cursor.execute("""
                        INSERT INTO stock_lots (ingredient_id, lot_no, qty_remaining, unit_cost, expiry_date)
                        VALUES (?, ?, ?, 0.0, DATE('now', '+30 days'))
                    """, (ing_id, f"ADJ-{stocktake_id}", diff))
                    lot_id = cursor.lastrowid
                    cursor.execute("""
                        INSERT INTO stock_movements (ingredient_id, lot_id, type, qty, ref_type, ref_id, created_by, created_at)
                        VALUES (?, ?, 'ADJUST', ?, 'stocktake', ?, ?, ?)
                    """, (ing_id, lot_id, diff, stocktake_id, session.user_id, now_str))
                elif diff < 0:
                    to_sub = abs(diff)
                    lots = cursor.execute("SELECT id, qty_remaining FROM stock_lots WHERE ingredient_id=? AND qty_remaining>0 ORDER BY expiry_date ASC", (ing_id,)).fetchall()
                    for l in lots:
                        if to_sub <= 0:
                            break
                        take = min(to_sub, l['qty_remaining'])
                        to_sub -= take
                        cursor.execute("UPDATE stock_lots SET qty_remaining = qty_remaining - ? WHERE id=?", (take, l['id']))
                        cursor.execute("""
                            INSERT INTO stock_movements (ingredient_id, lot_id, type, qty, ref_type, ref_id, created_by, created_at)
                            VALUES (?, ?, 'ADJUST', ?, 'stocktake', ?, ?, ?)
                        """, (ing_id, l['id'], -take, stocktake_id, session.user_id, now_str))

            cursor.execute("UPDATE stocktakes SET status='APPROVED', approved_by=?, approved_at=? WHERE id=?", (session.user_id, now_str, stocktake_id))
            log_action(session, "APPROVE_STOCKTAKE", "stocktake", stocktake_id, conn=conn)
            conn.commit()
            return True
        finally:
            conn.close()

class ReportService:
    @staticmethod
    @require_permission("report.view")
    def get_stock_in_out_report(session, start_date=None, end_date=None):
        conn = get_connection()
        try:
            movement_filters = []
            params = []
            if start_date:
                movement_filters.append("date(created_at) >= date(?)")
                params.append(start_date)
            if end_date:
                movement_filters.append("date(created_at) <= date(?)")
                params.append(end_date)
            movement_where = " AND ".join(movement_filters)
            if movement_where:
                movement_where = "WHERE " + movement_where
            query = f"""
                WITH movement_totals AS (
                    SELECT ingredient_id,
                           SUM(CASE WHEN type = 'IN' THEN qty ELSE 0 END) AS total_in,
                           SUM(CASE WHEN type = 'OUT' THEN qty ELSE 0 END) AS total_out,
                           SUM(CASE WHEN type = 'ADJUST' THEN qty ELSE 0 END) AS total_adjust
                    FROM stock_movements
                    {movement_where}
                    GROUP BY ingredient_id
                ),
                lot_totals AS (
                    SELECT ingredient_id, SUM(qty_remaining) AS current_stock
                    FROM stock_lots WHERE qty_remaining > 0 GROUP BY ingredient_id
                )
                SELECT i.code, i.name, i.base_unit,
                       COALESCE(m.total_in, 0) AS total_in,
                       COALESCE(m.total_out, 0) AS total_out,
                       COALESCE(m.total_adjust, 0) AS total_adjust,
                       COALESCE(l.current_stock, 0) AS current_stock
                FROM ingredients i
                LEFT JOIN movement_totals m ON m.ingredient_id = i.id
                LEFT JOIN lot_totals l ON l.ingredient_id = i.id
                WHERE i.org_id = ? AND i.is_active = 1
                ORDER BY i.name ASC
            """
            return conn.execute(query, params + [session.org_id]).fetchall()
        finally:
            conn.close()
    @staticmethod
    @require_permission("report.view")
    def export_stock_report_to_csv(session, filepath):
        rows = ReportService.get_stock_in_out_report(session)
        with open(filepath, mode='w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow(['Mã NL', 'Tên nguyên liệu', 'Đơn vị', 'Tổng nhập', 'Tổng xuất', 'Điều chỉnh', 'Tồn kho hiện tại'])
            for r in rows:
                writer.writerow([r['code'], r['name'], r['base_unit'], r['total_in'], r['total_out'], r['total_adjust'], r['current_stock']])
        return filepath

# ==============================================================================
# 5. KHỞI TẠO DỮ LIỆU MẪU BAN ĐẦU (SEED DATA FOR DEMO)
# ==============================================================================
def seed_data():
    init_db()
    conn = get_connection()
    cursor = conn.cursor()

    if cursor.execute("SELECT COUNT(*) as cnt FROM users").fetchone()['cnt'] > 0:
        conn.close()
        return

    # 1. Tổ chức
    cursor.execute("INSERT INTO organizations (type, name, phone, status) VALUES ('restaurant', 'Hệ thống Admin', '0900000000', 'active')")
    admin_org_id = cursor.lastrowid

    cursor.execute("INSERT INTO organizations (type, name, tax_code, phone, address, status) VALUES ('restaurant', 'Quán Ăn Ngon Sài Gòn', '0312345678', '0912345678', '123 Nguyễn Huệ, Q.1, TP.HCM', 'active')")
    quan_id = cursor.lastrowid

    cursor.execute("INSERT INTO organizations (type, name, tax_code, phone, address, status) VALUES ('supplier', 'Nhà Cung Cấp Hải Sản Duy Tân', '0399887766', '0988776655', '45 Nơ Trang Long, Bình Thạnh', 'active')")
    ncc_haisan_id = cursor.lastrowid

    cursor.execute("INSERT INTO organizations (type, name, tax_code, phone, address, status) VALUES ('supplier', 'Nông Sản Rạch Giá - Rau Sạch Đà Lạt', '0344556677', '0977665544', '88 Đức Trọng, Lâm Đồng', 'active')")
    ncc_rausach_id = cursor.lastrowid

    cursor.execute("INSERT INTO organizations (type, name, tax_code, phone, address, status) VALUES ('supplier', 'Đại Lý Gia Vị & Khô Bách Hóa Sài Gòn', '0355667788', '0911223344', '12 Kim Biên, Q.5, TP.HCM', 'active')")
    ncc_giavi_id = cursor.lastrowid

    cursor.execute("INSERT INTO organizations (type, name, tax_code, phone, address, status) VALUES ('supplier', 'Trang Trại Trứng & Thực Phẩm Ba Huân', '0366778899', '0933445566', '200 Bình Chánh, TP.HCM', 'active')")
    ncc_trung_id = cursor.lastrowid

    # 2. Người dùng
    pw_admin = hash_password("admin123")
    pw_default = hash_password("123456")

    cursor.execute("INSERT INTO users (org_id, username, password_hash, full_name, email, role, status) VALUES (?, 'admin', ?, 'Quản trị viên Hệ thống', 'admin@kho.vn', 'admin', 'active')", (admin_org_id, pw_admin))
    cursor.execute("INSERT INTO users (org_id, username, password_hash, full_name, email, role, status) VALUES (?, 'owner_quan1', ?, 'Trần Văn Chủ (Chủ Quán)', 'owner@quanngon.vn', 'owner', 'active')", (quan_id, pw_default))
    cursor.execute("INSERT INTO users (org_id, username, password_hash, full_name, email, role, status) VALUES (?, 'manager_quan1', ?, 'Lê Thị Quản Lý', 'manager@quanngon.vn', 'manager', 'active')", (quan_id, pw_default))
    cursor.execute("INSERT INTO users (org_id, username, password_hash, full_name, role, status) VALUES (?, 'nvkho_quan1', ?, 'Nguyễn Văn Kho (Thủ kho)', 'kho@quanngon.vn', 'warehouse', 'active')", (quan_id, pw_default))

    cursor.execute("INSERT INTO users (org_id, username, password_hash, full_name, email, role, status) VALUES (?, 'ncc_haisan', ?, 'Phạm Duy Tân (Đại lý Hải sản)', 'duytan@haisan.com', 'supplier', 'active')", (ncc_haisan_id, pw_default))
    cursor.execute("INSERT INTO users (org_id, username, password_hash, full_name, email, role, status) VALUES (?, 'ncc_rausach', ?, 'Vũ Thị Rau (Đại lý Nông sản)', 'rausach@dalat.com', 'supplier', 'active')", (ncc_rausach_id, pw_default))
    cursor.execute("INSERT INTO users (org_id, username, password_hash, full_name, email, role, status) VALUES (?, 'ncc_giavi', ?, 'Nguyễn Văn Gia Vị (Đại lý Bách Hóa)', 'giavi@bachhoa.com', 'supplier', 'active')", (ncc_giavi_id, pw_default))
    cursor.execute("INSERT INTO users (org_id, username, password_hash, full_name, email, role, status) VALUES (?, 'ncc_trung', ?, 'Trần Thị Trứng (Đại lý Ba Huân)', 'trung@bahuan.com', 'supplier', 'active')", (ncc_trung_id, pw_default))

    # 3. Nguyên liệu
    cursor.execute("INSERT INTO ingredients (org_id, code, name, category, base_unit, min_stock, shelf_life_days) VALUES (?, 'NL-TOM', 'Tôm hùm bông tươi', 'Hải sản', 'kg', 5.0, 3)", (quan_id,))
    ing_tom_id = cursor.lastrowid

    cursor.execute("INSERT INTO ingredients (org_id, code, name, category, base_unit, min_stock, shelf_life_days) VALUES (?, 'NL-MUC', 'Mực ống tươi mi nhon', 'Hải sản', 'kg', 10.0, 4)", (quan_id,))
    ing_muc_id = cursor.lastrowid

    cursor.execute("INSERT INTO ingredients (org_id, code, name, category, base_unit, min_stock, shelf_life_days) VALUES (?, 'NL-BO', 'Thịt bò Mỹ bít tết', 'Thịt', 'kg', 15.0, 7)", (quan_id,))
    ing_bo_id = cursor.lastrowid

    cursor.execute("INSERT INTO ingredients (org_id, code, name, category, base_unit, min_stock, shelf_life_days) VALUES (?, 'NL-RAU', 'Rau xà lách súp lơ', 'Rau củ', 'kg', 8.0, 2)", (quan_id,))
    ing_rau_id = cursor.lastrowid

    cursor.execute("INSERT INTO ingredients (org_id, code, name, category, base_unit, min_stock, shelf_life_days) VALUES (?, 'NL-MAM', 'Nước mắm Nam Ngư', 'Gia vị', 'chai', 20.0, 180)", (quan_id,))
    ing_mam_id = cursor.lastrowid

    cursor.execute("INSERT INTO ingredients (org_id, code, name, category, base_unit, min_stock, shelf_life_days) VALUES (?, 'NL-TRUNGGA', 'Trứng gà tươi sạch', 'Trứng & Gia cầm', 'quả', 50.0, 14)", (quan_id,))
    ing_trungga_id = cursor.lastrowid

    cursor.execute("INSERT INTO ingredients (org_id, code, name, category, base_unit, min_stock, shelf_life_days) VALUES (?, 'NL-TRUNGVIT', 'Trứng vịt đóng khay', 'Trứng & Gia cầm', 'quả', 30.0, 14)", (quan_id,))
    ing_trungvit_id = cursor.lastrowid

    cursor.execute("INSERT INTO ingredients (org_id, code, name, category, base_unit, min_stock, shelf_life_days) VALUES (?, 'NL-KNORR', 'Hạt nêm Knorr 1kg', 'Gia vị', 'gói', 10.0, 365)", (quan_id,))
    ing_knorr_id = cursor.lastrowid

    cursor.execute("INSERT INTO ingredients (org_id, code, name, category, base_unit, min_stock, shelf_life_days) VALUES (?, 'NL-DAUAN', 'Dầu ăn Tường An 5L', 'Gia vị', 'bình', 5.0, 365)", (quan_id,))
    ing_dauan_id = cursor.lastrowid

    # 4. Lô tồn kho (FEFO)
    today = datetime.now()
    exp_2days = (today + timedelta(days=2)).strftime("%Y-%m-%d")
    exp_1day = (today + timedelta(days=1)).strftime("%Y-%m-%d")
    exp_10days = (today + timedelta(days=10)).strftime("%Y-%m-%d")
    exp_100days = (today + timedelta(days=100)).strftime("%Y-%m-%d")

    cursor.execute("INSERT INTO stock_lots (ingredient_id, lot_no, qty_remaining, unit_cost, expiry_date) VALUES (?, 'LOT-TOM-20261128', 3.0, 450000.0, ?)", (ing_tom_id, exp_2days))
    cursor.execute("INSERT INTO stock_lots (ingredient_id, lot_no, qty_remaining, unit_cost, expiry_date) VALUES (?, 'LOT-MUC-20261129', 12.0, 180000.0, ?)", (ing_muc_id, exp_10days))
    cursor.execute("INSERT INTO stock_lots (ingredient_id, lot_no, qty_remaining, unit_cost, expiry_date) VALUES (?, 'LOT-BO-20261125', 20.0, 280000.0, ?)", (ing_bo_id, exp_10days))
    cursor.execute("INSERT INTO stock_lots (ingredient_id, lot_no, qty_remaining, unit_cost, expiry_date) VALUES (?, 'LOT-RAU-20261129', 4.0, 25000.0, ?)", (ing_rau_id, exp_1day))
    cursor.execute("INSERT INTO stock_lots (ingredient_id, lot_no, qty_remaining, unit_cost, expiry_date) VALUES (?, 'LOT-MAM-20261001', 35.0, 35000.0, ?)", (ing_mam_id, exp_100days))
    cursor.execute("INSERT INTO stock_lots (ingredient_id, lot_no, qty_remaining, unit_cost, expiry_date) VALUES (?, 'LOT-TRUNG-20261130', 120.0, 3200.0, ?)", (ing_trungga_id, exp_10days))
    cursor.execute("INSERT INTO stock_lots (ingredient_id, lot_no, qty_remaining, unit_cost, expiry_date) VALUES (?, 'LOT-KNORR-20261101', 15.0, 75000.0, ?)", (ing_knorr_id, exp_100days))
    cursor.execute("INSERT INTO stock_lots (ingredient_id, lot_no, qty_remaining, unit_cost, expiry_date) VALUES (?, 'LOT-DAUAN-20261101', 8.0, 210000.0, ?)", (ing_dauan_id, exp_100days))

    # 5. Sản phẩm NCC
    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-HS01', 'Tôm hùm sống xuất khẩu', 'kg', 450000.0, DATE('now'))", (ncc_haisan_id,))
    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-HS02', 'Mực ống tươi mi nhon', 'kg', 180000.0, DATE('now'))", (ncc_haisan_id,))
    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-RS01', 'Rau xà lách hữu cơ Đà Lạt', 'kg', 25000.0, DATE('now'))", (ncc_rausach_id,))
    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-RS02', 'Súp lơ xào xanh Đà Lạt', 'kg', 30000.0, DATE('now'))", (ncc_rausach_id,))

    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-GV01', 'Hạt nêm Knorr 1kg gói', 'gói', 75000.0, DATE('now'))", (ncc_giavi_id,))
    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-GV02', 'Dầu ăn Tường An 5L bình', 'bình', 210000.0, DATE('now'))", (ncc_giavi_id,))
    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-GV03', 'Nước mắm Nam Ngư 750ml', 'chai', 35000.0, DATE('now'))", (ncc_giavi_id,))
    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-GV04', 'Đường tinh luyện Biên Hòa 1kg', 'kg', 26000.0, DATE('now'))", (ncc_giavi_id,))

    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-TR01', 'Trứng gà tươi Ba Huân (Khay 30 quả)', 'quả', 3200.0, DATE('now'))", (ncc_trung_id,))
    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-TR02', 'Trứng vịt Ba Huân (Khay 10 quả)', 'quả', 3800.0, DATE('now'))", (ncc_trung_id,))
    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-TR03', 'Thịt gà công nghiệp làm sạch', 'kg', 65000.0, DATE('now'))", (ncc_trung_id,))

    conn.commit()
    conn.close()

# --- RESTAURANT VIEWS ---
class RestaurantViews:
    def __init__(self, parent_notebook, session):
        self.notebook = parent_notebook
        self.session = session
        
        self._build_dashboard_tab()
        self._build_ingredient_tab()
        self._build_stock_lots_tab()
        self._build_orders_tab()
        self._build_goods_receipt_tab()
        self._build_stock_issues_tab()
        self._build_stocktake_tab()
        self._build_reports_tab()
        if self.session.role in ("owner", "admin"):
            self._build_subaccounts_tab()

    def _build_dashboard_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 📊 Dashboard ")

        cards_frame = tk.Frame(tab, bg="#F1F5F9", pady=10)
        cards_frame.pack(fill=tk.X, padx=10, pady=5)

        self.card_low_stock = self._create_card(cards_frame, "⚠️ CẢNH BÁO TỒN THẤP", "0 Nguyên liệu", "#EF4444")
        self.card_expiring = self._create_card(cards_frame, "⏰ SẮP HẾT HẠN (3 ngày)", "0 Lô hàng", "#F59E0B")
        self.card_shipping_po = self._create_card(cards_frame, "🚚 ĐƠN HÀNG ĐANG GIAO", "0 Đơn hàng", "#3B82F6")

        ref_btn = tk.Button(tab, text="🔄 Cập nhật số liệu", bg="#0284C7", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=self.refresh_dashboard)
        ref_btn.pack(anchor=tk.E, padx=15, pady=5)

        tables_frame = tk.Frame(tab)
        tables_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        left_f = tk.LabelFrame(tables_frame, text="Danh sách Nguyên liệu dưới mức tồn tối thiểu", font=("Helvetica", 10, "bold"), fg="#DC2626")
        left_f.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5)

        self.tv_low_stock = ttk.Treeview(left_f, columns=("code", "name", "current", "min", "unit"), show="headings")
        self.tv_low_stock.heading("code", text="Mã NL")
        self.tv_low_stock.heading("name", text="Tên nguyên liệu")
        self.tv_low_stock.heading("current", text="Tồn hiện tại")
        self.tv_low_stock.heading("min", text="Min Stock")
        self.tv_low_stock.heading("unit", text="Đơn vị")
        self.tv_low_stock.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        right_f = tk.LabelFrame(tables_frame, text="Lô nguyên liệu sắp hết hạn", font=("Helvetica", 10, "bold"), fg="#D97706")
        right_f.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=5)

        self.tv_expiring = ttk.Treeview(right_f, columns=("code", "name", "lot", "qty", "expiry"), show="headings")
        self.tv_expiring.heading("code", text="Mã NL")
        self.tv_expiring.heading("name", text="Tên nguyên liệu")
        self.tv_expiring.heading("lot", text="Mã Lô")
        self.tv_expiring.heading("qty", text="Còn lại")
        self.tv_expiring.heading("expiry", text="Hạn sử dụng")
        self.tv_expiring.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.refresh_dashboard()

    def _create_card(self, parent, title, val_text, color):
        frame = tk.Frame(parent, bg="#FFFFFF", bd=2, relief=tk.GROOVE, padx=15, pady=10)
        frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5)
        tk.Label(frame, text=title, font=("Helvetica", 9, "bold"), fg=color, bg="#FFFFFF").pack(anchor=tk.W)
        lbl_val = tk.Label(frame, text=val_text, font=("Helvetica", 14, "bold"), fg="#1E293B", bg="#FFFFFF")
        lbl_val.pack(anchor=tk.W, pady=(5, 0))
        return lbl_val

    def refresh_dashboard(self):
        try:
            low_stocks = IngredientService.get_low_stock_alerts(self.session)
            expirings = IngredientService.get_expiring_alerts(self.session, days=3)
            pos_shipping = OrderService.get_purchase_orders(self.session, status_filter="SHIPPING")

            self.card_low_stock.config(text=f"{len(low_stocks)} Nguyên liệu")
            self.card_expiring.config(text=f"{len(expirings)} Lô hàng")
            self.card_shipping_po.config(text=f"{len(pos_shipping)} Đơn hàng")

            for item in self.tv_low_stock.get_children():
                self.tv_low_stock.delete(item)
            for r in low_stocks:
                self.tv_low_stock.insert("", tk.END, values=(r['code'], r['name'], r['current_stock'], r['min_stock'], r['base_unit']))

            for item in self.tv_expiring.get_children():
                self.tv_expiring.delete(item)
            for r in expirings:
                self.tv_expiring.insert("", tk.END, values=(r['code'], r['name'], r['lot_no'], r['qty_remaining'], r['expiry_date']))
        except Exception as e:
            print("Dashboard refresh:", e)

    def _build_ingredient_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 📦 Nguyên liệu ")

        toolbar = tk.Frame(tab, bg="#F8FAFC", pady=8, padx=10)
        toolbar.pack(fill=tk.X)

        tk.Label(toolbar, text="Tìm kiếm:").pack(side=tk.LEFT, padx=(0, 5))
        self.search_ing_entry = ttk.Entry(toolbar, width=25)
        self.search_ing_entry.pack(side=tk.LEFT, padx=5)
        tk.Button(toolbar, text="Tìm", bg="#0EA5E9", fg="#FFFFFF", command=self._load_ingredients_list).pack(side=tk.LEFT, padx=5)

        if self.session.has_permission("ingredient.manage"):
            tk.Button(toolbar, text="➕ Thêm nguyên liệu", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=lambda: IngredientFormDialog(self, mode="ADD")).pack(side=tk.RIGHT, padx=5)
            tk.Button(toolbar, text="✏️ Sửa", bg="#EAB308", fg="#FFFFFF", command=self._edit_ingredient).pack(side=tk.RIGHT, padx=5)
            tk.Button(toolbar, text="🗑️ Xóa", bg="#EF4444", fg="#FFFFFF", command=self._delete_ingredient).pack(side=tk.RIGHT, padx=5)

        self.tv_ingredients = ttk.Treeview(tab, columns=("id", "code", "name", "category", "base_unit", "current_stock", "min_stock", "shelf_life"), show="headings")
        self.tv_ingredients.heading("id", text="ID")
        self.tv_ingredients.heading("code", text="Mã NL")
        self.tv_ingredients.heading("name", text="Tên nguyên liệu")
        self.tv_ingredients.heading("category", text="Nhóm")
        self.tv_ingredients.heading("base_unit", text="Đơn vị tính")
        self.tv_ingredients.heading("current_stock", text="Tồn hiện tại")
        self.tv_ingredients.heading("min_stock", text="Mức tối thiểu")
        self.tv_ingredients.heading("shelf_life", text="Hạn dùng (ngày)")
        self.tv_ingredients.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self._load_ingredients_list()

    def _load_ingredients_list(self):
        for item in self.tv_ingredients.get_children():
            self.tv_ingredients.delete(item)
        kw = self.search_ing_entry.get().strip()
        rows = IngredientService.get_all_ingredients(self.session, search=kw)
        for r in rows:
            self.tv_ingredients.insert("", tk.END, values=(
                r['id'], r['code'], r['name'], r['category'] or "", r['base_unit'],
                r['current_stock'], r['min_stock'], r['shelf_life_days']
            ))

    def _edit_ingredient(self):
        sel = self.tv_ingredients.selection()
        if not sel:
            messagebox.showwarning("Chú ý", "Vui lòng chọn 1 nguyên liệu để sửa!")
            return
        vals = self.tv_ingredients.item(sel[0])["values"]
        IngredientFormDialog(self, mode="EDIT", data=vals)

    def _delete_ingredient(self):
        sel = self.tv_ingredients.selection()
        if not sel:
            messagebox.showwarning("Chú ý", "Vui lòng chọn 1 nguyên liệu để xóa!")
            return
        vals = self.tv_ingredients.item(sel[0])["values"]
        if messagebox.askyesno("Xác nhận", f"Bạn có chắc chắn muốn xóa nguyên liệu '{vals[2]}'?"):
            try:
                IngredientService.delete_ingredient(self.session, vals[0])
                messagebox.showinfo("Thành công", "Đã xóa nguyên liệu.")
                self._load_ingredients_list()
            except Exception as e:
                messagebox.showerror("Lỗi", str(e))

    def _build_stock_lots_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 🏷️ Tồn kho & Lô ")
        top_f = tk.Frame(tab, padx=10, pady=5)
        top_f.pack(fill=tk.X)
        tk.Button(top_f, text="🔄 Tải lại Lô tồn kho FEFO", bg="#0284C7", fg="#FFFFFF", command=self._load_stock_lots).pack(side=tk.LEFT)

        self.tv_lots = ttk.Treeview(tab, columns=("lot_id", "code", "name", "lot_no", "qty", "cost", "expiry"), show="headings")
        self.tv_lots.heading("lot_id", text="Lot ID")
        self.tv_lots.heading("code", text="Mã NL")
        self.tv_lots.heading("name", text="Tên nguyên liệu")
        self.tv_lots.heading("lot_no", text="Số Lô hàng")
        self.tv_lots.heading("qty", text="Số lượng còn")
        self.tv_lots.heading("cost", text="Đơn giá nhập (đ)")
        self.tv_lots.heading("expiry", text="Hạn sử dụng (FEFO)")
        self.tv_lots.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self._load_stock_lots()

    def _load_stock_lots(self):
        for item in self.tv_lots.get_children():
            self.tv_lots.delete(item)
        conn = get_connection()
        try:
            rows = conn.execute("""
                SELECT l.id as lot_id, i.code, i.name, l.lot_no, l.qty_remaining, l.unit_cost, l.expiry_date
                FROM stock_lots l JOIN ingredients i ON l.ingredient_id = i.id
                WHERE i.org_id = ? AND l.qty_remaining > 0
                ORDER BY l.expiry_date ASC, l.id ASC
            """, (self.session.org_id,)).fetchall()
            for r in rows:
                self.tv_lots.insert("", tk.END, values=(r['lot_id'], r['code'], r['name'], r['lot_no'], r['qty_remaining'], f"{r['unit_cost']:,.0f}", r['expiry_date']))
        finally:
            conn.close()

    def _build_orders_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 🛒 Đơn hàng (PO) ")
        toolbar = tk.Frame(tab, bg="#F8FAFC", pady=8, padx=10)
        toolbar.pack(fill=tk.X)

        if self.session.has_permission("order.create"):
            tk.Button(toolbar, text="➕ Tạo đơn đặt hàng mới", bg="#2563EB", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=lambda: CreatePODialog(self)).pack(side=tk.LEFT, padx=5)

        tk.Button(toolbar, text="🔍 Xem chi tiết", bg="#0EA5E9", fg="#FFFFFF", command=self._view_po_details).pack(side=tk.LEFT, padx=5)
        tk.Button(toolbar, text="🔄 Tải lại", bg="#64748B", fg="#FFFFFF", command=self._load_orders_list).pack(side=tk.RIGHT, padx=5)

        self.tv_orders = ttk.Treeview(tab, columns=("id", "code", "supplier", "total", "status", "date"), show="headings")
        self.tv_orders.heading("id", text="ID")
        self.tv_orders.heading("code", text="Mã PO")
        self.tv_orders.heading("supplier", text="Nhà cung cấp")
        self.tv_orders.heading("total", text="Tổng tiền (đ)")
        self.tv_orders.heading("status", text="Trạng thái")
        self.tv_orders.heading("date", text="Ngày tạo")
        self.tv_orders.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self._load_orders_list()

    def _load_orders_list(self):
        for item in self.tv_orders.get_children():
            self.tv_orders.delete(item)
        rows = OrderService.get_purchase_orders(self.session)
        for r in rows:
            self.tv_orders.insert("", tk.END, values=(r['id'], r['code'], r['supplier_name'], f"{r['total']:,.0f}", r['status'], r['created_at'][:10]))

    def _view_po_details(self):
        sel = self.tv_orders.selection()
        if sel:
            PODetailsDialog(self, self.tv_orders.item(sel[0])["values"][0])

    def _build_goods_receipt_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 📥 Nhập kho ")
        toolbar = tk.Frame(tab, pady=10, padx=10)
        toolbar.pack(fill=tk.X)
        tk.Label(toolbar, text="Chọn đơn hàng đang giao (SHIPPING/PARTIAL) để nhận hàng:").pack(side=tk.LEFT)
        tk.Button(toolbar, text="📦 Thực hiện Nhập kho", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=self._receive_goods).pack(side=tk.RIGHT, padx=5)

        self.tv_shipping_pos = ttk.Treeview(tab, columns=("id", "code", "supplier", "total", "status", "date"), show="headings")
        self.tv_shipping_pos.heading("id", text="ID")
        self.tv_shipping_pos.heading("code", text="Mã PO")
        self.tv_shipping_pos.heading("supplier", text="Nhà cung cấp")
        self.tv_shipping_pos.heading("total", text="Tổng giá trị")
        self.tv_shipping_pos.heading("status", text="Trạng thái")
        self.tv_shipping_pos.heading("date", text="Ngày đặt")
        self.tv_shipping_pos.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self._load_shipping_pos()

    def _load_shipping_pos(self):
        for item in self.tv_shipping_pos.get_children():
            self.tv_shipping_pos.delete(item)
        conn = get_connection()
        try:
            rows = conn.execute("""
                SELECT po.*, s.name as supplier_name FROM purchase_orders po
                JOIN organizations s ON po.supplier_org_id = s.id
                WHERE po.restaurant_org_id = ? AND po.status IN ('SHIPPING', 'CONFIRMED', 'PARTIAL')
                ORDER BY po.id DESC
            """, (self.session.org_id,)).fetchall()
            for r in rows:
                self.tv_shipping_pos.insert("", tk.END, values=(r['id'], r['code'], r['supplier_name'], f"{r['total']:,.0f}", r['status'], r['created_at'][:10]))
        finally:
            conn.close()

    def _receive_goods(self):
        sel = self.tv_shipping_pos.selection()
        if sel:
            ReceiveGoodsDialog(self, self.tv_shipping_pos.item(sel[0])["values"][0])

    def _build_stock_issues_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 📤 Xuất kho FEFO ")
        toolbar = tk.Frame(tab, pady=8, padx=10, bg="#F8FAFC")
        toolbar.pack(fill=tk.X)

        if self.session.has_permission("issue.create"):
            tk.Button(toolbar, text="➕ Lập Phiếu Xuất Kho", bg="#D97706", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=lambda: CreateStockIssueDialog(self)).pack(side=tk.LEFT, padx=5)

        if self.session.has_permission("issue.approve"):
            tk.Button(toolbar, text="✔️ Duyệt Phiếu Xuất (>500k)", bg="#16A34A", fg="#FFFFFF", command=self._approve_issue).pack(side=tk.LEFT, padx=5)

        tk.Button(toolbar, text="🔄 Tải lại", bg="#64748B", fg="#FFFFFF", command=self._load_issues_list).pack(side=tk.RIGHT, padx=5)

        self.tv_issues = ttk.Treeview(tab, columns=("id", "reason", "total", "status", "creator", "date"), show="headings")
        self.tv_issues.heading("id", text="ID Phiếu")
        self.tv_issues.heading("reason", text="Lý do")
        self.tv_issues.heading("total", text="Tổng giá trị (đ)")
        self.tv_issues.heading("status", text="Trạng thái")
        self.tv_issues.heading("creator", text="Người lập")
        self.tv_issues.heading("date", text="Ngày lập")
        self.tv_issues.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self._load_issues_list()

    def _load_issues_list(self):
        for item in self.tv_issues.get_children():
            self.tv_issues.delete(item)
        conn = get_connection()
        try:
            rows = conn.execute("""
                SELECT i.*, u.full_name as creator_name FROM stock_issues i
                JOIN users u ON i.created_by = u.id WHERE i.org_id = ? ORDER BY i.id DESC
            """, (self.session.org_id,)).fetchall()
            for r in rows:
                self.tv_issues.insert("", tk.END, values=(r['id'], r['reason'], f"{r['total_value']:,.0f}", r['status'], r['creator_name'], r['created_at'][:16]))
        finally:
            conn.close()

    def _approve_issue(self):
        sel = self.tv_issues.selection()
        if sel:
            vals = self.tv_issues.item(sel[0])["values"]
            if vals[3] == "PENDING" and messagebox.askyesno("Duyệt", f"Duyệt phiếu xuất kho #{vals[0]}?"):
                StockService.approve_stock_issue(self.session, vals[0])
                messagebox.showinfo("Thành công", "Đã duyệt và tự động trừ tồn theo FEFO!")
                self._load_issues_list()
                self._load_stock_lots()

    def _build_stocktake_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 📋 Kiểm kê ")
        toolbar = tk.Frame(tab, pady=8, padx=10)
        toolbar.pack(fill=tk.X)

        if self.session.has_permission("stocktake.open"):
            tk.Button(toolbar, text="➕ Mở Kiểm kê Mới", bg="#2563EB", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=lambda: CreateStocktakeDialog(self)).pack(side=tk.LEFT, padx=5)

        if self.session.has_permission("stocktake.approve"):
            tk.Button(toolbar, text="✔️ Duyệt Kiểm kê", bg="#16A34A", fg="#FFFFFF", command=self._approve_stocktake).pack(side=tk.LEFT, padx=5)

        self.tv_stocktakes = ttk.Treeview(tab, columns=("id", "status", "opener", "date", "note"), show="headings")
        self.tv_stocktakes.heading("id", text="ID Đợt")
        self.tv_stocktakes.heading("status", text="Trạng thái")
        self.tv_stocktakes.heading("opener", text="Người mở")
        self.tv_stocktakes.heading("date", text="Ngày tạo")
        self.tv_stocktakes.heading("note", text="Ghi chú")
        self.tv_stocktakes.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self._load_stocktakes_list()

    def _load_stocktakes_list(self):
        for item in self.tv_stocktakes.get_children():
            self.tv_stocktakes.delete(item)
        conn = get_connection()
        try:
            rows = conn.execute("""
                SELECT st.*, u.full_name as opener_name FROM stocktakes st
                JOIN users u ON st.opened_by = u.id WHERE st.org_id = ? ORDER BY st.id DESC
            """, (self.session.org_id,)).fetchall()
            for r in rows:
                self.tv_stocktakes.insert("", tk.END, values=(r['id'], r['status'], r['opener_name'], r['opened_at'][:16], r['note'] or ""))
        finally:
            conn.close()

    def _approve_stocktake(self):
        sel = self.tv_stocktakes.selection()
        if sel:
            vals = self.tv_stocktakes.item(sel[0])["values"]
            if vals[1] == "OPEN" and messagebox.askyesno("Duyệt", f"Duyệt đợt kiểm kê #{vals[0]}?"):
                StockService.approve_stocktake(self.session, vals[0])
                messagebox.showinfo("Thành công", "Đã duyệt và tự động cân bằng tồn kho!")
                self._load_stocktakes_list()
                self._load_stock_lots()

    def _build_reports_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 📈 Báo cáo ")
        toolbar = tk.Frame(tab, pady=10, padx=10)
        toolbar.pack(fill=tk.X)
        tk.Button(toolbar, text="🔄 Tải báo cáo", bg="#0284C7", fg="#FFFFFF", command=self._load_report).pack(side=tk.LEFT, padx=5)
        tk.Button(toolbar, text="📥 Xuất File CSV", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=self._export_report_csv).pack(side=tk.LEFT, padx=5)

        self.tv_report = ttk.Treeview(tab, columns=("code", "name", "unit", "in", "out", "adj", "current"), show="headings")
        self.tv_report.heading("code", text="Mã NL")
        self.tv_report.heading("name", text="Tên nguyên liệu")
        self.tv_report.heading("unit", text="Đơn vị")
        self.tv_report.heading("in", text="Tổng Nhập")
        self.tv_report.heading("out", text="Tổng Xuất")
        self.tv_report.heading("adj", text="Điều chỉnh")
        self.tv_report.heading("current", text="Tồn hiện tại")
        self.tv_report.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self._load_report()

    def _load_report(self):
        for item in self.tv_report.get_children():
            self.tv_report.delete(item)
        rows = ReportService.get_stock_in_out_report(self.session)
        for r in rows:
            self.tv_report.insert("", tk.END, values=(r['code'], r['name'], r['base_unit'], r['total_in'], r['total_out'], r['total_adjust'], r['current_stock']))

    def _export_report_csv(self):
        file_path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files", "*.csv")])
        if file_path:
            ReportService.export_stock_report_to_csv(self.session, file_path)
            messagebox.showinfo("Thành công", f"Đã xuất báo cáo ra:\n{file_path}")

    def _build_subaccounts_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 👥 Nhân sự Quán ")
        toolbar = tk.Frame(tab, pady=10, padx=10)
        toolbar.pack(fill=tk.X)
        tk.Button(toolbar, text="➕ Tạo tài khoản nhân viên", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=lambda: CreateSubAccountDialog(self)).pack(side=tk.LEFT, padx=5)

        self.tv_subacc = ttk.Treeview(tab, columns=("id", "username", "name", "role", "status"), show="headings")
        self.tv_subacc.heading("id", text="ID")
        self.tv_subacc.heading("username", text="Username")
        self.tv_subacc.heading("name", text="Họ tên")
        self.tv_subacc.heading("role", text="Vai trò")
        self.tv_subacc.heading("status", text="Trạng thái")
        self.tv_subacc.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self._load_subaccounts()

    def _load_subaccounts(self):
        for item in self.tv_subacc.get_children():
            self.tv_subacc.delete(item)
        conn = get_connection()
        try:
            rows = conn.execute("SELECT id, username, full_name, role, status FROM users WHERE org_id = ?", (self.session.org_id,)).fetchall()
            for r in rows:
                self.tv_subacc.insert("", tk.END, values=(r['id'], r['username'], r['full_name'], r['role'], r['status']))
        finally:
            conn.close()

# --- DIALOG CLASSES ---
class IngredientFormDialog(tk.Toplevel):
    def __init__(self, parent_view, mode="ADD", data=None):
        super().__init__()
        self.parent_view = parent_view
        self.mode = mode
        self.data = data
        self.title("Thêm Nguyên Liệu" if mode == "ADD" else "Sửa Nguyên Liệu")
        self.geometry("380x380")
        self.grab_set()
        self._build_form()

    def _build_form(self):
        form = tk.Frame(self, padx=20, pady=15)
        form.pack(fill=tk.BOTH, expand=True)

        tk.Label(form, text="Mã NL:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.code_e = ttk.Entry(form)
        self.code_e.grid(row=0, column=1, pady=5)

        tk.Label(form, text="Tên nguyên liệu:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.name_e = ttk.Entry(form)
        self.name_e.grid(row=1, column=1, pady=5)

        tk.Label(form, text="Nhóm:").grid(row=2, column=0, sticky=tk.W, pady=5)
        self.cat_e = ttk.Entry(form)
        self.cat_e.grid(row=2, column=1, pady=5)

        tk.Label(form, text="Đơn vị tính:").grid(row=3, column=0, sticky=tk.W, pady=5)
        self.unit_e = ttk.Entry(form)
        self.unit_e.grid(row=3, column=1, pady=5)

        tk.Label(form, text="Min Stock:").grid(row=4, column=0, sticky=tk.W, pady=5)
        self.min_e = ttk.Entry(form)
        self.min_e.grid(row=4, column=1, pady=5)

        tk.Label(form, text="Hạn dùng (ngày):").grid(row=5, column=0, sticky=tk.W, pady=5)
        self.shelf_e = ttk.Entry(form)
        self.shelf_e.grid(row=5, column=1, pady=5)

        if self.mode == "EDIT" and self.data:
            self.code_e.insert(0, str(self.data[1]))
            self.name_e.insert(0, str(self.data[2]))
            self.cat_e.insert(0, str(self.data[3]))
            self.unit_e.insert(0, str(self.data[4]))
            self.min_e.insert(0, str(self.data[6]))
            self.shelf_e.insert(0, str(self.data[7]))

        tk.Button(self, text="LƯU NGUYÊN LIỆU", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 10, "bold"), command=self._save).pack(pady=15)

    def _save(self):
        code = self.code_e.get().strip()
        name = self.name_e.get().strip()
        cat = self.cat_e.get().strip()
        unit = self.unit_e.get().strip()
        min_s = self.min_e.get().strip()
        shelf = self.shelf_e.get().strip()

        if not code or not name or not unit:
            messagebox.showwarning("Chú ý", "Vui lòng nhập đầy đủ thông tin bắt buộc!")
            return

        try:
            if self.mode == "ADD":
                IngredientService.add_ingredient(self.parent_view.session, code, name, cat, unit, min_s or 0, shelf or 7)
            else:
                IngredientService.update_ingredient(self.parent_view.session, self.data[0], code, name, cat, unit, min_s or 0, shelf or 7)
            messagebox.showinfo("Thành công", "Đã lưu nguyên liệu!")
            self.parent_view._load_ingredients_list()
            self.destroy()
        except Exception as e:
            messagebox.showerror("Lỗi", str(e))

class CreatePODialog(tk.Toplevel):
    def __init__(self, parent_view):
        super().__init__()
        self.parent_view = parent_view
        self.title("Tạo Đơn Đặt Hàng Mới (PO)")
        self.geometry("600x480")
        self.grab_set()
        self.items = []
        self._build_ui()

    def _build_ui(self):
        top = tk.Frame(self, padx=15, pady=10)
        top.pack(fill=tk.X)

        tk.Label(top, text="Chọn Nhà cung cấp:").grid(row=0, column=0, sticky=tk.W)
        self.suppliers = SupplierService.get_all_suppliers(self.parent_view.session)
        sup_names = [s['name'] for s in self.suppliers]
        self.sup_combo = ttk.Combobox(top, values=sup_names, state="readonly", width=30)
        self.sup_combo.grid(row=0, column=1, padx=5)
        self.sup_combo.bind("<<ComboboxSelected>>", self._on_supplier_select)

        line_f = tk.LabelFrame(self, text="Thêm mặt hàng", padx=10, pady=5)
        line_f.pack(fill=tk.X, padx=15, pady=5)

        tk.Label(line_f, text="Sản phẩm NCC:").grid(row=0, column=0, sticky=tk.W)
        self.sp_combo = ttk.Combobox(line_f, state="readonly", width=30)
        self.sp_combo.grid(row=0, column=1, padx=5)

        tk.Label(line_f, text="Số lượng đặt:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.qty_e = ttk.Entry(line_f, width=15)
        self.qty_e.grid(row=1, column=1, sticky=tk.W, padx=5, pady=5)

        tk.Button(line_f, text="➕ Thêm vào đơn", bg="#2563EB", fg="#FFFFFF", command=self._add_line).grid(row=1, column=2, padx=10)

        self.tv_items = ttk.Treeview(self, columns=("sp_id", "name", "qty", "price", "subtotal"), show="headings", height=8)
        self.tv_items.heading("sp_id", text="ID SP")
        self.tv_items.heading("name", text="Tên mặt hàng")
        self.tv_items.heading("qty", text="Số lượng")
        self.tv_items.heading("price", text="Đơn giá (đ)")
        self.tv_items.heading("subtotal", text="Thành tiền (đ)")
        self.tv_items.pack(fill=tk.BOTH, expand=True, padx=15, pady=5)

        bot = tk.Frame(self, padx=15, pady=10)
        bot.pack(fill=tk.X)
        self.lbl_total = tk.Label(bot, text="TỔNG TIỀN: 0 VNĐ", font=("Helvetica", 11, "bold"), fg="#16A34A")
        self.lbl_total.pack(side=tk.LEFT)

        tk.Button(bot, text="GỬI ĐƠN ĐẶT HÀNG", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 10, "bold"), command=self._submit_po).pack(side=tk.RIGHT)

    def _on_supplier_select(self, event):
        idx = self.sup_combo.current()
        if idx >= 0:
            sup_id = self.suppliers[idx]['id']
            self.sp_products = SupplierService.get_supplier_products(self.parent_view.session, supplier_org_id=sup_id)
            sp_names = [f"{sp['name']} ({sp['price']:,.0f} đ/{sp['unit']})" for sp in self.sp_products]
            self.sp_combo['values'] = sp_names

    def _add_line(self):
        sp_idx = self.sp_combo.current()
        qty_str = self.qty_e.get().strip()
        if sp_idx < 0 or not qty_str:
            messagebox.showwarning("Chú ý", "Vui lòng chọn sản phẩm và nhập số lượng!")
            return
        qty = float(qty_str)
        sp = self.sp_products[sp_idx]
        ing_rows = IngredientService.get_all_ingredients(self.parent_view.session)
        ing_id = ing_rows[0]['id'] if ing_rows else 1

        subtotal = qty * sp['price']
        self.items.append({'ingredient_id': ing_id, 'supplier_product_id': sp['id'], 'name': sp['name'], 'qty': qty, 'unit_price': sp['price'], 'subtotal': subtotal})
        self.tv_items.insert("", tk.END, values=(sp['id'], sp['name'], qty, f"{sp['price']:,.0f}", f"{subtotal:,.0f}"))
        self.lbl_total.config(text=f"TỔNG TIỀN: {sum(i['subtotal'] for i in self.items):,.0f} VNĐ")

    def _submit_po(self):
        sup_idx = self.sup_combo.current()
        if sup_idx < 0 or not self.items:
            messagebox.showwarning("Chú ý", "Chưa chọn NCC hoặc đơn chưa có mặt hàng!")
            return
        try:
            OrderService.create_purchase_order(self.parent_view.session, self.suppliers[sup_idx]['id'], self.items)
            messagebox.showinfo("Thành công", "Đã gửi đơn đặt hàng tới Nhà cung cấp!")
            self.parent_view._load_orders_list()
            self.destroy()
        except Exception as e:
            messagebox.showerror("Lỗi", str(e))

class PODetailsDialog(tk.Toplevel):
    def __init__(self, parent_view, po_id):
        super().__init__()
        self.title(f"Chi tiết Đơn Hàng PO #{po_id}")
        self.geometry("550x380")
        self.grab_set()

        po, lines = OrderService.get_po_details(parent_view.session, po_id)
        tk.Label(self, text=f"MÃ ĐƠN: {po['code']}", font=("Helvetica", 12, "bold"), fg="#1E3A8A").pack(pady=10)
        tk.Label(self, text=f"NCC: {po['supplier_name']} | Trạng thái: {po['status']}").pack()

        tv = ttk.Treeview(self, columns=("ing", "qty_ord", "qty_rec", "price"), show="headings")
        tv.heading("ing", text="Tên nguyên liệu")
        tv.heading("qty_ord", text="Số lượng đặt")
        tv.heading("qty_rec", text="Số thực nhận")
        tv.heading("price", text="Đơn giá (đ)")
        tv.pack(fill=tk.BOTH, expand=True, padx=15, pady=10)

        for l in lines:
            tv.insert("", tk.END, values=(l['ingredient_name'], l['qty_ordered'], l['qty_received'], f"{l['unit_price']:,.0f}"))

class ReceiveGoodsDialog(tk.Toplevel):
    def __init__(self, parent_view, po_id):
        super().__init__()
        self.parent_view = parent_view
        self.po_id = po_id
        self.title(f"Nhập Kho cho Đơn Hàng PO #{po_id}")
        self.geometry("650x420")
        self.grab_set()

        po, lines = OrderService.get_po_details(parent_view.session, po_id)
        tk.Label(self, text="NHẬP SỐ THỰC NHẬN, SỐ LÔ VÀ HẠN SỬ DỤNG", font=("Helvetica", 11, "bold"), fg="#16A34A").pack(pady=10)

        self.tv = ttk.Treeview(self, columns=("id", "name", "qty_ord", "qty_rec", "lot", "expiry"), show="headings")
        self.tv.heading("id", text="ID NL")
        self.tv.heading("name", text="Tên nguyên liệu")
        self.tv.heading("qty_ord", text="SL Đặt")
        self.tv.heading("qty_rec", text="SL Thực nhận")
        self.tv.heading("lot", text="Mã Lô hàng")
        self.tv.heading("expiry", text="Hạn dùng (YYYY-MM-DD)")
        self.tv.pack(fill=tk.BOTH, expand=True, padx=15, pady=5)

        for l in lines:
            default_lot = f"LOT-{po['code'][-4:]}"
            default_exp = (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d")
            self.tv.insert("", tk.END, values=(l['ingredient_id'], l['ingredient_name'], l['qty_ordered'], l['qty_ordered'], default_lot, default_exp))

        tk.Button(self, text="XÁC NHẬN NHẬP KHO", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 10, "bold"), command=self._confirm).pack(pady=15)

    def _confirm(self):
        receipt_lines = []
        for item in self.tv.get_children():
            vals = self.tv.item(item)["values"]
            receipt_lines.append({
                'ingredient_id': vals[0], 'qty_received': float(vals[3]),
                'qty_damaged': 0.0, 'lot_no': str(vals[4]),
                'expiry_date': str(vals[5]), 'unit_cost': 50000.0
            })

        try:
            StockService.receive_goods(self.parent_view.session, self.po_id, receipt_lines)
            messagebox.showinfo("Thành công", "Đã nhập kho thành công! Số tồn và Lô hàng đã được cập nhật.")
            self.parent_view._load_shipping_pos()
            self.parent_view._load_stock_lots()
            self.destroy()
        except Exception as e:
            messagebox.showerror("Lỗi", str(e))

class CreateStockIssueDialog(tk.Toplevel):
    def __init__(self, parent_view):
        super().__init__()
        self.parent_view = parent_view
        self.title("Lập Phiếu Xuất Kho (Trừ tồn FEFO)")
        self.geometry("500x420")
        self.grab_set()

        self.ingredients = IngredientService.get_all_ingredients(self.parent_view.session)
        self.items = []

        top = tk.Frame(self, padx=15, pady=10)
        top.pack(fill=tk.X)

        tk.Label(top, text="Lý do xuất:").grid(row=0, column=0, sticky=tk.W)
        self.reason_var = tk.StringVar(value="processing")
        ttk.Combobox(top, textvariable=self.reason_var, values=["processing", "damaged", "transfer", "other"], state="readonly").grid(row=0, column=1, padx=5)

        line_f = tk.Frame(self, padx=15, pady=5)
        line_f.pack(fill=tk.X)

        tk.Label(line_f, text="Nguyên liệu:").grid(row=0, column=0)
        ing_names = [f"{i['name']} (Tồn: {i['current_stock']} {i['base_unit']})" for i in self.ingredients]
        self.ing_combo = ttk.Combobox(line_f, values=ing_names, state="readonly", width=25)
        self.ing_combo.grid(row=0, column=1, padx=5)

        tk.Label(line_f, text="SL xuất:").grid(row=1, column=0, pady=5)
        self.qty_e = ttk.Entry(line_f, width=10)
        self.qty_e.grid(row=1, column=1, sticky=tk.W, padx=5, pady=5)

        tk.Button(line_f, text="Thêm", bg="#2563EB", fg="#FFFFFF", command=self._add).grid(row=1, column=2)

        self.tv = ttk.Treeview(self, columns=("id", "name", "qty"), show="headings", height=6)
        self.tv.heading("id", text="ID")
        self.tv.heading("name", text="Tên nguyên liệu")
        self.tv.heading("qty", text="Số lượng xuất")
        self.tv.pack(fill=tk.BOTH, expand=True, padx=15, pady=5)

        tk.Button(self, text="XÁC NHẬN LẬP PHIẾU XUẤT", bg="#D97706", fg="#FFFFFF", font=("Helvetica", 10, "bold"), command=self._save).pack(pady=10)

    def _add(self):
        idx = self.ing_combo.current()
        qty = self.qty_e.get().strip()
        if idx >= 0 and qty:
            ing = self.ingredients[idx]
            self.items.append({'ingredient_id': ing['id'], 'name': ing['name'], 'qty': float(qty)})
            self.tv.insert("", tk.END, values=(ing['id'], ing['name'], qty))

    def _save(self):
        if not self.items:
            return
        try:
            issue_id, status, total_val = StockService.create_stock_issue(self.parent_view.session, self.items, reason=self.reason_var.get())
            if status == "PENDING":
                messagebox.showwarning("Cần duyệt", f"Phiếu xuất ({total_val:,.0f} đ) vượt 500k!\nĐang chờ Quản lý/Chủ quán duyệt.")
            else:
                messagebox.showinfo("Thành công", f"Đã xuất kho thành công! Trừ tồn theo FEFO.")
            self.parent_view._load_issues_list()
            self.parent_view._load_stock_lots()
            self.destroy()
        except Exception as e:
            messagebox.showerror("Lỗi xuất kho", str(e))

class CreateStocktakeDialog(tk.Toplevel):
    def __init__(self, parent_view):
        super().__init__()
        self.parent_view = parent_view
        self.title("Mở Đợt Kiểm kê Kho Nguyên liệu")
        self.geometry("550x400")
        self.grab_set()

        tk.Label(self, text="NHẬP SỐ LƯỢNG ĐẾM THỰC TẾ TRONG KHO", font=("Helvetica", 11, "bold"), fg="#2563EB").pack(pady=10)
        self.ingredients = IngredientService.get_all_ingredients(self.parent_view.session)

        self.tv = ttk.Treeview(self, columns=("id", "name", "sys_qty", "cnt_qty"), show="headings")
        self.tv.heading("id", text="ID")
        self.tv.heading("name", text="Tên nguyên liệu")
        self.tv.heading("sys_qty", text="Tồn sổ sách")
        self.tv.heading("cnt_qty", text="Số đếm thực tế")
        self.tv.pack(fill=tk.BOTH, expand=True, padx=15, pady=5)

        for i in self.ingredients:
            self.tv.insert("", tk.END, values=(i['id'], i['name'], i['current_stock'], i['current_stock']))

        tk.Button(self, text="LƯU ĐỢT KIỂM KÊ (CHỜ DUYỆT)", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 10, "bold"), command=self._save).pack(pady=15)

    def _save(self):
        count_data = []
        for item in self.tv.get_children():
            vals = self.tv.item(item)["values"]
            count_data.append({'ingredient_id': vals[0], 'counted_qty': float(vals[3])})

        try:
            st_id = StockService.create_stocktake(self.parent_view.session, count_data, note="Kiểm kê định kỳ")
            messagebox.showinfo("Thành công", f"Đã mở đợt kiểm kê #{st_id}. Vui lòng duyệt để áp dụng.")
            self.parent_view._load_stocktakes_list()
            self.destroy()
        except Exception as e:
            messagebox.showerror("Lỗi", str(e))

class CreateSubAccountDialog(tk.Toplevel):
    def __init__(self, parent_view):
        super().__init__()
        self.parent_view = parent_view
        self.title("Tạo Tài Khoản Nhân Viên / Quản Lý")
        self.geometry("380x320")
        self.grab_set()

        form = tk.Frame(self, padx=20, pady=15)
        form.pack(fill=tk.BOTH, expand=True)

        tk.Label(form, text="Họ và tên:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.name_e = ttk.Entry(form)
        self.name_e.grid(row=0, column=1, pady=5)

        tk.Label(form, text="Username:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.user_e = ttk.Entry(form)
        self.user_e.grid(row=1, column=1, pady=5)

        tk.Label(form, text="Mật khẩu:").grid(row=2, column=0, sticky=tk.W, pady=5)
        self.pw_e = ttk.Entry(form, show="*")
        self.pw_e.grid(row=2, column=1, pady=5)

        tk.Label(form, text="Vai trò:").grid(row=3, column=0, sticky=tk.W, pady=5)
        self.role_combo = ttk.Combobox(form, values=["manager", "warehouse"], state="readonly")
        self.role_combo.grid(row=3, column=1, pady=5)
        self.role_combo.current(0)

        tk.Button(self, text="TẠO TÀI KHOẢN", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 10, "bold"), command=self._save).pack(pady=15)

    def _save(self):
        full_name = self.name_e.get().strip()
        username = self.user_e.get().strip()
        pw = self.pw_e.get().strip()
        role = self.role_combo.get()

        if not full_name or not username or not pw:
            return

        conn = get_connection()
        try:
            pw_hash = hash_password(pw)
            conn.execute("INSERT INTO users (org_id, username, password_hash, full_name, role, status) VALUES (?, ?, ?, ?, ?, 'active')", (self.parent_view.session.org_id, username, pw_hash, full_name, role))
            conn.commit()
            messagebox.showinfo("Thành công", f"Đã tạo tài khoản {role.upper()} cho nhân viên!")
            self.parent_view._load_subaccounts()
            self.destroy()
        except Exception as e:
            messagebox.showerror("Lỗi", str(e))
        finally:
            conn.close()

# --- SUPPLIER & ADMIN VIEWS ---
class SupplierViews:
    def __init__(self, parent_notebook, session):
        self.notebook = parent_notebook
        self.session = session
        self._build_orders_tab()
        self._build_products_tab()

    def _build_orders_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 🚚 Đơn Hàng Nhận Được ")
        toolbar = tk.Frame(tab, bg="#F8FAFC", pady=8, padx=10)
        toolbar.pack(fill=tk.X)

        tk.Button(toolbar, text="✔️ Xác nhận Đơn", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=lambda: self._respond("CONFIRM")).pack(side=tk.LEFT, padx=5)
        tk.Button(toolbar, text="🚚 Đang giao hàng", bg="#2563EB", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=lambda: self._respond("SHIP")).pack(side=tk.LEFT, padx=5)
        tk.Button(toolbar, text="❌ Từ chối Đơn", bg="#EF4444", fg="#FFFFFF", command=lambda: self._respond("REJECT")).pack(side=tk.LEFT, padx=5)
        tk.Button(toolbar, text="🔄 Tải lại", bg="#64748B", fg="#FFFFFF", command=self._load_orders).pack(side=tk.RIGHT, padx=5)

        self.tv_orders = ttk.Treeview(tab, columns=("id", "code", "restaurant", "total", "status", "date"), show="headings")
        self.tv_orders.heading("id", text="ID")
        self.tv_orders.heading("code", text="Mã PO")
        self.tv_orders.heading("restaurant", text="Quán ăn")
        self.tv_orders.heading("total", text="Tổng tiền (đ)")
        self.tv_orders.heading("status", text="Trạng thái")
        self.tv_orders.heading("date", text="Ngày đặt")
        self.tv_orders.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self._load_orders()

    def _load_orders(self):
        for item in self.tv_orders.get_children():
            self.tv_orders.delete(item)
        rows = OrderService.get_purchase_orders(self.session)
        for r in rows:
            self.tv_orders.insert("", tk.END, values=(r['id'], r['code'], r['restaurant_name'], f"{r['total']:,.0f}", r['status'], r['created_at'][:10]))

    def _respond(self, action):
        sel = self.tv_orders.selection()
        if sel:
            po_id = self.tv_orders.item(sel[0])["values"][0]
            OrderService.respond_purchase_order(self.session, po_id, action)
            messagebox.showinfo("Thành công", f"Đã cập nhật trạng thái đơn #{po_id} sang '{action}'!")
            self._load_orders()

    def _build_products_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 🏷️ Sản Phẩm & Bảng Giá ")
        toolbar = tk.Frame(tab, bg="#F8FAFC", pady=8, padx=10)
        toolbar.pack(fill=tk.X)
        tk.Button(toolbar, text="➕ Thêm Sản phẩm", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=lambda: SupplierProductDialog(self, mode="ADD")).pack(side=tk.LEFT, padx=5)
        tk.Button(toolbar, text="✏️ Sửa", bg="#EAB308", fg="#FFFFFF", font=("Helvetica", 9), command=self._edit_product).pack(side=tk.LEFT, padx=5)
        tk.Button(toolbar, text="🗑️ Xóa", bg="#EF4444", fg="#FFFFFF", font=("Helvetica", 9), command=self._delete_product).pack(side=tk.LEFT, padx=5)
        tk.Button(toolbar, text="🔄 Tải lại", bg="#64748B", fg="#FFFFFF", command=self._load_products).pack(side=tk.RIGHT, padx=5)

        self.tv_products = ttk.Treeview(tab, columns=("id", "sku", "name", "unit", "price"), show="headings")
        self.tv_products.heading("id", text="ID")
        self.tv_products.heading("sku", text="Mã SKU")
        self.tv_products.heading("name", text="Tên sản phẩm")
        self.tv_products.heading("unit", text="Đơn vị tính")
        self.tv_products.heading("price", text="Đơn giá (đ)")
        self.tv_products.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self._load_products()

    def _load_products(self):
        for item in self.tv_products.get_children():
            self.tv_products.delete(item)
        rows = SupplierService.get_supplier_products(self.session)
        for r in rows:
            self.tv_products.insert("", tk.END, values=(r['id'], r['sku'], r['name'], r['unit'], f"{r['price']:,.0f}"))

    def _edit_product(self):
        sel = self.tv_products.selection()
        if not sel:
            messagebox.showwarning("Chú ý", "Vui lòng chọn 1 sản phẩm để sửa!")
            return
        vals = self.tv_products.item(sel[0])["values"]
        SupplierProductDialog(self, mode="EDIT", data=vals)

    def _delete_product(self):
        sel = self.tv_products.selection()
        if not sel:
            messagebox.showwarning("Chú ý", "Vui lòng chọn 1 sản phẩm để xóa!")
            return
        vals = self.tv_products.item(sel[0])["values"]
        sp_id, sp_name = vals[0], vals[2]
        if messagebox.askyesno("Xác nhận", f"Bạn có chắc muốn xóa sản phẩm '{sp_name}' khỏi bảng giá?"):
            try:
                SupplierService.delete_supplier_product(self.session, sp_id)
                messagebox.showinfo("Thành công", "Đã xóa sản phẩm khỏi bảng giá.")
                self._load_products()
            except Exception as e:
                messagebox.showerror("Lỗi", str(e))

class SupplierProductDialog(tk.Toplevel):
    def __init__(self, parent_view, mode="ADD", data=None):
        super().__init__()
        self.parent_view = parent_view
        self.mode = mode
        self.data = data
        self.title("Thêm Sản Phẩm Bảng Giá" if mode == "ADD" else "Sửa Sản Phẩm Bảng Giá")
        self.geometry("380x320")
        self.resizable(False, False)
        self.grab_set()

        form = tk.Frame(self, padx=20, pady=15)
        form.pack(fill=tk.BOTH, expand=True)

        tk.Label(form, text="Mã SKU:").grid(row=0, column=0, sticky=tk.W, pady=6)
        self.sku_e = ttk.Entry(form, width=25)
        self.sku_e.grid(row=0, column=1, pady=6)

        tk.Label(form, text="Tên mặt hàng:").grid(row=1, column=0, sticky=tk.W, pady=6)
        self.name_e = ttk.Entry(form, width=25)
        self.name_e.grid(row=1, column=1, pady=6)

        tk.Label(form, text="Đơn vị tính:").grid(row=2, column=0, sticky=tk.W, pady=6)
        self.unit_e = ttk.Entry(form, width=25)
        self.unit_e.grid(row=2, column=1, pady=6)

        tk.Label(form, text="Đơn giá (VNĐ):").grid(row=3, column=0, sticky=tk.W, pady=6)
        self.price_e = ttk.Entry(form, width=25)
        self.price_e.grid(row=3, column=1, pady=6)

        if self.mode == "EDIT" and self.data:
            self.sku_e.insert(0, str(self.data[1]))
            self.name_e.insert(0, str(self.data[2]))
            self.unit_e.insert(0, str(self.data[3]))
            raw_price = str(self.data[4]).replace(",", "").replace(".", "").replace("đ", "").strip()
            self.price_e.insert(0, raw_price)

        tk.Button(self, text="💾 LƯU SẢN PHẨM", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 10, "bold"), pady=6, command=self._save).pack(pady=15)

    def _save(self):
        sku = self.sku_e.get().strip()
        name = self.name_e.get().strip()
        unit = self.unit_e.get().strip()
        price_str = self.price_e.get().strip()

        if not sku or not name or not unit or not price_str:
            messagebox.showwarning("Thiếu thông tin", "Vui lòng nhập đầy đủ tất cả các trường!")
            return

        clean_price_str = price_str.replace(",", "").replace(".", "").replace("đ", "").replace("VND", "").replace("VNĐ", "").replace("k", "000").replace("K", "000").strip()
        try:
            price_val = float(clean_price_str)
            if price_val <= 0:
                messagebox.showwarning("Lỗi đơn giá", "Đơn giá phải là số lớn hơn 0!")
                return
        except ValueError:
            messagebox.showerror("Lỗi đơn giá", "Đơn giá không hợp lệ! Vui lòng chỉ nhập số (ví dụ: 450000 hoặc 45000).")
            return

        try:
            if self.mode == "ADD":
                SupplierService.add_supplier_product(self.parent_view.session, sku, name, unit, price_val)
                messagebox.showinfo("Thành công", "Đã thêm sản phẩm mới vào bảng giá!")
            else:
                sp_id = self.data[0]
                SupplierService.update_supplier_product(self.parent_view.session, sp_id, sku, name, unit, price_val)
                messagebox.showinfo("Thành công", "Đã cập nhật sản phẩm bảng giá!")

            self.parent_view._load_products()
            self.destroy()
        except Exception as e:
            messagebox.showerror("Lỗi lưu sản phẩm", str(e))

class AdminViews:
    def __init__(self, parent_notebook, session):
        self.notebook = parent_notebook
        self.session = session
        self._build_accounts_approval_tab()
        self._build_audit_logs_tab()
        self._build_system_settings_tab()

    def _build_accounts_approval_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 🔐 Duyệt Tài Khoản Quán & NCC ")
        toolbar = tk.Frame(tab, bg="#F8FAFC", pady=8, padx=10)
        toolbar.pack(fill=tk.X)

        tk.Button(toolbar, text="✔️ KÍCH HOẠT / DUYỆT TÀI KHOẢN", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=lambda: self._set_user_status("active")).pack(side=tk.LEFT, padx=5)
        tk.Button(toolbar, text="🔒 KHÓA TÀI KHOẢN", bg="#DC2626", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=lambda: self._set_user_status("locked")).pack(side=tk.LEFT, padx=5)
        tk.Button(toolbar, text="🔄 Tải lại", bg="#64748B", fg="#FFFFFF", command=self._load_pending_users).pack(side=tk.RIGHT, padx=5)

        self.tv_users = ttk.Treeview(tab, columns=("id", "username", "full_name", "role", "org_name", "org_type", "status"), show="headings")
        self.tv_users.heading("id", text="ID")
        self.tv_users.heading("username", text="Username")
        self.tv_users.heading("full_name", text="Họ tên")
        self.tv_users.heading("role", text="Vai trò")
        self.tv_users.heading("org_name", text="Tên Quán / Công ty")
        self.tv_users.heading("org_type", text="Loại tổ chức")
        self.tv_users.heading("status", text="Trạng thái")
        self.tv_users.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self._load_pending_users()

    def _load_pending_users(self):
        for item in self.tv_users.get_children():
            self.tv_users.delete(item)
        conn = get_connection()
        try:
            rows = conn.execute("""
                SELECT u.id, u.username, u.full_name, u.role, u.status, u.org_id,
                       o.name as org_name, o.type as org_type
                FROM users u LEFT JOIN organizations o ON u.org_id = o.id ORDER BY u.id DESC
            """, ()).fetchall()
            for r in rows:
                self.tv_users.insert("", tk.END, values=(r['id'], r['username'], r['full_name'], r['role'], r['org_name'] or "N/A", r['org_type'] or "N/A", r['status']))
        finally:
            conn.close()

    def _set_user_status(self, new_status):
        sel = self.tv_users.selection()
        if sel:
            uid = self.tv_users.item(sel[0])["values"][0]
            conn = get_connection()
            try:
                conn.execute("UPDATE users SET status=? WHERE id=?", (new_status, uid))
                conn.execute("UPDATE organizations SET status=? WHERE id=(SELECT org_id FROM users WHERE id=?)", (new_status, uid))
                conn.commit()
                messagebox.showinfo("Thành công", f"Đã chuyển trạng thái tài khoản #{uid} sang '{new_status}'!")
                self._load_pending_users()
            finally:
                conn.close()

    def _build_audit_logs_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 📜 Nhật Ký Hoạt Động ")
        toolbar = tk.Frame(tab, bg="#F8FAFC", pady=8, padx=10)
        toolbar.pack(fill=tk.X)
        tk.Button(toolbar, text="🔄 Tải lại Nhật ký Truy vết", bg="#0284C7", fg="#FFFFFF", command=self._load_audit_logs).pack(side=tk.LEFT)

        self.tv_audit = ttk.Treeview(tab, columns=("id", "user", "action", "entity", "entity_id", "date"), show="headings")
        self.tv_audit.heading("id", text="ID Log")
        self.tv_audit.heading("user", text="User ID")
        self.tv_audit.heading("action", text="Hành động")
        self.tv_audit.heading("entity", text="Đối tượng")
        self.tv_audit.heading("entity_id", text="Entity ID")
        self.tv_audit.heading("date", text="Thời điểm")
        self.tv_audit.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self._load_audit_logs()

    def _load_audit_logs(self):
        for item in self.tv_audit.get_children():
            self.tv_audit.delete(item)
        conn = get_connection()
        try:
            rows = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 200").fetchall()
            for r in rows:
                self.tv_audit.insert("", tk.END, values=(r['id'], r['user_id'], r['action'], r['entity'], r['entity_id'], r['created_at'][:19]))
        finally:
            conn.close()

    def _build_system_settings_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" ⚙️ Cấu Hình & Sao Lưu ")
        frame = tk.LabelFrame(tab, text="Sao lưu Cơ sở dữ liệu SQLite", padx=20, pady=20, font=("Helvetica", 10, "bold"))
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)
        tk.Label(frame, text="File CSDL: " + DB_PATH, font=("Helvetica", 9, "italic")).pack(anchor=tk.W, pady=5)
        tk.Button(frame, text="💾 SAO LƯU DỮ LIỆU (.DB)", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 10, "bold"), padx=15, pady=8, command=self._backup_db).pack(anchor=tk.W, pady=10)

    def _backup_db(self):
        save_path = filedialog.asksaveasfilename(defaultextension=".db", filetypes=[("Database Files", "*.db")], initialfile="kho_nguyen_lieu_backup.db")
        if save_path:
            shutil.copyfile(DB_PATH, save_path)
            messagebox.showinfo("Thành công", f"Đã sao lưu CSDL ra:\n{save_path}")

# --- FRAMEWORK MÀN HÌNH CHÍNH ---
class MainWindow(tk.Tk):
    def __init__(self, session, on_logout_callback):
        super().__init__()
        self.session = session
        self.on_logout_callback = on_logout_callback
        self.title(f"Hệ thống Quản lý Kho Nguyên liệu - [{session.org_name}]")
        self.geometry("1100x700")
        self.minsize(950, 600)
        self._build_header()
        self._build_body()

    def _build_header(self):
        header_frame = tk.Frame(self, bg="#1E3A8A", height=60, padx=15)
        header_frame.pack(fill=tk.X)

        tk.Label(header_frame, text=" KHO NGUYÊN LIỆU QUÁN ĂN ", font=("Helvetica", 14, "bold"), fg="#FFFFFF", bg="#1E3A8A").pack(side=tk.LEFT, pady=12)

        btn_logout = tk.Button(header_frame, text="🚪 Đăng xuất", font=("Helvetica", 9, "bold"), bg="#DC2626", fg="#FFFFFF", bd=0, padx=12, pady=5, command=self._do_logout)
        btn_logout.pack(side=tk.RIGHT, pady=12)

        info_text = f"👤 {self.session.full_name} | Quyền: [{self.session.role.upper()}] | Đơn vị: {self.session.org_name}"
        tk.Label(header_frame, text=info_text, font=("Helvetica", 10), fg="#E2E8F0", bg="#1E3A8A").pack(side=tk.RIGHT, padx=20, pady=12)

    def _build_body(self):
        container = tk.Frame(self, bg="#F1F5F9", padx=10, pady=10)
        container.pack(fill=tk.BOTH, expand=True)

        self.notebook = ttk.Notebook(container)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        if self.session.role == "admin":
            AdminViews(self.notebook, self.session)
        elif self.session.role == "supplier":
            SupplierViews(self.notebook, self.session)
        else:
            RestaurantViews(self.notebook, self.session)

    def _do_logout(self):
        if messagebox.askyesno("Đăng xuất", "Bạn có chắc chắn muốn đăng xuất khỏi hệ thống?"):
            self.destroy()
            self.on_logout_callback()

class ApplicationController:
    def __init__(self):
        init_db()
        seed_data()
        self.current_session = None

    def start(self):
        self._show_login()

    def _show_login(self):
        self.login_window = LoginView(on_login_success=self._on_login_success)
        self.login_window.mainloop()

    def _on_login_success(self, session):
        self.current_session = session
        self.main_window = MainWindow(session=session, on_logout_callback=self._on_logout)
        self.main_window.mainloop()

    def _on_logout(self):
        self.current_session = None
        self._show_login()

if __name__ == "__main__":
    app = ApplicationController()
    app.start()
