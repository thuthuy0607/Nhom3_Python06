# services/supplier_service.py
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.db import get_connection
from core.auth import require_permission
from core.audit import log_action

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
