# seed_data.py
import sys
import os
from datetime import datetime, timedelta

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from core.db import init_db, get_connection
from core.auth import hash_password

def seed():
    init_db()
    conn = get_connection()
    cursor = conn.cursor()

    # Check if already seeded
    user_cnt = cursor.execute("SELECT COUNT(*) as cnt FROM users").fetchone()['cnt']
    if user_cnt > 0:
        print("Dữ liệu đã tồn tại, không nạp lại seed_data.")
        conn.close()
        return

    print("Đang khởi tạo dữ liệu mẫu (Seed Data)...")

    # 1. Insert Organizations (Tổ chức: Quán ăn & Nhà cung cấp)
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

    # 2. Insert Users (Tài khoản người dùng)
    pw_admin = hash_password("admin123")
    pw_default = hash_password("123456")

    cursor.execute("INSERT INTO users (org_id, username, password_hash, full_name, email, role, status) VALUES (?, 'admin', ?, 'Quản trị viên Hệ thống', 'admin@kho.vn', 'admin', 'active')", (admin_org_id, pw_admin))
    cursor.execute("INSERT INTO users (org_id, username, password_hash, full_name, email, role, status) VALUES (?, 'owner_quan1', ?, 'Trần Văn Chủ (Chủ Quán)', 'owner@quanngon.vn', 'owner', 'active')", (quan_id, pw_default))
    cursor.execute("INSERT INTO users (org_id, username, password_hash, full_name, email, role, status) VALUES (?, 'manager_quan1', ?, 'Lê Thị Quản Lý', 'manager@quanngon.vn', 'manager', 'active')", (quan_id, pw_default))
    cursor.execute("INSERT INTO users (org_id, username, password_hash, full_name, email, role, status) VALUES (?, 'nvkho_quan1', ?, 'Nguyễn Văn Kho (Thủ kho)', 'kho@quanngon.vn', 'warehouse', 'active')", (quan_id, pw_default))

    cursor.execute("INSERT INTO users (org_id, username, password_hash, full_name, email, role, status) VALUES (?, 'ncc_haisan', ?, 'Phạm Duy Tân (Đại lý Hải sản)', 'duytan@haisan.com', 'supplier', 'active')", (ncc_haisan_id, pw_default))
    cursor.execute("INSERT INTO users (org_id, username, password_hash, full_name, email, role, status) VALUES (?, 'ncc_rausach', ?, 'Vũ Thị Rau (Đại lý Nông sản)', 'rausach@dalat.com', 'supplier', 'active')", (ncc_rausach_id, pw_default))
    cursor.execute("INSERT INTO users (org_id, username, password_hash, full_name, email, role, status) VALUES (?, 'ncc_giavi', ?, 'Nguyễn Văn Gia Vị (Đại lý Bách Hóa)', 'giavi@bachhoa.com', 'supplier', 'active')", (ncc_giavi_id, pw_default))
    cursor.execute("INSERT INTO users (org_id, username, password_hash, full_name, email, role, status) VALUES (?, 'ncc_trung', ?, 'Trần Thị Trứng (Đại lý Ba Huân)', 'trung@bahuan.com', 'supplier', 'active')", (ncc_trung_id, pw_default))

    # 3. Insert Ingredients for Quán Ăn Ngon (Danh mục Nguyên liệu)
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

    # 4. Insert Initial Stock Lots (Lô tồn kho ban đầu - FEFO)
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

    # 5. Insert Supplier Products (Bảng giá các Nhà cung cấp)
    # NCC Hải Sản
    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-HS01', 'Tôm hùm sống xuất khẩu', 'kg', 450000.0, DATE('now'))", (ncc_haisan_id,))
    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-HS02', 'Mực ống tươi mi nhon', 'kg', 180000.0, DATE('now'))", (ncc_haisan_id,))

    # NCC Rau Sạch
    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-RS01', 'Rau xà lách hữu cơ Đà Lạt', 'kg', 25000.0, DATE('now'))", (ncc_rausach_id,))
    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-RS02', 'Súp lơ xào xanh Đà Lạt', 'kg', 30000.0, DATE('now'))", (ncc_rausach_id,))

    # NCC Gia Vị & Đồ Khô
    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-GV01', 'Hạt nêm Knorr 1kg gói', 'gói', 75000.0, DATE('now'))", (ncc_giavi_id,))
    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-GV02', 'Dầu ăn Tường An 5L bình', 'bình', 210000.0, DATE('now'))", (ncc_giavi_id,))
    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-GV03', 'Nước mắm Nam Ngư 750ml', 'chai', 35000.0, DATE('now'))", (ncc_giavi_id,))
    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-GV04', 'Đường tinh luyện Biên Hòa 1kg', 'kg', 26000.0, DATE('now'))", (ncc_giavi_id,))

    # NCC Trứng & Gia Cầm Ba Huân
    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-TR01', 'Trứng gà tươi Ba Huân (Khay 30 quả)', 'quả', 3200.0, DATE('now'))", (ncc_trung_id,))
    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-TR02', 'Trứng vịt Ba Huân (Khay 10 quả)', 'quả', 3800.0, DATE('now'))", (ncc_trung_id,))
    cursor.execute("INSERT INTO supplier_products (org_id, sku, name, unit, price, valid_from) VALUES (?, 'SKU-TR03', 'Thịt gà công nghiệp làm sạch', 'kg', 65000.0, DATE('now'))", (ncc_trung_id,))

    conn.commit()
    conn.close()
    print("Dữ liệu mẫu (Seed Data) đầy đủ Gia vị, Trứng & Thực phẩm đã được khởi tạo thành công!")

if __name__ == "__main__":
    seed()
