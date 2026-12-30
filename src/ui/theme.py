"""Desktop UI theme helpers for the fallback Tkinter workstation."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

PALETTE = {
    "bg": "#f3f6fb",
    "surface": "#ffffff",
    "surface_alt": "#eef4ff",
    "primary": "#0f4fb8",
    "primary_hover": "#0b3d91",
    "accent": "#0891b2",
    "success": "#16a34a",
    "danger": "#dc2626",
    "text": "#151c24",
    "muted": "#525c69",
    "border": "#d8e0eb",
}


def _normalize_font_val(font_val) -> str:
    """Normalize Tkinter font specs across platform formats without raising errors."""
    if isinstance(font_val, (tuple, list)):
        return " ".join(str(x) for x in font_val)
    return str(font_val or "")


def _bind_button_hover(widget: tk.Widget, normal_bg: str, hover_bg: str) -> None:
    """Bind subtle enter/leave hover background transitions to a classic tk.Button."""
    try:
        widget.bind("<Enter>", lambda _e: widget.configure(bg=hover_bg))
        widget.bind("<Leave>", lambda _e: widget.configure(bg=normal_bg))
    except Exception:
        pass


def polish_desktop_tree(tree: ttk.Treeview) -> None:
    """Configure alternating row tags and readable row height on a Treeview widget."""
    try:
        tree.tag_configure("odd", background="#ffffff")
        tree.tag_configure("even", background="#f8fafd")
        tree.tag_configure("hot", foreground="#b91c1c")
        tree.tag_configure("warm", foreground="#0369a1")
        tree.tag_configure("cold", foreground="#475569")
    except Exception:
        pass


def setup_desktop_theme(root: tk.Tk | tk.Toplevel) -> dict[str, str]:
    """Apply clean corporate Royal-Blue ttk styling to the fallback Tkinter window."""
    try:
        root.configure(bg=PALETTE["bg"])
    except Exception:
        pass

    style = ttk.Style(root)
    try:
        available = style.theme_names()
        for preferred in ("clam", "vista", "alt", "default"):
            if preferred in available:
                style.theme_use(preferred)
                break
    except Exception:
        pass

    style.configure(".", font=("Segoe UI", 10), background=PALETTE["bg"], foreground=PALETTE["text"])
    style.configure("TFrame", background=PALETTE["bg"])
    style.configure("Card.TFrame", background=PALETTE["surface"], relief="flat")
    style.configure("TLabel", background=PALETTE["bg"], foreground=PALETTE["text"])
    style.configure("Header.TLabel", font=("Segoe UI", 13, "bold"), foreground=PALETTE["primary"])
    style.configure("Muted.TLabel", font=("Segoe UI", 9), foreground=PALETTE["muted"])
    style.configure(
        "TNotebook",
        background=PALETTE["bg"],
        borderwidth=0,
    )
    style.configure(
        "TNotebook.Tab",
        padding=(12, 6),
        font=("Segoe UI", 9, "bold"),
        background="#e2e8f0",
        foreground=PALETTE["text"],
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", PALETTE["primary"])],
        foreground=[("selected", "#ffffff")],
    )
    style.configure(
        "Treeview",
        background="#ffffff",
        fieldbackground="#ffffff",
        foreground=PALETTE["text"],
        rowheight=26,
        borderwidth=1,
    )
    style.configure(
        "Treeview.Heading",
        background="#eaf1fb",
        foreground=PALETTE["primary"],
        font=("Segoe UI", 9, "bold"),
    )
    style.map(
        "Treeview",
        background=[("selected", PALETTE["primary"])],
        foreground=[("selected", "#ffffff")],
    )
    style.configure("Accent.TButton", font=("Segoe UI", 9, "bold"))
    return dict(PALETTE)
