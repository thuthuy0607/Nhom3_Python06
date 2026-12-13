# ui/supplier_views.py
import tkinter as tk
from tkinter import ttk, messagebox
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from services.order_service import OrderService
from services.supplier_service import SupplierService
from core.db import get_connection

class SupplierViews:
    def __init__(self, parent_notebook, session):
        self.notebook = parent_notebook
        self.session = session

        self._build_orders_tab()
        self._build_products_tab()

    # TAB 1: Supplier Orders
    def _build_orders_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 🚚 Đơn Hàng Nhận Được ")

        toolbar = tk.Frame(tab, bg="#F8FAFC", pady=8, padx=10)
        toolbar.pack(fill=tk.X)

        tk.Button(toolbar, text="✔️ Xác nhận Đơn", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=lambda: self._respond_order("CONFIRM")).pack(side=tk.LEFT, padx=5)
        tk.Button(toolbar, text="🚚 Đang giao hàng", bg="#2563EB", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=lambda: self._respond_order("SHIP")).pack(side=tk.LEFT, padx=5)
        tk.Button(toolbar, text="❌ Từ chối Đơn", bg="#EF4444", fg="#FFFFFF", command=lambda: self._respond_order("REJECT")).pack(side=tk.LEFT, padx=5)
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
            self.tv_orders.insert("", tk.END, values=(
                r['id'], r['code'], r['restaurant_name'], f"{r['total']:,.0f}", r['status'], r['created_at'][:10]
            ))

    def _respond_order(self, action):
        sel = self.tv_orders.selection()
        if not sel:
            messagebox.showwarning("Chú ý", "Chọn 1 đơn hàng!")
            return
        po_id = self.tv_orders.item(sel[0])["values"][0]
        try:
            OrderService.respond_purchase_order(self.session, po_id, action)
            messagebox.showinfo("Thành công", f"Đã cập nhật trạng thái đơn hàng #{po_id} sang '{action}'!")
            self._load_orders()
        except Exception as e:
            messagebox.showerror("Lỗi", str(e))

    # TAB 2: Supplier Products & Pricing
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
