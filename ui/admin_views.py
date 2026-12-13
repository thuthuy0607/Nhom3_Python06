# ui/admin_views.py
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sys
import os
import shutil

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import DB_PATH
from core.db import get_connection

class AdminViews:
    def __init__(self, parent_notebook, session):
        self.notebook = parent_notebook
        self.session = session

        self._build_accounts_approval_tab()
        self._build_audit_logs_tab()
        self._build_system_settings_tab()

    # TAB 1: Accounts Approval & Management
    def _build_accounts_approval_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 🔐 Duyệt Tài Khoản Quán & NCC ")

        toolbar = tk.Frame(tab, bg="#F8FAFC", pady=8, padx=10)
        toolbar.pack(fill=tk.X)

        tk.Button(toolbar, text="✔️ KÍCH HOẠT / DUYỆT TÀI KHOẢN", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=lambda: self._set_user_status("active")).pack(side=tk.LEFT, padx=5)
        tk.Button(toolbar, text="🔒 KHÓA TÀI KHOẢN", bg="#DC2626", fg="#FFFFFF", font=("Helvetica", 9, "bold"), command=lambda: self._set_user_status("locked")).pack(side=tk.LEFT, padx=5)
        tk.Button(toolbar, text="🔄 Tải lại danh sách", bg="#64748B", fg="#FFFFFF", command=self._load_pending_users).pack(side=tk.RIGHT, padx=5)

        self.tv_users = ttk.Treeview(tab, columns=("id", "username", "full_name", "role", "org_name", "org_type", "status"), show="headings")
        self.tv_users.heading("id", text="ID")
        self.tv_users.heading("username", text="Username")
        self.tv_users.heading("full_name", text="Họ và tên")
        self.tv_users.heading("role", text="Vai trò")
        self.tv_users.heading("org_name", text="Tên Tổ chức / Quán")
        self.tv_users.heading("org_type", text="Loại tổ chức")
        self.tv_users.heading("status", text="Trạng thái")

        self.tv_users.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self._load_pending_users()

    def _load_pending_users(self):
        for item in self.tv_users.get_children():
            self.tv_users.delete(item)
        conn = get_connection()
        try:
            rows = conn.execute("""
                SELECT u.id, u.username, u.full_name, u.role, u.status, u.org_id,
                       o.name as org_name, o.type as org_type
                FROM users u
                LEFT JOIN organizations o ON u.org_id = o.id
                ORDER BY u.id DESC
            """, ()).fetchall()
            for r in rows:
                self.tv_users.insert("", tk.END, values=(
                    r['id'], r['username'], r['full_name'], r['role'],
                    r['org_name'] or "N/A", r['org_type'] or "N/A", r['status']
                ))
        finally:
            conn.close()

    def _set_user_status(self, new_status):
        sel = self.tv_users.selection()
        if not sel:
            messagebox.showwarning("Chú ý", "Vui lòng chọn 1 tài khoản!")
            return
        vals = self.tv_users.item(sel[0])["values"]
        uid, org_id = vals[0], vals[4]

        conn = get_connection()
        try:
            conn.execute("UPDATE users SET status=? WHERE id=?", (new_status, uid))
            # Also update organization status if user is owner/supplier
            conn.execute("UPDATE organizations SET status=? WHERE id=(SELECT org_id FROM users WHERE id=?)", (new_status, uid))
            conn.commit()
            messagebox.showinfo("Thành công", f"Đã chuyển trạng thái tài khoản #{uid} sang '{new_status}'!")
            self._load_pending_users()
        except Exception as e:
            messagebox.showerror("Lỗi", str(e))
        finally:
            conn.close()

    # TAB 2: Audit Logs Viewer
    def _build_audit_logs_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" 📜 Nhật Ký Hoạt Động ")

        toolbar = tk.Frame(tab, bg="#F8FAFC", pady=8, padx=10)
        toolbar.pack(fill=tk.X)
        tk.Button(toolbar, text="🔄 Tải lại Nhật ký Truy vết", bg="#0284C7", fg="#FFFFFF", command=self._load_audit_logs).pack(side=tk.LEFT)

        self.tv_audit = ttk.Treeview(tab, columns=("id", "user", "action", "entity", "entity_id", "date"), show="headings")
        self.tv_audit.heading("id", text="ID Log")
        self.tv_audit.heading("user", text="User ID")
        self.tv_audit.heading("action", text="Hành động")
        self.tv_audit.heading("entity", text="Đối tượng (Entity)")
        self.tv_audit.heading("entity_id", text="Entity ID")
        self.tv_audit.heading("date", text="Thời điểm")

        self.tv_audit.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self._load_audit_logs()

    def _load_audit_logs(self):
        for item in self.tv_audit.get_children():
            self.tv_audit.delete(item)
        conn = get_connection()
        try:
            rows = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 200").fetchall()
            for r in rows:
                self.tv_audit.insert("", tk.END, values=(r['id'], r['user_id'], r['action'], r['entity'], r['entity_id'], r['created_at'][:19]))
        finally:
            conn.close()

    # TAB 3: System Settings & Backup
    def _build_system_settings_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=" ⚙️ Cấu Hình & Sao Lưu ")

        frame = tk.LabelFrame(tab, text="Sao lưu và Khôi phục Cơ sở dữ liệu SQLite", padx=20, pady=20, font=("Helvetica", 10, "bold"))
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)

        tk.Label(frame, text="File CSDL hiện tại: " + DB_PATH, font=("Helvetica", 9, "italic")).pack(anchor=tk.W, pady=5)

        tk.Button(frame, text="💾 SAO LƯU CƠ SỞ DỮ LIỆU (.DB)", bg="#16A34A", fg="#FFFFFF", font=("Helvetica", 10, "bold"), padx=15, pady=8, command=self._backup_db).pack(anchor=tk.W, pady=10)

    def _backup_db(self):
        save_path = filedialog.asksaveasfilename(defaultextension=".db", filetypes=[("Database Files", "*.db")], initialfile="kho_nguyen_lieu_backup.db")
        if save_path:
            try:
                shutil.copyfile(DB_PATH, save_path)
                messagebox.showinfo("Thành công", f"Đã sao lưu thành công CSDL ra:\n{save_path}")
            except Exception as e:
                messagebox.showerror("Lỗi", str(e))
