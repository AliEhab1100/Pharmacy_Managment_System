"""Reusable styled Treeview table widget with sorting, tags, and row lookup."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Sequence

import customtkinter as ctk

from app.ui.theme import Theme


class DataTable(ctk.CTkFrame):
    """Modern wrapper around ttk.Treeview with scrollbars, striping, and sorting."""

    def __init__(
        self,
        master: Any,
        columns: Sequence[tuple[str, str, int, str]],
        on_select: Callable[[dict[str, Any] | None], None] | None = None,
        on_double_click: Callable[[dict[str, Any]], None] | None = None,
        height: int = 12,
    ) -> None:
        """Initialize DataTable.

        columns: sequence of `(key, heading, width, anchor)` tuples.
        """
        super().__init__(
            master,
            fg_color=Theme.SURFACE,
            corner_radius=12,
            border_width=1,
            border_color=Theme.BORDER,
        )
        self._columns = list(columns)
        self._on_select = on_select
        self._on_double_click = on_double_click
        self._row_map: dict[str, dict[str, Any]] = {}
        self._sort_state: dict[str, bool] = {}

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        col_ids = [c[0] for c in self._columns]
        self.tree = ttk.Treeview(
            self,
            columns=col_ids,
            show="headings",
            style="Pharma.Treeview",
            selectmode="browse",
            height=height,
        )

        for key, heading, width, anchor in self._columns:
            self.tree.heading(
                key,
                text=heading,
                anchor=anchor,
                command=lambda k=key: self._sort_by_column(k),
            )
            self.tree.column(key, width=width, minwidth=max(50, width // 2), anchor=anchor, stretch=True)

        # Row status styling tags
        self.tree.tag_configure("odd", background="#FFFFFF")
        self.tree.tag_configure("even", background="#F8FAFC")
        self.tree.tag_configure("danger", background="#FEE2E2", foreground="#991B1B")
        self.tree.tag_configure("warning", background="#FEF3C7", foreground="#92400E")
        self.tree.tag_configure("success", background="#ECFDF5", foreground="#065F46")
        self.tree.tag_configure("muted", background="#F1F5F9", foreground="#64748B")

        vsb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.tree.grid(row=0, column=0, sticky="nsew", padx=(6, 0), pady=(6, 0))
        vsb.grid(row=0, column=1, sticky="ns", padx=(0, 4), pady=(6, 0))
        hsb.grid(row=1, column=0, sticky="ew", padx=(6, 0), pady=(0, 4))

        self.tree.bind("<<TreeviewSelect>>", self._handle_select)
        self.tree.bind("<Double-1>", self._handle_double_click)

    def set_rows(
        self,
        rows: Sequence[dict[str, Any]],
        tag_fn: Callable[[dict[str, Any], int], str] | None = None,
        formatter: Callable[[str, Any, dict[str, Any]], str] | None = None,
    ) -> None:
        """Populate table rows cleanly."""
        for item in self.tree.get_children():
            self.tree.delete(item)
        self._row_map.clear()

        for idx, row in enumerate(rows):
            values = []
            for key, _, _, _ in self._columns:
                raw = row.get(key, "")
                if formatter is not None:
                    values.append(formatter(key, raw, row))
                elif isinstance(raw, float):
                    values.append(f"{raw:,.2f}")
                elif raw is None:
                    values.append("-")
                else:
                    values.append(str(raw))

            tag = tag_fn(row, idx) if tag_fn else ("even" if idx % 2 else "odd")
            iid = self.tree.insert("", tk.END, values=values, tags=(tag,))
            self._row_map[iid] = dict(row)

    def get_selected(self) -> dict[str, Any] | None:
        """Return currently selected row dict or None."""
        sel = self.tree.selection()
        if not sel:
            return None
        return self._row_map.get(sel[0])

    def _handle_select(self, _event: tk.Event) -> None:
        if self._on_select:
            self._on_select(self.get_selected())

    def _handle_double_click(self, _event: tk.Event) -> None:
        if self._on_double_click:
            row = self.get_selected()
            if row is not None:
                self._on_double_click(row)

    def _sort_by_column(self, key: str) -> None:
        desc = not self._sort_state.get(key, False)
        self._sort_state[key] = desc

        def sort_key(iid: str) -> tuple[int, Any]:
            row = self._row_map.get(iid, {})
            val = row.get(key)
            if val is None:
                return (0, "")
            if isinstance(val, (int, float)):
                return (1, val)
            return (1, str(val).lower())

        items = list(self.tree.get_children(""))
        items.sort(key=sort_key, reverse=desc)
        for index, iid in enumerate(items):
            self.tree.move(iid, "", index)
