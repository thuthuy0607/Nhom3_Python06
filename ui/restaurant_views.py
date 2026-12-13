# ui/restaurant_views.py
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sys
import os
from datetime import datetime, timedelta

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from services.ingredient_service import IngredientService
from services.order_service import OrderService
from services.supplier_service import SupplierService
from services.stock_service import StockService
from services.report_service import ReportService
from core.auth import hash_password
from core.db import get_connection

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

    # --- TAB 1: DASHBOARD ---
    def _build_dashboard_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 📊 Dashboard ")

        # Top Cards
        cards_frame = tk.Frame(tab, bg="#F1F5F9", pady=10)
        cards_frame.pack(fill=tk.X, padx=10, pady=5)

        self.card_low_stock = self._create_card(cards_frame, "⚠️ CẢNH BÁO TỒN THẤP", "0 Nguyên liệu", "#EF4444")
        self.card_expiring = self._create_card(cards_frame, "⏰ SẮP HẾT HẠN (3 ngày)", "0 Lô hàng", "#F59E0B")
        self.card_shipping_po = self._create_card(cards_frame, "🚚 ĐƠN HÀNG ĐANG GIAO", "0 Đơn hàng", "#3B82F6")

        # Refresh button
        ref_btn = tk.Button(tab, text="🔄 Cập nhật số liệu", bg="#0284C7", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=self.refresh_dashboard)
        ref_btn.pack(anchor=tk.E, padx=15, pady=5)

        # Alert Tables Area
        tables_frame = tk.Frame(tab)
        tables_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        # Left table: Low stock
        left_f = tk.LabelFrame(tables_frame, text="Danh sách Nguyên liệu dưới mức tồn tối thiểu", font=("Helvetica", 10, "bold"), fg="#DC2626")
        left_f.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5)

        self.tv_low_stock = ttk.Treeview(left_f, columns=("code", "name", "current", "min", "unit"), show="headings")
        self.tv_low_stock.heading("code", text="Mã NL")
        self.tv_low_stock.heading("name", text="Tên nguyên liệu")
        self.tv_low_stock.heading("current", text="Tồn hiện tại")
        self.tv_low_stock.heading("min", text="Min Stock")
        self.tv_low_stock.heading("unit", text="Đơn vị")
        self.tv_low_stock.column("code", width=80)
        self.tv_low_stock.column("name", width=150)
        self.tv_low_stock.column("current", width=80)
        self.tv_low_stock.column("min", width=80)
        self.tv_low_stock.column("unit", width=60)
        self.tv_low_stock.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Right table: Expiring lots
        right_f = tk.LabelFrame(tables_frame, text="Lô nguyên liệu sắp hết hạn", font=("Helvetica", 10, "bold"), fg="#D97706")
        right_f.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=5)

        self.tv_expiring = ttk.Treeview(right_f, columns=("code", "name", "lot", "qty", "expiry"), show="headings")
        self.tv_expiring.heading("code", text="Mã NL")
        self.tv_expiring.heading("name", text="Tên nguyên liệu")
        self.tv_expiring.heading("lot", text="Mã Lô")
        self.tv_expiring.heading("qty", text="Còn lại")
        self.tv_expiring.heading("expiry", text="Hạn sử dụng")
        self.tv_expiring.column("code", width=70)
        self.tv_expiring.column("name", width=140)
        self.tv_expiring.column("lot", width=90)
        self.tv_expiring.column("qty", width=70)
        self.tv_expiring.column("expiry", width=100)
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

            # Update low stock treeview
            for item in self.tv_low_stock.get_children():
                self.tv_low_stock.delete(item)
            for r in low_stocks:
                self.tv_low_stock.insert("", tk.END, values=(r['code'], r['name'], r['current_stock'], r['min_stock'], r['base_unit']))

            # Update expiring treeview
            for item in self.tv_expiring.get_children():
                self.tv_expiring.delete(item)
            for r in expirings:
                self.tv_expiring.insert("", tk.END, values=(r['code'], r['name'], r['lot_no'], r['qty_remaining'], r['expiry_date']))
        except Exception as e:
            print("Dashboard refresh error:", e)

    # --- TAB 2: INGREDIENTS CATALOG ---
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
            tk.Button(toolbar, text="➕ Thêm mới nguyên liệu", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=self._open_add_ingredient_dialog).pack(side=tk.RIGHT, padx=5)
            tk.Button(toolbar, text="✏️ Sửa", bg="#EAB308", fg="#FFFFFF", command=self._open_edit_ingredient_dialog).pack(side=tk.RIGHT, padx=5)
            tk.Button(toolbar, text="🗑️ Xóa", bg="#EF4444", fg="#FFFFFF", command=self._delete_ingredient).pack(side=tk.RIGHT, padx=5)

        # Treeview
        self.tv_ingredients = ttk.Treeview(tab, columns=("id", "code", "name", "category", "base_unit", "current_stock", "min_stock", "shelf_life"), show="headings")
        self.tv_ingredients.heading("id", text="ID")
        self.tv_ingredients.heading("code", text="Mã NL")
        self.tv_ingredients.heading("name", text="Tên nguyên liệu")
        self.tv_ingredients.heading("category", text="Nhóm")
        self.tv_ingredients.heading("base_unit", text="Đơn vị tính")
        self.tv_ingredients.heading("current_stock", text="Tồn hiện tại")
        self.tv_ingredients.heading("min_stock", text="Mức tối thiểu")
        self.tv_ingredients.heading("shelf_life", text="Hạn sử dụng (ngày)")

        self.tv_ingredients.column("id", width=40)
        self.tv_ingredients.column("code", width=90)
        self.tv_ingredients.column("name", width=180)
        self.tv_ingredients.column("category", width=110)
        self.tv_ingredients.column("base_unit", width=80)
        self.tv_ingredients.column("current_stock", width=90)
        self.tv_ingredients.column("min_stock", width=90)
        self.tv_ingredients.column("shelf_life", width=110)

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

    def _open_add_ingredient_dialog(self):
        IngredientFormDialog(self, mode="ADD")

    def _open_edit_ingredient_dialog(self):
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
        ing_id, ing_name = vals[0], vals[2]
        if messagebox.askyesno("Xác nhận", f"Bạn có chắc muốn xóa nguyên liệu '{ing_name}'?"):
            try:
                IngredientService.delete_ingredient(self.session, ing_id)
                messagebox.showinfo("Thành công", "Đã xóa nguyên liệu.")
                self._load_ingredients_list()
            except Exception as e:
                messagebox.showerror("Lỗi", str(e))

    # --- TAB 3: STOCK LOTS (FEFO) ---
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
                FROM stock_lots l
                JOIN ingredients i ON l.ingredient_id = i.id
                WHERE i.org_id = ? AND l.qty_remaining > 0
                ORDER BY l.expiry_date ASC, l.id ASC
            """, (self.session.org_id,)).fetchall()
            for r in rows:
                self.tv_lots.insert("", tk.END, values=(
                    r['lot_id'], r['code'], r['name'], r['lot_no'],
                    r['qty_remaining'], f"{r['unit_cost']:,.0f}", r['expiry_date']
                ))
        finally:
            conn.close()

    # --- TAB 4: ORDERS (PO) ---
    def _build_orders_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 🛒 Đơn hàng (PO) ")

        toolbar = tk.Frame(tab, bg="#F8FAFC", pady=8, padx=10)
        toolbar.pack(fill=tk.X)

        if self.session.has_permission("order.create"):
            tk.Button(toolbar, text="➕ Tạo đơn đặt hàng mới", bg="#2563EB", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=self._open_create_po_dialog).pack(side=tk.LEFT, padx=5)

        tk.Button(toolbar, text="🔍 Xem chi tiết Đơn hàng", bg="#0EA5E9", fg="#FFFFFF", command=self._view_po_details).pack(side=tk.LEFT, padx=5)
        tk.Button(toolbar, text="🔄 Tải lại danh sách", bg="#64748B", fg="#FFFFFF", command=self._load_orders_list).pack(side=tk.RIGHT, padx=5)

        self.tv_orders = ttk.Treeview(tab, columns=("id", "code", "supplier", "total", "status", "date"), show="headings")
        self.tv_orders.heading("id", text="ID")
        self.tv_orders.heading("code", text="Mã đơn hàng")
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
            self.tv_orders.insert("", tk.END, values=(
                r['id'], r['code'], r['supplier_name'], f"{r['total']:,.0f}", r['status'], r['created_at'][:10]
            ))

    def _open_create_po_dialog(self):
        CreatePODialog(self)

    def _view_po_details(self):
        sel = self.tv_orders.selection()
        if not sel:
            messagebox.showwarning("Chú ý", "Vui lòng chọn 1 đơn hàng!")
            return
        po_id = self.tv_orders.item(sel[0])["values"][0]
        PODetailsDialog(self, po_id)

    # --- TAB 5: GOODS RECEIPT ---
    def _build_goods_receipt_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 📥 Nhập kho ")

        toolbar = tk.Frame(tab, pady=10, padx=10)
        toolbar.pack(fill=tk.X)
        tk.Label(toolbar, text="Chọn đơn hàng đang giao (SHIPPING / PARTIAL) để nhập kho:").pack(side=tk.LEFT)
        tk.Button(toolbar, text="📦 Thực hiện Nhận hàng & Nhập kho", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=self._open_receive_goods_dialog).pack(side=tk.RIGHT, padx=5)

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
                SELECT po.*, s.name as supplier_name 
                FROM purchase_orders po
                JOIN organizations s ON po.supplier_org_id = s.id
                WHERE po.restaurant_org_id = ? AND po.status IN ('SHIPPING', 'CONFIRMED', 'PARTIAL')
                ORDER BY po.id DESC
            """, (self.session.org_id,)).fetchall()
            for r in rows:
                self.tv_shipping_pos.insert("", tk.END, values=(
                    r['id'], r['code'], r['supplier_name'], f"{r['total']:,.0f}", r['status'], r['created_at'][:10]
                ))
        finally:
            conn.close()

    def _open_receive_goods_dialog(self):
        sel = self.tv_shipping_pos.selection()
        if not sel:
            messagebox.showwarning("Chú ý", "Vui lòng chọn 1 đơn hàng để nhập kho!")
            return
        po_id = self.tv_shipping_pos.item(sel[0])["values"][0]
        ReceiveGoodsDialog(self, po_id)

    # --- TAB 6: STOCK ISSUES ---
    def _build_stock_issues_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 📤 Xuất kho FEFO ")

        toolbar = tk.Frame(tab, pady=8, padx=10, bg="#F8FAFC")
        toolbar.pack(fill=tk.X)

        if self.session.has_permission("issue.create"):
            tk.Button(toolbar, text="➕ Lập Phiếu Xuất Kho", bg="#D97706", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=self._open_create_issue_dialog).pack(side=tk.LEFT, padx=5)

        if self.session.has_permission("issue.approve"):
            tk.Button(toolbar, text="✔️ Duyệt Phiếu Xuất (>500k)", bg="#16A34A", fg="#FFFFFF", command=self._approve_issue).pack(side=tk.LEFT, padx=5)

        tk.Button(toolbar, text="🔄 Tải lại", bg="#64748B", fg="#FFFFFF", command=self._load_issues_list).pack(side=tk.RIGHT, padx=5)

        self.tv_issues = ttk.Treeview(tab, columns=("id", "reason", "total", "status", "creator", "date"), show="headings")
        self.tv_issues.heading("id", text="ID Phiếu")
        self.tv_issues.heading("reason", text="Lý do xuất")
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
                SELECT i.*, u.full_name as creator_name
                FROM stock_issues i
                JOIN users u ON i.created_by = u.id
                WHERE i.org_id = ?
                ORDER BY i.id DESC
            """, (self.session.org_id,)).fetchall()
            for r in rows:
                self.tv_issues.insert("", tk.END, values=(
                    r['id'], r['reason'], f"{r['total_value']:,.0f}", r['status'], r['creator_name'], r['created_at'][:16]
                ))
        finally:
            conn.close()

    def _open_create_issue_dialog(self):
        CreateStockIssueDialog(self)

    def _approve_issue(self):
        sel = self.tv_issues.selection()
        if not sel:
            messagebox.showwarning("Chú ý", "Vui lòng chọn 1 phiếu xuất để duyệt!")
            return
        vals = self.tv_issues.item(sel[0])["values"]
        issue_id, status = vals[0], vals[3]
        if status != "PENDING":
            messagebox.showinfo("Thông báo", "Phiếu xuất này đã được xử lý rồi!")
            return
        if messagebox.askyesno("Xác nhận", f"Duyệt phiếu xuất kho #{issue_id}?"):
            try:
                StockService.approve_stock_issue(self.session, issue_id, action="APPROVE")
                messagebox.showinfo("Thành công", "Đã duyệt phiếu xuất kho và trừ tồn FEFO!")
                self._load_issues_list()
                self._load_stock_lots()
            except Exception as e:
                messagebox.showerror("Lỗi", str(e))

    # --- TAB 7: STOCKTAKE ---
    def _build_stocktake_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 📋 Kiểm kê ")

        toolbar = tk.Frame(tab, pady=8, padx=10)
        toolbar.pack(fill=tk.X)

        if self.session.has_permission("stocktake.open"):
            tk.Button(toolbar, text="➕ Mở Đợt Kiểm kê Mới", bg="#2563EB", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=self._open_create_stocktake_dialog).pack(side=tk.LEFT, padx=5)

        if self.session.has_permission("stocktake.approve"):
            tk.Button(toolbar, text="✔️ Duyệt Kiểm kê & Điều chỉnh Tồn", bg="#16A34A", fg="#FFFFFF", command=self._approve_stocktake).pack(side=tk.LEFT, padx=5)

        self.tv_stocktakes = ttk.Treeview(tab, columns=("id", "status", "opener", "date", "note"), show="headings")
        self.tv_stocktakes.heading("id", text="ID Đợt")
        self.tv_stocktakes.heading("status", text="Trạng thái")
        self.tv_stocktakes.heading("opener", text="Người mở đợt")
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
                SELECT st.*, u.full_name as opener_name
                FROM stocktakes st
                JOIN users u ON st.opened_by = u.id
                WHERE st.org_id = ?
                ORDER BY st.id DESC
            """, (self.session.org_id,)).fetchall()
            for r in rows:
                self.tv_stocktakes.insert("", tk.END, values=(
                    r['id'], r['status'], r['opener_name'], r['opened_at'][:16], r['note'] or ""
                ))
        finally:
            conn.close()

    def _open_create_stocktake_dialog(self):
        CreateStocktakeDialog(self)

    def _approve_stocktake(self):
        sel = self.tv_stocktakes.selection()
        if not sel:
            messagebox.showwarning("Chú ý", "Vui lòng chọn 1 đợt kiểm kê!")
            return
        vals = self.tv_stocktakes.item(sel[0])["values"]
        st_id, status = vals[0], vals[1]
        if status != "OPEN":
            messagebox.showinfo("Thông báo", "Đợt kiểm kê này đã được duyệt!")
            return
        if messagebox.askyesno("Xác nhận", f"Duyệt đợt kiểm kê #{st_id} và điều chỉnh tồn kho tự động?"):
            try:
                StockService.approve_stocktake(self.session, st_id)
                messagebox.showinfo("Thành công", "Đã duyệt và điều chỉnh tồn kho thành công!")
                self._load_stocktakes_list()
                self._load_stock_lots()
            except Exception as e:
                messagebox.showerror("Lỗi", str(e))

    # --- TAB 8: REPORTS ---
    def _build_reports_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 📈 Báo cáo ")

        toolbar = tk.Frame(tab, pady=10, padx=10)
        toolbar.pack(fill=tk.X)
        tk.Button(toolbar, text="🔄 Tải báo cáo Nhập - Xuất - Tồn", bg="#0284C7", fg="#FFFFFF", command=self._load_report).pack(side=tk.LEFT, padx=5)
        tk.Button(toolbar, text="📥 Xuất Báo cáo ra File CSV", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=self._export_report_csv).pack(side=tk.LEFT, padx=5)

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
            self.tv_report.insert("", tk.END, values=(
                r['code'], r['name'], r['base_unit'], r['total_in'], r['total_out'], r['total_adjust'], r['current_stock']
            ))

    def _export_report_csv(self):
        file_path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files", "*.csv")])
        if file_path:
            try:
                ReportService.export_stock_report_to_csv(self.session, file_path)
                messagebox.showinfo("Thành công", f"Đã xuất báo cáo ra file:\n{file_path}")
            except Exception as e:
                messagebox.showerror("Lỗi", str(e))

    # --- TAB 9: SUB-ACCOUNTS (OWNER ONLY) ---
    def _build_subaccounts_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 👥 Nhân sự Quán ")

        toolbar = tk.Frame(tab, pady=10, padx=10)
        toolbar.pack(fill=tk.X)
        tk.Button(toolbar, text="➕ Tạo tài khoản Nhân viên / Quản lý", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=self._open_create_sub_dialog).pack(side=tk.LEFT, padx=5)
        tk.Button(toolbar, text="🔒 Khóa / Mở khóa tài khoản", bg="#DC2626", fg="#FFFFFF", command=self._toggle_lock_sub).pack(side=tk.LEFT, padx=5)

        self.tv_subacc = ttk.Treeview(tab, columns=("id", "username", "name", "role", "status"), show="headings")
        self.tv_subacc.heading("id", text="ID")
        self.tv_subacc.heading("username", text="Username")
        self.tv_subacc.heading("name", text="Họ và tên")
        self.tv_subacc.heading("role", text="Vai trò (Role)")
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

    def _open_create_sub_dialog(self):
        CreateSubAccountDialog(self)

    def _toggle_lock_sub(self):
        sel = self.tv_subacc.selection()
        if not sel:
            messagebox.showwarning("Chú ý", "Chọn 1 tài khoản!")
            return
        vals = self.tv_subacc.item(sel[0])["values"]
        uid, status = vals[0], vals[4]
        new_status = "locked" if status == "active" else "active"
        conn = get_connection()
        try:
            conn.execute("UPDATE users SET status=? WHERE id=? AND org_id=?", (new_status, uid, self.session.org_id))
            conn.commit()
            messagebox.showinfo("Thành công", f"Đã chuyển trạng thái tài khoản sang '{new_status}'")
            self._load_subaccounts()
        finally:
            conn.close()

# --- DIALOGS FOR RESTAURANT VIEWS ---

class IngredientFormDialog(tk.Toplevel):
    def __init__(self, parent_view, mode="ADD", data=None):
        super().__init__()
        self.parent_view = parent_view
        self.mode = mode
        self.data = data
        self.title("Thêm Nguyên Liệu Mới" if mode == "ADD" else "Sửa Nguyên Liệu")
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

        tk.Label(form, text="Nhóm (Thịt/Rau/Gia vị...):").grid(row=2, column=0, sticky=tk.W, pady=5)
        self.cat_e = ttk.Entry(form)
        self.cat_e.grid(row=2, column=1, pady=5)

        tk.Label(form, text="Đơn vị tính (kg/chai...):").grid(row=3, column=0, sticky=tk.W, pady=5)
        self.unit_e = ttk.Entry(form)
        self.unit_e.grid(row=3, column=1, pady=5)

        tk.Label(form, text="Mức tồn tối thiểu (Min):").grid(row=4, column=0, sticky=tk.W, pady=5)
        self.min_e = ttk.Entry(form)
        self.min_e.grid(row=4, column=1, pady=5)

        tk.Label(form, text="Hạn sử dụng (ngày):").grid(row=5, column=0, sticky=tk.W, pady=5)
        self.shelf_e = ttk.Entry(form)
        self.shelf_e.grid(row=5, column=1, pady=5)

        if self.mode == "EDIT" and self.data:
            self.code_e.insert(0, str(self.data[1]))
            self.name_e.insert(0, str(self.data[2]))
            self.cat_e.insert(0, str(self.data[3]))
            self.unit_e.insert(0, str(self.data[4]))
            self.min_e.insert(0, str(self.data[6]))
            self.shelf_e.insert(0, str(self.data[7]))

        btn = tk.Button(self, text="LƯU DỮ LIỆU", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 10, "bold"), command=self._save)
        btn.pack(pady=15)

    def _save(self):
        code = self.code_e.get().strip()
        name = self.name_e.get().strip()
        cat = self.cat_e.get().strip()
        unit = self.unit_e.get().strip()
        min_s = self.min_e.get().strip()
        shelf = self.shelf_e.get().strip()

        if not code or not name or not unit:
            messagebox.showwarning("Chú ý", "Điền các trường thông tin bắt buộc!")
            return

        try:
            if self.mode == "ADD":
                IngredientService.add_ingredient(self.parent_view.session, code, name, cat, unit, min_s or 0, shelf or 7)
            else:
                ing_id = self.data[0]
                IngredientService.update_ingredient(self.parent_view.session, ing_id, code, name, cat, unit, min_s or 0, shelf or 7)
            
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

        # Line item add area
        line_f = tk.LabelFrame(self, text="Thêm mặt hàng", padx=10, pady=5)
        line_f.pack(fill=tk.X, padx=15, pady=5)

        tk.Label(line_f, text="Sản phẩm NCC:").grid(row=0, column=0, sticky=tk.W)
        self.sp_combo = ttk.Combobox(line_f, state="readonly", width=30)
        self.sp_combo.grid(row=0, column=1, padx=5)

        tk.Label(line_f, text="Số lượng đặt:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.qty_e = ttk.Entry(line_f, width=15)
        self.qty_e.grid(row=1, column=1, sticky=tk.W, padx=5, pady=5)

        tk.Button(line_f, text="➕ Thêm vào đơn", bg="#2563EB", fg="#FFFFFF", command=self._add_line).grid(row=1, column=2, padx=10)

        # Table of items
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
        
        # Map ingredient (for demo, pick first matching ingredient or default)
        ing_rows = IngredientService.get_all_ingredients(self.parent_view.session)
        ing_id = ing_rows[0]['id'] if ing_rows else 1

        subtotal = qty * sp['price']
        self.items.append({
            'ingredient_id': ing_id,
            'supplier_product_id': sp['id'],
            'name': sp['name'],
            'qty': qty,
            'unit_price': sp['price'],
            'subtotal': subtotal
        })

        self.tv_items.insert("", tk.END, values=(sp['id'], sp['name'], qty, f"{sp['price']:,.0f}", f"{subtotal:,.0f}"))
        
        tot = sum(i['subtotal'] for i in self.items)
        self.lbl_total.config(text=f"TỔNG TIỀN: {tot:,.0f} VNĐ")

    def _submit_po(self):
        sup_idx = self.sup_combo.current()
        if sup_idx < 0 or not self.items:
            messagebox.showwarning("Chú ý", "Chưa chọn Nhà cung cấp hoặc đơn chưa có mặt hàng nào!")
            return
        sup_id = self.suppliers[sup_idx]['id']
        try:
            OrderService.create_purchase_order(self.parent_view.session, sup_id, self.items)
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
        tk.Label(self, text=f"Nhà cung cấp: {po['supplier_name']} | Trạng thái: {po['status']}").pack()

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
        self.lines = lines

        tk.Label(self, text="NHẬP SỐ THỰC NHẬN, SỐ LÔ VÀ HẠN SỬ DỤNG", font=("Helvetica", 11, "bold"), fg="#16A34A").pack(pady=10)

        # Table to enter receipt detail
        self.tv = ttk.Treeview(self, columns=("id", "name", "qty_ord", "qty_rec", "lot", "expiry"), show="headings")
        self.tv.heading("id", text="ID NL")
        self.tv.heading("name", text="Tên nguyên liệu")
        self.tv.heading("qty_ord", text="SL Đặt")
        self.tv.heading("qty_rec", text="SL Thực nhận")
        self.tv.heading("lot", text="Mã Lô hàng")
        self.tv.heading("expiry", text="Hạn dùng (YYYY-MM-DD)")

        self.tv.column("id", width=40)
        self.tv.column("name", width=160)
        self.tv.column("qty_ord", width=70)
        self.tv.column("qty_rec", width=90)
        self.tv.column("lot", width=100)
        self.tv.column("expiry", width=140)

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
                'ingredient_id': vals[0],
                'qty_received': float(vals[3]),
                'qty_damaged': 0.0,
                'lot_no': str(vals[4]),
                'expiry_date': str(vals[5]),
                'unit_cost': 50000.0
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

        tk.Label(line_f, text="Chọn Nguyên liệu:").grid(row=0, column=0)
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
        if idx < 0 or not qty:
            return
        ing = self.ingredients[idx]
        self.items.append({'ingredient_id': ing['id'], 'name': ing['name'], 'qty': float(qty)})
        self.tv.insert("", tk.END, values=(ing['id'], ing['name'], qty))

    def _save(self):
        if not self.items:
            return
        try:
            issue_id, status, total_val = StockService.create_stock_issue(self.parent_view.session, self.items, reason=self.reason_var.get())
            if status == "PENDING":
                messagebox.showwarning("Cần duyệt", f"Giá trị phiếu xuất ({total_val:,.0f} đ) vượt ngưỡng 500.000 đ!\nPhiếu #{issue_id} đang chờ Quản lý duyệt.")
            else:
                messagebox.showinfo("Thành công", f"Đã xuất kho thành công! Đã tự động trừ tồn theo FEFO.")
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
            messagebox.showinfo("Thành công", f"Đã mở đợt kiểm kê #{st_id}. Vui lòng duyệt để áp dụng điều chỉnh.")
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
            conn.execute("""
                INSERT INTO users (org_id, username, password_hash, full_name, role, status)
                VALUES (?, ?, ?, ?, ?, 'active')
            """, (self.parent_view.session.org_id, username, pw_hash, full_name, role))
            conn.commit()
            messagebox.showinfo("Thành công", f"Đã tạo tài khoản {role.upper()} cho nhân viên!")
            self.parent_view._load_subaccounts()
            self.destroy()
        except Exception as e:
            messagebox.showerror("Lỗi", str(e))
        finally:
            conn.close()
