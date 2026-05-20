from __future__ import annotations
import matplotlib
matplotlib.use("TkAgg")
import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import customtkinter as ctk

_COLORS = {
    "input":         "#4a9eff",
    "output":        "#4ecf74",
    "cache_read":    "#f0a030",
    "cache_created": "#b06aff",
    "bg":            "#1e1e1e",
    "fg":            "#cccccc",
    "grid":          "#333333",
}


def fmt_tokens(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def _style(ax, fig):
    fig.patch.set_facecolor(_COLORS["bg"])
    ax.set_facecolor(_COLORS["bg"])
    ax.tick_params(colors=_COLORS["fg"], labelsize=8)
    for spine in ax.spines.values():
        spine.set_color(_COLORS["grid"])
    ax.xaxis.label.set_color(_COLORS["fg"])
    ax.yaxis.label.set_color(_COLORS["fg"])
    ax.title.set_color(_COLORS["fg"])
    ax.yaxis.grid(True, color=_COLORS["grid"], linestyle="--", alpha=0.5)
    ax.set_axisbelow(True)


class BarChart(ctk.CTkFrame):
    def __init__(self, parent, title: str = "", **kwargs):
        super().__init__(parent, fg_color="transparent", **kwargs)
        self._title = title
        self.fig = Figure(figsize=(5, 3), dpi=90)
        self.ax = self.fig.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.fig, master=self)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

    def update(
        self,
        labels: list[str],
        input_vals: list[int],
        output_vals: list[int],
        cache_read_vals: list[int],
        cache_created_vals: list[int],
    ):
        self.ax.clear()
        _style(self.ax, self.fig)
        if not labels:
            self.canvas.draw()
            return
        import numpy as np
        x = np.arange(len(labels))
        w = 0.2
        self.ax.bar(x - 1.5 * w, input_vals,        w, label="Input",        color=_COLORS["input"])
        self.ax.bar(x - 0.5 * w, output_vals,       w, label="Output",       color=_COLORS["output"])
        self.ax.bar(x + 0.5 * w, cache_read_vals,   w, label="Cache Read",   color=_COLORS["cache_read"])
        self.ax.bar(x + 1.5 * w, cache_created_vals, w, label="Cache Created", color=_COLORS["cache_created"])
        self.ax.set_xticks(x)
        self.ax.set_xticklabels(labels, rotation=30, ha="right", fontsize=7)
        self.ax.set_title(self._title, fontsize=9)
        self.ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: fmt_tokens(int(v))))
        self.ax.legend(fontsize=7, facecolor=_COLORS["bg"], labelcolor=_COLORS["fg"])
        self.fig.tight_layout()
        self.canvas.draw()


class LineChart(ctk.CTkFrame):
    def __init__(self, parent, title: str = "", **kwargs):
        super().__init__(parent, fg_color="transparent", **kwargs)
        self._title = title
        self.fig = Figure(figsize=(5, 3), dpi=90)
        self.ax = self.fig.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.fig, master=self)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

    def update(
        self,
        x_labels: list[str],
        input_vals: list[int],
        output_vals: list[int],
        cache_read_vals: list[int],
        cache_created_vals: list[int],
    ):
        self.ax.clear()
        _style(self.ax, self.fig)
        if not x_labels:
            self.canvas.draw()
            return
        x = list(range(len(x_labels)))
        self.ax.plot(x, input_vals,        marker="o", markersize=3, label="Input",        color=_COLORS["input"])
        self.ax.plot(x, output_vals,       marker="o", markersize=3, label="Output",       color=_COLORS["output"])
        self.ax.plot(x, cache_read_vals,   marker="o", markersize=3, label="Cache Read",   color=_COLORS["cache_read"])
        self.ax.plot(x, cache_created_vals, marker="o", markersize=3, label="Cache Created", color=_COLORS["cache_created"])
        self.ax.set_xticks(x)
        self.ax.set_xticklabels(x_labels, rotation=30, ha="right", fontsize=7)
        self.ax.set_title(self._title, fontsize=9)
        self.ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: fmt_tokens(int(v))))
        self.ax.legend(fontsize=7, facecolor=_COLORS["bg"], labelcolor=_COLORS["fg"])
        self.fig.tight_layout()
        self.canvas.draw()
