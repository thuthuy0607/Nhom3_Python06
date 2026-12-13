# core/auth.py
import hashlib
import os
import sys
from datetime import datetime, timedelta
from functools import wraps

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import MAX_FAILED_ATTEMPTS, LOCK_MINUTES, ROLE_PERMISSIONS
from core.db import get_connection

class PermissionDenied(Exception):
    pass

class AuthenticationError(Exception):
    pass

class Session:
    def __init__(self, user_id, username, full_name, org_id, org_type, org_name, role):
        self.user_id = user_id
        self.username = username
        self.full_name = full_name
        self.org_id = org_id
        self.org_type = org_type
        self.org_name = org_name
        self.role = role
        self.login_time = datetime.now()
        self.last_active = datetime.now()

    def has_permission(self, perm_code):
        if self.role == "admin":
            return True
        user_perms = ROLE_PERMISSIONS.get(self.role, set())
        return perm_code in user_perms

def hash_password(password: str, salt: bytes = None) -> str:
    if salt is None:
        salt = os.urandom(16)
    pw_hash = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 100000)
    return salt.hex() + ":" + pw_hash.hex()

def verify_password(stored_password_hash: str, provided_password: str) -> bool:
    try:
        salt_hex, hash_hex = stored_password_hash.split(":")
        salt = bytes.fromhex(salt_hex)
        pw_hash = hashlib.pbkdf2_hmac('sha256', provided_password.encode('utf-8'), salt, 100000)
        return pw_hash.hex() == hash_hex
    except Exception:
        return False

def login(username, password, db_path=None):
    conn = get_connection(db_path) if db_path else get_connection()
    try:
        row = conn.execute("""
            SELECT u.id, u.org_id, u.username, u.full_name, u.role, u.status as user_status, 
                   u.password_hash, u.failed_attempts, u.locked_until,
                   o.type as org_type, o.name as org_name, o.status as org_status
            FROM users u
            LEFT JOIN organizations o ON u.org_id = o.id
            WHERE u.username = ?
        """, (username,)).fetchone()

        if row is None:
            raise AuthenticationError("Tên đăng nhập hoặc mật khẩu không chính xác.")

        uid = row["id"]
        org_id = row["org_id"]
        role = row["role"]
        user_status = row["user_status"]
        pw_hash = row["password_hash"]
        failed = row["failed_attempts"]
        locked_until = row["locked_until"]
        org_type = row["org_type"]
        org_name = row["org_name"]
        org_status = row["org_status"]

        # Check account status
        if user_status != "active":
            raise AuthenticationError(f"Tài khoản của bạn đang ở trạng thái: '{user_status}'. Vui lòng liên hệ Admin.")

        if role != "admin" and org_status and org_status != "active":
            raise AuthenticationError(f"Tổ chức ({org_name}) chưa được kích hoạt hoặc đã bị khóa.")

        # Check lock time
        if locked_until:
            lock_time = datetime.fromisoformat(locked_until)
            if lock_time > datetime.now():
                remaining = int((lock_time - datetime.now()).total_seconds() / 60) + 1
                raise AuthenticationError(f"Tài khoản đang bị khóa tạm thời do nhập sai quá 5 lần. Thử lại sau {remaining} phút.")
            else:
                failed = 0

        # Verify password
        if not verify_password(pw_hash, password):
            failed += 1
            until_str = None
            if failed >= MAX_FAILED_ATTEMPTS:
                until_str = (datetime.now() + timedelta(minutes=LOCK_MINUTES)).isoformat()
            
            conn.execute("UPDATE users SET failed_attempts=?, locked_until=? WHERE id=?",
                         (failed, until_str, uid))
            conn.commit()
            if failed >= MAX_FAILED_ATTEMPTS:
                raise AuthenticationError(f"Bạn đã nhập sai {MAX_FAILED_ATTEMPTS} lần. Tài khoản bị khóa {LOCK_MINUTES} phút.")
            else:
                raise AuthenticationError(f"Sai mật khẩu! Còn {MAX_FAILED_ATTEMPTS - failed} lần thử.")

        # Reset failed attempts
        conn.execute("UPDATE users SET failed_attempts=0, locked_until=NULL WHERE id=?", (uid,))
        conn.commit()

        return Session(
            user_id=uid,
            username=row["username"],
            full_name=row["full_name"],
            org_id=org_id,
            org_type=org_type or "system",
            org_name=org_name or "Hệ thống Admin",
            role=role
        )
    finally:
        conn.close()

def require_permission(code):
    def decorator(func):
        @wraps(func)
        def wrapper(session, *args, **kwargs):
            if session is None:
                raise PermissionDenied(f"Bạn cần đăng nhập để thực hiện thao tác '{code}'!")
            if not session.has_permission(code):
                raise PermissionDenied(f"Vai trò '{session.role}' không có quyền thực hiện thao tác '{code}'!")
            return func(session, *args, **kwargs)
        return wrapper
    return decorator
