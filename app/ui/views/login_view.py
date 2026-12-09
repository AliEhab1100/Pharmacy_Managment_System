"""Modern login screen for PharmaCare Pro."""

from __future__ import annotations

from typing import Callable

import customtkinter as ctk

from app.auth.permissions import UserSession
from app.auth.session import AuthenticationError
from app.services.container import ServiceContainer
from app.ui.theme import Theme


class LoginView(ctk.CTkFrame):
    """Split-panel login screen with role-based demo quick-fill."""

    def __init__(
        self,
        master: ctk.CTk,
        services: ServiceContainer,
        on_login_success: Callable[[UserSession], None],
    ) -> None:
        super().__init__(master, fg_color=Theme.BG)
        self.services = services
        self.on_login_success = on_login_success

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        card = ctk.CTkFrame(
            self,
            fg_color=Theme.SURFACE,
            corner_radius=16,
            border_width=1,
            border_color=Theme.BORDER,
            width=880,
            height=540,
        )
        card.grid(row=0, column=0, padx=32, pady=32)
        card.grid_propagate(False)
        card.grid_rowconfigure(0, weight=1)
        card.grid_columnconfigure(0, weight=10)
        card.grid_columnconfigure(1, weight=11)

        # Left dark navy brand panel
        left = ctk.CTkFrame(card, fg_color=Theme.SIDEBAR_BG, corner_radius=14)
        left.grid(row=0, column=0, sticky="nsew", padx=(10, 0), pady=10)
        left.grid_columnconfigure(0, weight=1)

        badge = ctk.CTkLabel(
            left,
            text="  +  ",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=26, weight="bold"),
            fg_color=Theme.PRIMARY,
            text_color="#FFFFFF",
            corner_radius=12,
            width=54,
            height=54,
        )
        badge.grid(row=0, column=0, sticky="w", padx=32, pady=(42, 16))

        settings = self.services.settings.get_all_settings()
        ctk.CTkLabel(
            left,
            text=settings.get("pharmacy_name", "PharmaCare"),
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=24, weight="bold"),
            text_color="#FFFFFF",
            anchor="w",
            wraplength=310,
        ).grid(row=1, column=0, sticky="w", padx=32, pady=(0, 6))

        ctk.CTkLabel(
            left,
            text="Pharmacy Operations, Inventory & FEFO Dispensing",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=13),
            text_color="#94A3B8",
            anchor="w",
            wraplength=310,
            justify="left",
        ).grid(row=2, column=0, sticky="w", padx=32, pady=(0, 28))

        highlights = [
            "Pharmacy Managment System"
        ]
        for idx, item in enumerate(highlights, start=3):
            ctk.CTkLabel(
                left,
                text=f"✓  {item}",
                font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12),
                text_color="#E2E8F0",
                anchor="w",
            ).grid(row=idx, column=0, sticky="w", padx=32, pady=6)

        ctk.CTkLabel(
            left,
            text="Local Desktop Edition · v1.0",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=11),
            text_color="#64748B",
            anchor="w",
        ).grid(row=8, column=0, sticky="sw", padx=32, pady=(48, 24))

        # Right login form panel
        right = ctk.CTkFrame(card, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew", padx=40, pady=36)
        right.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            right,
            text="Welcome back",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=24, weight="bold"),
            text_color=Theme.TEXT,
            anchor="w",
        ).grid(row=0, column=0, sticky="w", pady=(8, 4))

        ctk.CTkLabel(
            right,
            text="Sign in with your pharmacy account credentials.",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=13),
            text_color=Theme.TEXT_MUTED,
            anchor="w",
        ).grid(row=1, column=0, sticky="w", pady=(0, 22))

        ctk.CTkLabel(
            right,
            text="Username",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"),
            text_color=Theme.TEXT,
            anchor="w",
        ).grid(row=2, column=0, sticky="w", pady=(0, 4))

        self.username_entry = ctk.CTkEntry(
            right,
            height=40,
            placeholder_text="Enter username (e.g. admin or sales)",
            border_color=Theme.BORDER,
            fg_color=Theme.SURFACE_ALT,
        )
        self.username_entry.grid(row=3, column=0, sticky="ew", pady=(0, 14))

        ctk.CTkLabel(
            right,
            text="Password",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"),
            text_color=Theme.TEXT,
            anchor="w",
        ).grid(row=4, column=0, sticky="w", pady=(0, 4))

        pw_row = ctk.CTkFrame(right, fg_color="transparent")
        pw_row.grid(row=5, column=0, sticky="ew", pady=(0, 8))
        pw_row.grid_columnconfigure(0, weight=1)

        self.password_entry = ctk.CTkEntry(
            pw_row,
            height=40,
            show="•",
            placeholder_text="Enter password",
            border_color=Theme.BORDER,
            fg_color=Theme.SURFACE_ALT,
        )
        self.password_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self._show_pw = False
        self.toggle_pw_btn = ctk.CTkButton(
            pw_row,
            text="Show",
            width=64,
            height=40,
            fg_color="#E2E8F0",
            hover_color="#CBD5E1",
            text_color=Theme.TEXT,
            command=self._toggle_password,
        )
        self.toggle_pw_btn.grid(row=0, column=1)

        self.error_lbl = ctk.CTkLabel(
            right,
            text="",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12),
            text_color=Theme.DANGER,
            anchor="w",
            wraplength=360,
        )
        self.error_lbl.grid(row=6, column=0, sticky="w", pady=(4, 10))

        self.login_btn = ctk.CTkButton(
            right,
            text="Sign In",
            height=42,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=14, weight="bold"),
            command=self._handle_login,
        )
        self.login_btn.grid(row=7, column=0, sticky="ew", pady=(0, 18))

        # Demo credentials box
        demo_box = ctk.CTkFrame(
            right,
            fg_color=Theme.SURFACE_ALT,
            corner_radius=10,
            border_width=1,
            border_color=Theme.BORDER,
        )
        demo_box.grid(row=8, column=0, sticky="ew")
        demo_box.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkLabel(
            demo_box,
            text="Demo Accounts (Click to quick-fill)",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=11, weight="bold"),
            text_color=Theme.TEXT_MUTED,
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(8, 4))

        ctk.CTkButton(
            demo_box,
            text="Admin: admin / admin123",
            height=30,
            fg_color=Theme.SECONDARY_SOFT,
            hover_color="#DBEAFE",
            text_color=Theme.SECONDARY,
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=11, weight="bold"),
            command=lambda: self._fill_demo("admin", "admin123"),
        ).grid(row=1, column=0, sticky="ew", padx=(12, 6), pady=(0, 10))

        ctk.CTkButton(
            demo_box,
            text="Sales: sales / sales123",
            height=30,
            fg_color=Theme.PRIMARY_SOFT,
            hover_color="#D1FAE5",
            text_color=Theme.PRIMARY_HOVER,
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=11, weight="bold"),
            command=lambda: self._fill_demo("sales", "sales123"),
        ).grid(row=1, column=1, sticky="ew", padx=(6, 12), pady=(0, 10))

        self.username_entry.bind("<Return>", lambda _e: self.password_entry.focus())
        self.password_entry.bind("<Return>", lambda _e: self._handle_login())
        self.after(100, self.username_entry.focus)

    def _toggle_password(self) -> None:
        self._show_pw = not self._show_pw
        self.password_entry.configure(show="" if self._show_pw else "•")
        self.toggle_pw_btn.configure(text="Hide" if self._show_pw else "Show")

    def _fill_demo(self, username: str, password: str) -> None:
        self.username_entry.delete(0, "end")
        self.username_entry.insert(0, username)
        self.password_entry.delete(0, "end")
        self.password_entry.insert(0, password)
        self.error_lbl.configure(text="")

    def _handle_login(self) -> None:
        username = self.username_entry.get()
        password = self.password_entry.get()
        try:
            session = self.services.auth.login(username, password)
        except AuthenticationError as exc:
            self.error_lbl.configure(text=str(exc))
            return
        except Exception as exc:
            self.error_lbl.configure(text=f"Unexpected login error: {exc}")
            return

        self.error_lbl.configure(text="")
        self.on_login_success(session)
