# ui/main_window.py
import tkinter as tk
from tkinter import ttk, messagebox
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ui.restaurant_views import RestaurantViews
from ui.supplier_views import SupplierViews
from ui.admin_views import AdminViews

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

        # Title Left
        lbl_title = tk.Label(
            header_frame, 
            text=" KHO NGUYÊN LIỆU QUÁN ĂN ", 
            font=("Helvetica", 14, "bold"), 
            fg="#FFFFFF", 
            bg="#1E3A8A"
        )
        lbl_title.pack(side=tk.LEFT, pady=12)

        # Logout Right
        btn_logout = tk.Button(
            header_frame, 
            text="🚪 Đăng xuất", 
            font=("Helvetica", 9, "bold"), 
            bg="#DC2626", 
            fg="#FFFFFF", 
            bd=0, 
            padx=12, 
            pady=5, 
            cursor="hand2",
            command=self._do_logout
        )
        btn_logout.pack(side=tk.RIGHT, pady=12)

        # User Info Right
        role_display = self.session.role.upper()
        info_text = f"👤 {self.session.full_name} | Quyền: [{role_display}] | Đơn vị: {self.session.org_name}"
        lbl_user = tk.Label(
            header_frame, 
            text=info_text, 
            font=("Helvetica", 10), 
            fg="#E2E8F0", 
            bg="#1E3A8A"
        )
        lbl_user.pack(side=tk.RIGHT, padx=20, pady=12)

    def _build_body(self):
        container = tk.Frame(self, bg="#F1F5F9", padx=10, pady=10)
        container.pack(fill=tk.BOTH, expand=True)

        self.notebook = ttk.Notebook(container)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        # Load view based on role
        if self.session.role == "admin":
            AdminViews(self.notebook, self.session)
        elif self.session.role == "supplier":
            SupplierViews(self.notebook, self.session)
        else: # owner, manager, warehouse
            RestaurantViews(self.notebook, self.session)

    def _do_logout(self):
        if messagebox.askyesno("Đăng xuất", "Bạn có chắc chắn muốn đăng xuất khỏi hệ thống?"):
            self.destroy()
            self.on_logout_callback()
