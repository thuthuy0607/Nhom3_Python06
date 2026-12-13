# main.py
import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from core.db import init_db
from seed_data import seed
from ui.login_view import LoginView
from ui.main_window import MainWindow

class ApplicationController:
    def __init__(self):
        # 1. Initialize DB and Seed initial demo data
        init_db()
        seed()
        self.current_session = None

    def start(self):
        self._show_login()

    def _show_login(self):
        self.login_window = LoginView(on_login_success=self._on_login_success)
        self.login_window.mainloop()

    def _on_login_success(self, session):
        self.current_session = session
        self.main_window = MainWindow(session=session, on_logout_callback=self._on_logout)
        self.main_window.mainloop()

    def _on_logout(self):
        self.current_session = None
        self._show_login()

if __name__ == "__main__":
    app = ApplicationController()
    app.start()
