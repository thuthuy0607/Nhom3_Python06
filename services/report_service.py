# services/report_service.py
import sys
import os
import csv
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.db import get_connection
from core.auth import require_permission

class ReportService:
    @staticmethod
    @require_permission("report.view")
    def get_stock_in_out_report(session, start_date=None, end_date=None):
        conn = get_connection()
        try:
            # Aggregate movements and stock lots separately to prevent duplicated totals
            # when one ingredient has multiple movements and multiple lots.
            movement_filters = []
            params = [session.org_id]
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
                    FROM stock_lots
                    WHERE qty_remaining > 0
                    GROUP BY ingredient_id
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
            # Org filter is first in the outer query; movement date parameters belong
            # to the CTE and therefore precede it in the parameter list.
            return conn.execute(query, params[1:] + [session.org_id]).fetchall()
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
