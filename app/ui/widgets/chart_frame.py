"""Matplotlib chart container widget for CustomTkinter."""

from __future__ import annotations

from typing import Any, Sequence

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from app.ui.theme import Theme


class ChartFrame(ctk.CTkFrame):
    """Embeds a crisp Matplotlib chart inside a rounded CustomTkinter card."""

    def __init__(self, master: Any, title: str = "", height: int = 280) -> None:
        super().__init__(
            master,
            fg_color=Theme.SURFACE,
            corner_radius=12,
            border_width=1,
            border_color=Theme.BORDER,
            height=height,
        )
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.header_lbl = ctk.CTkLabel(
            self,
            text=title,
            font=ctk.CTkFont(family=Theme.FONT_FAMILY, size=14, weight="bold"),
            text_color=Theme.TEXT,
            anchor="w",
        )
        self.header_lbl.grid(row=0, column=0, sticky="w", padx=16, pady=(12, 4))

        self._canvas_widget: Any = None
        self._canvas: FigureCanvasTkAgg | None = None

    def render_chart(
        self,
        kind: str,
        labels: Sequence[str],
        values: Sequence[float],
        title: str = "",
        ylabel: str = "",
        color: str = Theme.PRIMARY,
    ) -> None:
        """Render a bar, barh, or line chart cleanly."""
        if title:
            self.header_lbl.configure(text=title)

        if self._canvas_widget is not None:
            self._canvas_widget.destroy()
            self._canvas_widget = None
            self._canvas = None

        fig = Figure(figsize=(5.5, 2.7), dpi=100, facecolor=Theme.SURFACE)
        ax = fig.add_subplot(111)
        ax.set_facecolor(Theme.SURFACE)

        clean_labels = list(labels) if labels else ["No Data"]
        clean_values = list(values) if values else [0]

        if kind == "line":
            x = list(range(len(clean_labels)))
            ax.plot(x, clean_values, color=color, linewidth=2.4, marker="o", markersize=4.5)
            ax.fill_between(x, clean_values, color=color, alpha=0.12)
            ax.set_xticks(x)
            step = max(1, len(clean_labels) // 7)
            shown_labels = [lbl if idx % step == 0 or idx == len(clean_labels) - 1 else "" for idx, lbl in enumerate(clean_labels)]
            ax.set_xticklabels(shown_labels, fontsize=8, color=Theme.TEXT_MUTED)
        elif kind == "barh":
            y = list(range(len(clean_labels)))
            ax.barh(y, clean_values, color=color, height=0.6, alpha=0.9)
            ax.set_yticks(y)
            ax.set_yticklabels(clean_labels, fontsize=8, color=Theme.TEXT)
            ax.invert_yaxis()
        else:
            x = list(range(len(clean_labels)))
            ax.bar(x, clean_values, color=color, width=0.58, alpha=0.9)
            ax.set_xticks(x)
            ax.set_xticklabels(clean_labels, fontsize=8, rotation=20 if len(clean_labels) > 6 else 0, ha="right" if len(clean_labels) > 6 else "center", color=Theme.TEXT_MUTED)

        if ylabel and kind != "barh":
            ax.set_ylabel(ylabel, fontsize=8, color=Theme.TEXT_MUTED)
        elif ylabel and kind == "barh":
            ax.set_xlabel(ylabel, fontsize=8, color=Theme.TEXT_MUTED)

        ax.tick_params(axis="both", labelsize=8, colors=Theme.TEXT_MUTED)
        ax.grid(axis="x" if kind == "barh" else "y", linestyle="--", alpha=0.35, color="#CBD5E1")
        for spine in ("top", "right"):
            ax.spines[spine].set_visible(False)
        ax.spines["left"].set_color("#CBD5E1")
        ax.spines["bottom"].set_color("#CBD5E1")
        fig.tight_layout(pad=1.2)

        self._canvas = FigureCanvasTkAgg(fig, master=self)
        self._canvas.draw()
        self._canvas_widget = self._canvas.get_tk_widget()
        self._canvas_widget.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
