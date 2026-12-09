"""Entry point for the PharmaCare Pro Pharmacy Management System."""

from __future__ import annotations

import customtkinter as ctk

from app.auth.permissions import UserSession
from app.config import APP_NAME, DEFAULT_DB_PATH
from app.database.connection import DatabaseManager
from app.database.init_db import initialize_database
from app.database.seed_data import seed_database
from app.services.container import ServiceContainer
from app.ui.theme import Theme, configure_global_theme
from app.ui.views.login_view import LoginView
from app.ui.views.main_window import MainWindow


class PharmacyApp(ctk.CTk):
    """Top-level Tkinter/CustomTkinter application window."""

    def __init__(self) -> None:
        super().__init__()
        configure_global_theme()

        self.title(f"{APP_NAME} — Pharmacy Management System")
        self.configure(fg_color=Theme.BG)

        width, height = 1320, 820
        sx = max(0, (self.winfo_screenwidth() - width) // 2)
        sy = max(0, (self.winfo_screenheight() - height) // 2)
        self.geometry(f"{width}x{height}+{sx}+{sy}")
        self.minsize(1080, 680)

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Initialize SQLite database and seed realistic dummy data on first launch
        db = DatabaseManager(DEFAULT_DB_PATH)
        initialize_database(db)
        seed_database(db)

        self.services = ServiceContainer(db)
        self.services.inventory.refresh_expiry_states()

        self._active_frame: ctk.CTkFrame | None = None
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._show_login()

    def _set_frame(self, frame: ctk.CTkFrame) -> None:
        if self._active_frame is not None:
            self._active_frame.destroy()
        self._active_frame = frame
        self._active_frame.grid(row=0, column=0, sticky="nsew")

    def _show_login(self) -> None:
        self._set_frame(LoginView(self, self.services, self._on_login_success))

    def _on_login_success(self, session: UserSession) -> None:
        self.services.inventory.refresh_expiry_states(session)
        self._set_frame(MainWindow(self, self.services, session, self._show_login))

    def _on_close(self) -> None:
        if self.services.auth.current_user is not None:
            self.services.auth.logout()
        self.destroy()


def main() -> None:
    app = PharmacyApp()
    app.mainloop()


if __name__ == "__main__":
    main()
