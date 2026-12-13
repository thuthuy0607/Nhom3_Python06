# ui/login_view.py
import tkinter as tk
from tkinter import ttk, messagebox
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.auth import login, hash_password
from core.db import get_connection

class LoginView(tk.Tk):
    def __init__(self, on_login_success):
        super().__init__()
        self.on_login_success = on_login_success
        self.title("Hệ thống Quản lý Kho Nguyên liệu Quán ăn - Đăng nhập Demo")
        self.geometry("620x650")
        self.resizable(False, False)
        
        # Background
        self.configure(bg="#F1F5F9")
        self._build_ui()

    def _build_ui(self):
        # 1. Header Banner
        header_frame = tk.Frame(self, bg="#1E3A8A", height=75)
        header_frame.pack(fill=tk.X)
        
        title_label = tk.Label(
            header_frame, 
            text="QUẢN LÝ KHO NGUYÊN LIỆU QUÁN ĂN", 
            font=("Helvetica", 15, "bold"), 
            fg="#FFFFFF", 
            bg="#1E3A8A"
        )
        title_label.pack(pady=(12, 2))

        subtitle_label = tk.Label(
            header_frame, 
            text="Hệ thống Kiểm soát Tồn kho FEFO & Đặt hàng Nhà cung cấp", 
            font=("Helvetica", 9), 
            fg="#93C5FD", 
            bg="#1E3A8A"
        )
        subtitle_label.pack()

        # 2. Main Container
        container = tk.Frame(self, bg="#F1F5F9", padx=20, pady=15)
        container.pack(fill=tk.BOTH, expand=True)

        # 3. Quick Demo Select Box (1-Click Fill)
        quick_frame = tk.LabelFrame(
            container, 
            text=" ⚡ CHỌN NHANH TÀI KHOẢN MAU DEMO (TỰ ĐỘNG ĐIỀN) ", 
            font=("Helvetica", 9, "bold"), 
            fg="#1D4ED8", 
            bg="#FFFFFF", 
            padx=15, 
            pady=10, 
            bd=1, 
            relief=tk.RIDGE
        )
        quick_frame.pack(fill=tk.X, pady=(0, 10))

        tk.Label(quick_frame, text="Chọn vai trò Demo:", font=("Helvetica", 9), bg="#FFFFFF").pack(side=tk.LEFT, padx=(0, 10))

        self.demo_accounts = [
            ("👑 Chủ Quán (owner_quan1)", "owner_quan1", "123456"),
            ("👔 Quản Lý Quán (manager_quan1)", "manager_quan1", "123456"),
            ("📦 Thủ Kho Quán (nvkho_quan1)", "nvkho_quan1", "123456"),
            ("🚚 NCC Hải Sản (ncc_haisan)", "ncc_haisan", "123456"),
            ("🥬 NCC Rau Sạch (ncc_rausach)", "ncc_rausach", "123456"),
            ("🧂 NCC Gia Vị & Khô (ncc_giavi)", "ncc_giavi", "123456"),
            ("🥚 NCC Trứng Ba Huân (ncc_trung)", "ncc_trung", "123456"),
            ("⚙️ Admin Hệ Thống (admin)", "admin", "admin123")
        ]

        combo_values = [item[0] for item in self.demo_accounts]
        self.quick_combo = ttk.Combobox(quick_frame, values=combo_values, state="readonly", width=38, font=("Helvetica", 9))
        self.quick_combo.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        self.quick_combo.current(0) # Default to Owner
        self.quick_combo.bind("<<ComboboxSelected>>", self._on_quick_select)

        # 4. Login Form
        form_frame = tk.LabelFrame(
            container, 
            text=" 🔐 ĐĂNG NHẬP HỆ THỐNG ", 
            font=("Helvetica", 10, "bold"), 
            fg="#0F172A", 
            bg="#FFFFFF", 
            padx=20, 
            pady=15, 
            bd=1, 
            relief=tk.RIDGE
        )
        form_frame.pack(fill=tk.X, pady=(0, 10))

        # Username
        tk.Label(form_frame, text="Tên đăng nhập (Username):", font=("Helvetica", 9, "bold"), bg="#FFFFFF", fg="#334155").pack(anchor=tk.W, pady=(0, 2))
        self.username_entry = ttk.Entry(form_frame, font=("Helvetica", 10))
        self.username_entry.pack(fill=tk.X, pady=(0, 10))

        # Password
        tk.Label(form_frame, text="Mật khẩu (Password):", font=("Helvetica", 9, "bold"), bg="#FFFFFF", fg="#334155").pack(anchor=tk.W, pady=(0, 2))
        self.password_entry = ttk.Entry(form_frame, font=("Helvetica", 10), show="*")
        self.password_entry.pack(fill=tk.X, pady=(0, 15))
        self.password_entry.bind("<Return>", lambda event: self._do_login())

        # Buttons
        btn_frame = tk.Frame(form_frame, bg="#FFFFFF")
        btn_frame.pack(fill=tk.X)

        login_btn = tk.Button(
            btn_frame, 
            text="🔑 ĐĂNG NHẬP HỆ THỐNG", 
            font=("Helvetica", 10, "bold"), 
            bg="#2563EB", 
            fg="#FFFFFF", 
            activebackground="#1D4ED8",
            activeforeground="#FFFFFF",
            bd=0, 
            padx=15, 
            pady=8,
            cursor="hand2",
            command=self._do_login
        )
        login_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))

        reg_btn = tk.Button(
            btn_frame, 
            text="📝 Đăng ký tài khoản", 
            font=("Helvetica", 9), 
            bg="#E2E8F0", 
            fg="#334155", 
            bd=0, 
            padx=15, 
            pady=8,
            cursor="hand2",
            command=self._open_register_dialog
        )
        reg_btn.pack(side=tk.RIGHT, fill=tk.X, expand=True)

        # 5. Table of Demo Accounts (Visual Reference)
        tbl_frame = tk.LabelFrame(
            container, 
            text=" 📋 BẢNG TÀI KHOẢN MAU ĐỂ BÁO CÁO & DEMO ", 
            font=("Helvetica", 9, "bold"), 
            fg="#16A34A", 
            bg="#FFFFFF", 
            padx=10, 
            pady=8, 
            bd=1, 
            relief=tk.RIDGE
        )
        tbl_frame.pack(fill=tk.BOTH, expand=True)

        self.tv_accounts = ttk.Treeview(
            tbl_frame, 
            columns=("role", "user", "pass", "unit"), 
            show="headings", 
            height=7
        )
        self.tv_accounts.heading("role", text="Vai trò")
        self.tv_accounts.heading("user", text="Username")
        self.tv_accounts.heading("pass", text="Mật khẩu")
        self.tv_accounts.heading("unit", text="Tổ chức / Đơn vị")

        self.tv_accounts.column("role", width=120)
        self.tv_accounts.column("user", width=110)
        self.tv_accounts.column("pass", width=75)
        self.tv_accounts.column("unit", width=220)

        self.tv_accounts.pack(fill=tk.BOTH, expand=True)

        # Insert sample account data
        sample_rows = [
            ("Chủ Quán (Owner)", "owner_quan1", "123456", "Quán Ăn Ngon Sài Gòn"),
            ("Quản Lý (Manager)", "manager_quan1", "123456", "Quán Ăn Ngon Sài Gòn"),
            ("Thủ Kho (Warehouse)", "nvkho_quan1", "123456", "Quán Ăn Ngon Sài Gòn"),
            ("NCC Hải Sản", "ncc_haisan", "123456", "NCC Hải Sản Duy Tân"),
            ("NCC Rau Sạch", "ncc_rausach", "123456", "Nông Sản Đà Lạt"),
            ("NCC Gia Vị & Khô", "ncc_giavi", "123456", "Gia Vị Bách Hóa Sài Gòn"),
            ("NCC Trứng Ba Huân", "ncc_trung", "123456", "Trang Trại Ba Huân"),
            ("Quản Trị Viên (Admin)", "admin", "admin123", "Hệ thống Admin")
        ]
        for row in sample_rows:
            self.tv_accounts.insert("", tk.END, values=row)

        self.tv_accounts.bind("<Double-1>", self._on_tree_double_click)

        # Auto select first demo account into entries
        self._on_quick_select(None)

    def _on_quick_select(self, event):
        idx = self.quick_combo.current()
        if idx >= 0:
            item = self.demo_accounts[idx]
            self.username_entry.delete(0, tk.END)
            self.username_entry.insert(0, item[1])
            self.password_entry.delete(0, tk.END)
            self.password_entry.insert(0, item[2])

    def _on_tree_double_click(self, event):
        sel = self.tv_accounts.selection()
        if sel:
            vals = self.tv_accounts.item(sel[0])["values"]
            user, pw = vals[1], vals[2]
            self.username_entry.delete(0, tk.END)
            self.username_entry.insert(0, user)
            self.password_entry.delete(0, tk.END)
            self.password_entry.insert(0, pw)

    def _do_login(self):
        username = self.username_entry.get().strip()
        password = self.password_entry.get().strip()

        if not username or not password:
            messagebox.showwarning("Cảnh báo", "Vui lòng nhập đầy đủ Tên đăng nhập và Mật khẩu!")
            return

        try:
            session = login(username, password)
            messagebox.showinfo("Thành công", f"Xin chào {session.full_name}!\nVai trò: [{session.role.upper()}]\nĐơn vị: {session.org_name}")
            self.destroy()
            self.on_login_success(session)
        except Exception as e:
            messagebox.showerror("Lỗi đăng nhập", str(e))

    def _open_register_dialog(self):
        RegDialog(self)

class RegDialog(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("Đăng ký Tài khoản Mới (Chờ Admin duyệt)")
        self.geometry("440x520")
        self.resizable(False, False)
        self.grab_set()

        self._build_form()

    def _build_form(self):
        tk.Label(self, text="ĐĂNG KÝ TỔ CHỨC & TÀI KHOẢN MỚI", font=("Helvetica", 11, "bold"), fg="#1E3A8A").pack(pady=15)

        form = tk.Frame(self, padx=25)
        form.pack(fill=tk.BOTH, expand=True)

        tk.Label(form, text="Loại tổ chức:").grid(row=0, column=0, sticky=tk.W, pady=6)
        self.org_type_var = tk.StringVar(value="restaurant")
        ttk.Radiobutton(form, text="Quán ăn", variable=self.org_type_var, value="restaurant").grid(row=0, column=1, sticky=tk.W)
        ttk.Radiobutton(form, text="Nhà cung cấp", variable=self.org_type_var, value="supplier").grid(row=0, column=1, sticky=tk.E)

        tk.Label(form, text="Tên quán / Công ty:").grid(row=1, column=0, sticky=tk.W, pady=6)
        self.org_name_e = ttk.Entry(form, width=28)
        self.org_name_e.grid(row=1, column=1, pady=6)

        tk.Label(form, text="SĐT liên hệ:").grid(row=2, column=0, sticky=tk.W, pady=6)
        self.org_phone_e = ttk.Entry(form, width=28)
        self.org_phone_e.grid(row=2, column=1, pady=6)

        tk.Label(form, text="Họ và tên đại diện:").grid(row=3, column=0, sticky=tk.W, pady=6)
        self.full_name_e = ttk.Entry(form, width=28)
        self.full_name_e.grid(row=3, column=1, pady=6)

        tk.Label(form, text="Tên đăng nhập:").grid(row=4, column=0, sticky=tk.W, pady=6)
        self.username_e = ttk.Entry(form, width=28)
        self.username_e.grid(row=4, column=1, pady=6)

        tk.Label(form, text="Mật khẩu:").grid(row=5, column=0, sticky=tk.W, pady=6)
        self.pw_e = ttk.Entry(form, width=28, show="*")
        self.pw_e.grid(row=5, column=1, pady=6)

        save_btn = tk.Button(self, text="📝 GỬI ĐĂNG KÝ TÀI KHOẢN", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 10, "bold"), pady=6, command=self._save_register)
        save_btn.pack(pady=20)

    def _save_register(self):
        org_type = self.org_type_var.get()
        org_name = self.org_name_e.get().strip()
        phone = self.org_phone_e.get().strip()
        full_name = self.full_name_e.get().strip()
        username = self.username_e.get().strip()
        password = self.pw_e.get().strip()

        if not org_name or not full_name or not username or not password:
            messagebox.showwarning("Thiếu thông tin", "Vui lòng điền đầy đủ thông tin bắt buộc!")
            return

        conn = get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("INSERT INTO organizations (type, name, phone, status) VALUES (?, ?, ?, 'pending')", (org_type, org_name, phone))
            org_id = cursor.lastrowid

            role = "owner" if org_type == "restaurant" else "supplier"
            pw_hash = hash_password(password)

            cursor.execute("""
                INSERT INTO users (org_id, username, password_hash, full_name, role, status)
                VALUES (?, ?, ?, ?, ?, 'pending')
            """, (org_id, username, pw_hash, full_name, email if 'email' in locals() else None, role))
            conn.commit()

            messagebox.showinfo("Thành công", "Đăng ký thành công! Tài khoản của bạn đang chờ Admin phê duyệt.")
            self.destroy()
        except Exception as e:
            messagebox.showerror("Lỗi", f"Không thể đăng ký: {e}")
        finally:
            conn.close()
