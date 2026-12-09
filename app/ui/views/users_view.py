"""User management, roles, password reset, and user activity view (Admin only)."""

from __future__ import annotations

from typing import Any

import customtkinter as ctk

from app.auth.permissions import Permission, require_permission
from app.services.container import ServiceContainer
from app.ui.theme import Theme
from app.ui.widgets.data_table import DataTable
from app.ui.widgets.dialogs import ModalDialog, ask_confirm, show_error, show_info


class UserFormDialog(ModalDialog):
    """Modal dialog for creating or editing a user."""

    def __init__(
        self,
        master: Any,
        services: ServiceContainer,
        roles: list[dict[str, Any]],
        user_row: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            master,
            title="Edit User" if user_row else "Create User",
            width=480,
            height=460 if not user_row else 400,
        )
        self.services = services
        self.user_row = user_row
        self._role_map = {r["role_name"]: r["role_id"] for r in roles}

        form = ctk.CTkFrame(
            self,
            fg_color=Theme.SURFACE,
            corner_radius=12,
            border_width=1,
            border_color=Theme.BORDER,
        )
        form.pack(fill="both", expand=True, padx=16, pady=16)
        form.grid_columnconfigure(1, weight=1)

        r = 0
        ctk.CTkLabel(form, text="Username *", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold")).grid(row=r, column=0, sticky="w", padx=14, pady=9)
        self.username_entry = ctk.CTkEntry(form, height=34)
        self.username_entry.grid(row=r, column=1, sticky="ew", padx=14, pady=9)
        if user_row:
            self.username_entry.insert(0, user_row["username"])
            self.username_entry.configure(state="disabled")
        r += 1

        ctk.CTkLabel(form, text="Full Name *", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold")).grid(row=r, column=0, sticky="w", padx=14, pady=9)
        self.name_entry = ctk.CTkEntry(form, height=34)
        self.name_entry.grid(row=r, column=1, sticky="ew", padx=14, pady=9)
        if user_row:
            self.name_entry.insert(0, user_row["full_name"])
        r += 1

        ctk.CTkLabel(form, text="Email", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold")).grid(row=r, column=0, sticky="w", padx=14, pady=9)
        self.email_entry = ctk.CTkEntry(form, height=34)
        self.email_entry.grid(row=r, column=1, sticky="ew", padx=14, pady=9)
        if user_row and user_row.get("email"):
            self.email_entry.insert(0, user_row["email"])
        r += 1

        self.pw_entry: ctk.CTkEntry | None = None
        if not user_row:
            ctk.CTkLabel(form, text="Password *", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold")).grid(row=r, column=0, sticky="w", padx=14, pady=9)
            self.pw_entry = ctk.CTkEntry(form, height=34, show="•", placeholder_text="Min 6 characters")
            self.pw_entry.grid(row=r, column=1, sticky="ew", padx=14, pady=9)
            r += 1

        ctk.CTkLabel(form, text="Role *", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold")).grid(row=r, column=0, sticky="w", padx=14, pady=9)
        role_names = list(self._role_map.keys())
        self.role_combo = ctk.CTkComboBox(form, values=role_names, height=34, state="readonly")
        self.role_combo.grid(row=r, column=1, sticky="ew", padx=14, pady=9)
        if user_row and user_row.get("role_name") in role_names:
            self.role_combo.set(user_row["role_name"])
        elif role_names:
            self.role_combo.set(role_names[-1])
        r += 1

        ctk.CTkLabel(form, text="Account Status", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold")).grid(row=r, column=0, sticky="w", padx=14, pady=9)
        self.active_switch = ctk.CTkSwitch(form, text="Active")
        self.active_switch.grid(row=r, column=1, sticky="w", padx=14, pady=9)
        if not user_row or user_row["is_active"]:
            self.active_switch.select()

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=(0, 14))
        ctk.CTkButton(btns, text="Cancel", width=95, fg_color="#E2E8F0", hover_color="#CBD5E1", text_color=Theme.TEXT, command=self.destroy).pack(side="right", padx=(8, 0))
        ctk.CTkButton(btns, text="Save User", width=130, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=13, weight="bold"), command=self._save).pack(side="right")

    def _save(self) -> None:
        current = self.services.auth.current_user
        payload: dict[str, Any] = {
            "full_name": self.name_entry.get(),
            "email": self.email_entry.get(),
            "role_id": self._role_map.get(self.role_combo.get()),
            "is_active": bool(self.active_switch.get()),
        }
        try:
            if self.user_row:
                self.services.users.update_user(current, int(self.user_row["user_id"]), payload)
            else:
                payload["username"] = self.username_entry.get()
                payload["password"] = self.pw_entry.get() if self.pw_entry else ""
                self.services.users.create_user(current, payload)
        except Exception as exc:
            show_error("User Error", str(exc))
            return
        self.services.notify_change()
        self.destroy()


class ResetPasswordDialog(ModalDialog):
    """Modal dialog for Admin password reset."""

    def __init__(self, master: Any, services: ServiceContainer, user_row: dict[str, Any]) -> None:
        super().__init__(master, title=f"Reset Password — {user_row['username']}", width=420, height=230)
        self.services = services
        self.user_row = user_row

        card = ctk.CTkFrame(self, fg_color=Theme.SURFACE, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        card.pack(fill="both", expand=True, padx=16, pady=16)
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(card, text=f"Enter new password for '{user_row['username']}':", font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold")).pack(anchor="w", padx=14, pady=(14, 6))
        self.pw_entry = ctk.CTkEntry(card, height=36, show="•", placeholder_text="Minimum 6 characters")
        self.pw_entry.pack(fill="x", padx=14, pady=(0, 12))

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=(0, 14))
        ctk.CTkButton(btns, text="Cancel", width=95, fg_color="#E2E8F0", hover_color="#CBD5E1", text_color=Theme.TEXT, command=self.destroy).pack(side="right", padx=(8, 0))
        ctk.CTkButton(btns, text="Reset Password", width=140, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, command=self._submit).pack(side="right")

    def _submit(self) -> None:
        try:
            self.services.users.reset_password(
                self.services.auth.current_user, int(self.user_row["user_id"]), self.pw_entry.get()
            )
        except Exception as exc:
            show_error("Password Reset Error", str(exc))
            return
        show_info("Password Updated", f"Password reset successfully for '{self.user_row['username']}'.")
        self.services.notify_change()
        self.destroy()


class UserActivityDialog(ModalDialog):
    """Displays recent activity logs for a selected user."""

    def __init__(self, master: Any, services: ServiceContainer, user_row: dict[str, Any]) -> None:
        super().__init__(master, title=f"User Activity — {user_row['username']}", width=700, height=440)
        rows = services.users.get_user_activity(services.auth.current_user, int(user_row["user_id"]))
        tbl = DataTable(
            self,
            columns=[
                ("log_id", "ID", 55, "center"),
                ("action", "Action", 145, "w"),
                ("description", "Description", 340, "w"),
                ("created_at", "Date & Time", 135, "center"),
            ],
        )
        tbl.pack(fill="both", expand=True, padx=16, pady=16)
        tbl.set_rows(rows)


class UsersView(ctk.CTkFrame):
    """Admin-only user and role management view."""

    def __init__(self, master: Any, services: ServiceContainer) -> None:
        super().__init__(master, fg_color=Theme.BG)
        self.services = services
        require_permission(services.auth.current_user, Permission.MANAGE_USERS)

        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        bar = ctk.CTkFrame(self, fg_color=Theme.SURFACE, corner_radius=12, border_width=1, border_color=Theme.BORDER)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.search_entry = ctk.CTkEntry(bar, width=260, height=34, placeholder_text="Search username, full name, role...")
        self.search_entry.pack(side="left", padx=10, pady=10)
        self.search_entry.bind("<KeyRelease>", lambda _e: self.refresh())

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        ctk.CTkButton(btns, text="+ Create User", height=34, fg_color=Theme.PRIMARY, hover_color=Theme.PRIMARY_HOVER, font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"), command=self._create_user).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="Edit / Assign Role", height=34, fg_color=Theme.SURFACE, hover_color="#E2E8F0", text_color=Theme.TEXT, border_width=1, border_color=Theme.BORDER, command=self._edit_user).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="Activate / Deactivate", height=34, fg_color=Theme.WARNING_SOFT, hover_color="#FDE68A", text_color="#92400E", command=self._toggle_active).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="Reset Password", height=34, fg_color=Theme.SECONDARY_SOFT, hover_color="#DBEAFE", text_color=Theme.SECONDARY, command=self._reset_pw).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="View Activity", height=34, fg_color=Theme.SECONDARY, hover_color=Theme.SECONDARY_HOVER, command=self._view_activity).pack(side="left")

        self.table = DataTable(
            self,
            columns=[
                ("user_id", "ID", 50, "center"),
                ("username", "Username", 125, "w"),
                ("full_name", "Full Name", 170, "w"),
                ("email", "Email", 190, "w"),
                ("role_name", "Role", 90, "center"),
                ("is_active", "Status", 90, "center"),
                ("created_at", "Created", 140, "center"),
            ],
            on_double_click=lambda _r: self._edit_user(),
        )
        self.table.grid(row=2, column=0, sticky="nsew")
        self._roles: list[dict[str, Any]] = []
        self.refresh()

    def refresh(self) -> None:
        user = self.services.auth.current_user
        if not user:
            return
        self._roles = self.services.users.list_roles(user)
        rows = self.services.users.list_users(user, search=self.search_entry.get())
        self.table.set_rows(
            rows,
            tag_fn=lambda r, idx: "muted" if not r["is_active"] else ("even" if idx % 2 else "odd"),
            formatter=lambda col, val, _r: (
                ("Active" if val else "Inactive") if col == "is_active" else str(val or "-")
            ),
        )

    def _selected(self) -> dict[str, Any] | None:
        sel = self.table.get_selected()
        if not sel:
            show_info("Select User", "Please select a user account first.")
            return None
        return sel

    def _create_user(self) -> None:
        UserFormDialog(self, self.services, self._roles, user_row=None)

    def _edit_user(self) -> None:
        sel = self._selected()
        if sel:
            UserFormDialog(self, self.services, self._roles, user_row=sel)

    def _toggle_active(self) -> None:
        sel = self._selected()
        if not sel:
            return
        target = not bool(sel["is_active"])
        verb = "Activate" if target else "Deactivate"
        if not ask_confirm(f"{verb} User", f"{verb} user '{sel['username']}'?"):
            return
        try:
            self.services.users.set_user_active(
                self.services.auth.current_user, int(sel["user_id"]), target
            )
            self.services.notify_change()
        except Exception as exc:
            show_error("Action Blocked", str(exc))

    def _reset_pw(self) -> None:
        sel = self._selected()
        if sel:
            ResetPasswordDialog(self, self.services, sel)

    def _view_activity(self) -> None:
        sel = self._selected()
        if sel:
            UserActivityDialog(self, self.services, sel)
