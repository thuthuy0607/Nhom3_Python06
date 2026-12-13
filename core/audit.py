# core/audit.py
import os
import sys
from datetime import datetime
from core.db import get_connection

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def log_action(session, action, entity, entity_id=None, old_val=None, new_val=None, conn=None):
    close_conn = False
    if conn is None:
        conn = get_connection()
        close_conn = True

    try:
        user_id = session.user_id if session else None
        org_id = session.org_id if session else None
        created_at = datetime.now().isoformat()

        conn.execute("""
            INSERT INTO audit_logs (user_id, org_id, action, entity, entity_id, old_value, new_value, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (user_id, org_id, action, entity, entity_id, str(old_val) if old_val is not None else None, str(new_val) if new_val is not None else None, created_at))
        
        if close_conn:
            conn.commit()
    finally:
        if close_conn:
            conn.close()
