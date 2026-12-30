"""Lightweight hover tooltip helper for Tkinter controls."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk


class ToolTip:
    """Display an unobtrusive tooltip popup when hovering over a widget."""

    def __init__(self, widget: tk.Widget, text: str, delay_ms: int = 350):
        self.widget = widget
        self.text = text
        self.delay_ms = delay_ms
        self._after_id: str | None = None
        self._tip_win: tk.Toplevel | None = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _event=None) -> None:
        self._cancel()
        self._after_id = self.widget.after(self.delay_ms, self._show)

    def _cancel(self) -> None:
        if self._after_id is not None:
            try:
                self.widget.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def _show(self) -> None:
        if self._tip_win or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + 14
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
            win = tk.Toplevel(self.widget)
            win.wm_overrideredirect(True)
            win.wm_geometry(f"+{x}+{y}")
            lbl = tk.Label(
                win,
                text=self.text,
                justify="left",
                background="#14263e",
                foreground="#ffffff",
                relief="solid",
                borderwidth=1,
                padx=8,
                pady=5,
                wraplength=320,
                font=("Segoe UI", 9),
            )
            lbl.pack()
            self._tip_win = win
        except Exception:
            self._tip_win = None

    def _hide(self, _event=None) -> None:
        self._cancel()
        if self._tip_win is not None:
            try:
                self._tip_win.destroy()
            except Exception:
                pass
            self._tip_win = None


def add_tooltip(widget: tk.Widget, text: str) -> ToolTip:
    """Attach a ToolTip instance cleanly to any Tkinter widget."""
    return ToolTip(widget, text)


def info_button(parent: tk.Widget, text: str, **grid_or_pack_kw) -> ttk.Label:
    """Create a compact help badge `[?]` with an attached tooltip."""
    badge = ttk.Label(parent, text="[?]", foreground="#0f4fb8", cursor="question_arrow")
    add_tooltip(badge, text)
    if grid_or_pack_kw:
        badge.pack(**grid_or_pack_kw)
    return badge
