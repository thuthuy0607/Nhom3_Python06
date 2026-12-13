# services/ingredient_service.py
import sys
import os
from datetime import datetime, timedelta

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.db import get_connection
from core.auth import require_permission
from core.audit import log_action

class IngredientService:
    @staticmethod
    @require_permission("stock.view")
    def get_all_ingredients(session, search=None, category=None):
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
            if category:
                query += " AND i.category = ?"
                params.append(category)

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
