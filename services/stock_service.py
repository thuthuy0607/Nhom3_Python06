# services/stock_service.py
import sys
import os
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.db import get_connection
from core.auth import require_permission
from core.audit import log_action

class StockService:
    @staticmethod
    @require_permission("receipt.create")
    def receive_goods(session, po_id, lines_data, note=None):
        """
        lines_data: list of dict {
            'ingredient_id': int,
            'qty_received': float,
            'qty_damaged': float,
            'lot_no': str,
            'expiry_date': str (YYYY-MM-DD),
            'unit_cost': float
        }
        """
        conn = get_connection()
        try:
            cursor = conn.cursor()
            now_str = datetime.now().isoformat()

            # 1. Create goods_receipt
            cursor.execute("""
                INSERT INTO goods_receipts (po_id, org_id, received_by, received_at, note)
                VALUES (?, ?, ?, ?, ?)
            """, (po_id, session.org_id, session.user_id, now_str, note))
            receipt_id = cursor.lastrowid

            total_received_po = 0
            total_ordered_po = 0

            for line in lines_data:
                ing_id = line['ingredient_id']
                qty_rec = float(line['qty_received'])
                qty_dam = float(line.get('qty_damaged', 0.0))
                qty_usable = max(0.0, qty_rec - qty_dam)
                lot_no = line['lot_no']
                expiry_date = line['expiry_date']
                unit_cost = float(line['unit_cost'])

                # Insert receipt line
                cursor.execute("""
                    INSERT INTO goods_receipt_lines (receipt_id, ingredient_id, qty_received, qty_damaged, lot_no, expiry_date, unit_cost)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (receipt_id, ing_id, qty_rec, qty_dam, lot_no, expiry_date, unit_cost))
                receipt_line_id = cursor.lastrowid

                # Create stock lot if usable > 0
                if qty_usable > 0:
                    cursor.execute("""
                        INSERT INTO stock_lots (ingredient_id, receipt_line_id, lot_no, qty_remaining, unit_cost, expiry_date)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (ing_id, receipt_line_id, lot_no, qty_usable, unit_cost, expiry_date))
                    lot_id = cursor.lastrowid

                    # Record movement IN
                    cursor.execute("""
                        INSERT INTO stock_movements (ingredient_id, lot_id, type, qty, ref_type, ref_id, created_by, created_at)
                        VALUES (?, ?, 'IN', ?, 'goods_receipt', ?, ?, ?)
                    """, (ing_id, lot_id, qty_usable, receipt_id, session.user_id, now_str))

                # Update PO line
                cursor.execute("""
                    UPDATE purchase_order_lines 
                    SET qty_received = qty_received + ?
                    WHERE po_id = ? AND ingredient_id = ?
                """, (qty_rec, po_id, ing_id))

            # Check PO completion
            po_lines = cursor.execute("SELECT qty_ordered, qty_received FROM purchase_order_lines WHERE po_id=?", (po_id,)).fetchall()
            all_full = True
            any_rec = False
            for pol in po_lines:
                if pol['qty_received'] > 0:
                    any_rec = True
                if pol['qty_received'] < pol['qty_ordered']:
                    all_full = False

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
        """
        items_data: list of dict {'ingredient_id': int, 'qty': float}
        FEFO logic applied here!
        """
        conn = get_connection()
        try:
            cursor = conn.cursor()
            now_str = datetime.now().isoformat()

            # 1. Get threshold setting
            thresh_row = cursor.execute("SELECT value FROM settings WHERE key='APPROVAL_THRESHOLD'").fetchone()
            threshold = float(thresh_row['value']) if thresh_row else 500000.0

            # 2. Pre-check FEFO lots and calculate total value
            issue_plan = [] # list of (lot_id, ingredient_id, qty_to_take, unit_cost)
            total_issue_value = 0.0

            for item in items_data:
                ing_id = item['ingredient_id']
                req_qty = float(item['qty'])

                # Get lots FEFO: earliest expiry first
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
                    val = take * l['unit_cost']
                    total_issue_value += val
                    issue_plan.append({
                        'lot_id': l['id'],
                        'ingredient_id': ing_id,
                        'qty': take,
                        'unit_cost': l['unit_cost']
                    })

            # Check if pending approval needed
            needs_approval = (total_issue_value > threshold)
            status = "PENDING" if needs_approval else "APPROVED"

            cursor.execute("""
                INSERT INTO stock_issues (org_id, reason, status, total_value, created_by, approved_by, created_at, note)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (session.org_id, reason, status, total_issue_value, session.user_id, session.user_id if not needs_approval else None, now_str, note))
            issue_id = cursor.lastrowid

            # Save issue lines and deduct if approved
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

            log_action(session, "CREATE_ISSUE", "stock_issue", issue_id, new_val=f"Status: {status}, Total: {total_issue_value}", conn=conn)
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

            # Execute deduction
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
        """
        count_data: list of dict {'ingredient_id': int, 'counted_qty': float}
        """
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

                # Get system qty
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
                    # Plus stock: add new adjustment lot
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
                    # Subtract stock FEFO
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
