# services/order_service.py
import sys
import os
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.db import get_connection
from core.auth import require_permission
from core.audit import log_action

class OrderService:
    @staticmethod
    @require_permission("order.create")
    def create_purchase_order(session, supplier_org_id, items, expected_date=None, note=None):
        """
        items: list of dict {'ingredient_id': int, 'supplier_product_id': int, 'qty': float, 'unit_price': float}
        """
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
        """action: 'CONFIRM', 'REJECT', 'SHIP'"""
        conn = get_connection()
        try:
            status_map = {
                'CONFIRM': 'CONFIRMED',
                'REJECT': 'CANCELLED',
                'SHIP': 'SHIPPING'
            }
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
