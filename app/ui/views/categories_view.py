"""Medicine category management view (Admin only)."""

from __future__ import annotations

from typing import Any

import customtkinter as ctk

from app.auth.permissions import Permission, require_permission
from app.services.container import ServiceContainer
from app.ui.theme import Theme
from app.ui.widgets.data_table import DataTable
from app.ui.widgets.dialogs import ModalDialog, ask_confirm, show_error, show_info


class CategoryFormDialog(ModalDialog):
    """Modal dialog for adding or editing a category."""

    def __init__(
        self, master: Any, services: ServiceContainer, category: dict[str, Any] | None = None
    ) -> None:
        super().__init__(
            master,
            title="Edit Category" if category else "Add Category",
            width=440,
            height=300,
        )
        self.services = services
        self.category = category

        form = ctk.CTkFrame(
            self,
            fg_color=Theme.SURFACE,
            corner_radius=12,
            border_width=1,
            border_color=Theme.BORDER,
        )
        form.pack(fill="both", expand=True, padx=16, pady=16)
        form.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            form,
            text="Category Name *",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=14, pady=12)
        self.name_entry = ctk.CTkEntry(
            form, height=34, fg_color=Theme.SURFACE_ALT, border_color=Theme.BORDER
        )
        self.name_entry.grid(row=0, column=1, sticky="ew", padx=14, pady=12)
        if category:
            self.name_entry.insert(0, category["category_name"])

        ctk.CTkLabel(
            form,
            text="Description",
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"),
        ).grid(row=1, column=0, sticky="nw", padx=14, pady=10)
        self.desc_box = ctk.CTkTextbox(
            form,
            height=80,
            fg_color=Theme.SURFACE_ALT,
            border_width=1,
            border_color=Theme.BORDER,
        )
        self.desc_box.grid(row=1, column=1, sticky="ew", padx=14, pady=10)
        if category and category.get("description"):
            self.desc_box.insert("1.0", category["description"])

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=(0, 14))
        ctk.CTkButton(
            btns,
            text="Cancel",
            width=95,
            fg_color="#E2E8F0",
            hover_color="#CBD5E1",
            text_color=Theme.TEXT,
            command=self.destroy,
        ).pack(side="right", padx=(8, 0))
        ctk.CTkButton(
            btns,
            text="Save Category",
            width=130,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=13, weight="bold"),
            command=self._save,
        ).pack(side="right")

    def _save(self) -> None:
        user = self.services.auth.current_user
        name = self.name_entry.get()
        desc = self.desc_box.get("1.0", "end").strip()
        try:
            if self.category:
                self.services.categories.update_category(
                    user, int(self.category["category_id"]), name, desc
                )
            else:
                self.services.categories.create_category(user, name, desc)
        except Exception as exc:
            show_error("Category Error", str(exc))
            return
        self.services.notify_change()
        self.destroy()


class CategoriesView(ctk.CTkFrame):
    """Admin-only medicine categories management view."""

    def __init__(self, master: Any, services: ServiceContainer) -> None:
        super().__init__(master, fg_color=Theme.BG)
        self.services = services
        require_permission(services.auth.current_user, Permission.MANAGE_CATEGORIES)

        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        bar = ctk.CTkFrame(
            self,
            fg_color=Theme.SURFACE,
            corner_radius=12,
            border_width=1,
            border_color=Theme.BORDER,
        )
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.search_entry = ctk.CTkEntry(
            bar, width=260, height=34, placeholder_text="Search categories..."
        )
        self.search_entry.pack(side="left", padx=10, pady=10)
        self.search_entry.bind("<KeyRelease>", lambda _e: self.refresh())

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        ctk.CTkButton(
            btns,
            text="+ Add Category",
            height=34,
            fg_color=Theme.PRIMARY,
            hover_color=Theme.PRIMARY_HOVER,
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=12, weight="bold"),
            command=lambda: CategoryFormDialog(self, self.services),
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            btns,
            text="Edit Selected",
            height=34,
            fg_color=Theme.SURFACE,
            hover_color="#E2E8F0",
            text_color=Theme.TEXT,
            border_width=1,
            border_color=Theme.BORDER,
            command=self._edit,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            btns,
            text="Delete Unused",
            height=34,
            fg_color=Theme.DANGER_SOFT,
            hover_color="#FECACA",
            text_color=Theme.DANGER,
            command=self._delete,
        ).pack(side="left")

        self.table = DataTable(
            self,
            columns=[
                ("category_id", "ID", 55, "center"),
                ("category_name", "Category Name", 200, "w"),
                ("medicine_count", "Medicines Count", 120, "center"),
                ("description", "Description", 420, "w"),
                ("created_at", "Created At", 145, "center"),
            ],
            on_double_click=lambda _r: self._edit(),
        )
        self.table.grid(row=2, column=0, sticky="nsew")
        self.refresh()

    def refresh(self) -> None:
        user = self.services.auth.current_user
        if not user:
            return
        rows = self.services.categories.list_categories(user, search=self.search_entry.get())
        self.table.set_rows(rows)

    def _edit(self) -> None:
        sel = self.table.get_selected()
        if not sel:
            show_info("Select Category", "Select a category to edit.")
            return
        CategoryFormDialog(self, self.services, sel)

    def _delete(self) -> None:
        sel = self.table.get_selected()
        if not sel:
            show_info("Select Category", "Select a category to delete.")
            return
        if not ask_confirm("Delete Category", f"Delete category '{sel['category_name']}'?"):
            return
        try:
            self.services.categories.delete_category(
                self.services.auth.current_user, int(sel["category_id"])
            )
            self.services.notify_change()
        except Exception as exc:
            show_error("Cannot Delete", str(exc))
