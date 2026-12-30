"""Sector email template editor tab mixin for fallback Tkinter desktop mode."""

from __future__ import annotations

import os
import tempfile
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

from src.core import config as app_config
from src.services.templates import (
    SECTOR_TEMPLATES,
    render_html_template,
    reset_template_default,
    save_template_json,
)


class TemplateTabMixin:
    """Customize sector outreach templates and preview HTML output locally."""

    def _build_template_tab(self, parent: ttk.Frame) -> None:
        top = ttk.Frame(parent, padding=10)
        top.pack(fill="x")
        ttk.Label(top, text="Sector Template:").pack(side="left", padx=(0, 6))
        self._tpl_sector_var = tk.StringVar(value="general")
        cb = ttk.Combobox(
            top,
            textvariable=self._tpl_sector_var,
            values=list(SECTOR_TEMPLATES.keys()),
            state="readonly",
            width=22,
        )
        cb.pack(side="left", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda _e: self._load_template_editor())

        ttk.Button(top, text="Save Template", command=self._save_template_editor).pack(side="left", padx=4)
        ttk.Button(top, text="Reset Default", command=self._reset_template_editor).pack(side="left", padx=4)
        ttk.Button(top, text="Preview in Browser", command=self._preview_template_browser).pack(side="left", padx=4)

        form = ttk.Frame(parent, padding=(10, 0, 10, 10))
        form.pack(fill="both", expand=True)

        ttk.Label(form, text="Header Title:").pack(anchor="w")
        self._tpl_title = ttk.Entry(form)
        self._tpl_title.pack(fill="x", pady=(0, 8))

        ttk.Label(form, text="Intro Paragraph:").pack(anchor="w")
        self._tpl_intro = tk.Text(form, height=4, wrap="word")
        self._tpl_intro.pack(fill="x", pady=(0, 8))

        ttk.Label(form, text="Key Value Bullets (one per line):").pack(anchor="w")
        self._tpl_bullets = tk.Text(form, height=6, wrap="word")
        self._tpl_bullets.pack(fill="both", expand=True, pady=(0, 8))

        ttk.Label(form, text="Closing CTA:").pack(anchor="w")
        self._tpl_closing = tk.Text(form, height=3, wrap="word")
        self._tpl_closing.pack(fill="x")
        self._load_template_editor()

    def _load_template_editor(self) -> None:
        tpl = SECTOR_TEMPLATES.get(self._tpl_sector_var.get(), SECTOR_TEMPLATES["general"])
        self._tpl_title.delete(0, "end")
        self._tpl_title.insert(0, tpl.get("title", ""))
        self._tpl_intro.delete("1.0", "end")
        self._tpl_intro.insert("1.0", tpl.get("intro", ""))
        self._tpl_bullets.delete("1.0", "end")
        self._tpl_bullets.insert("1.0", "\n".join(tpl.get("bullets", [])))
        self._tpl_closing.delete("1.0", "end")
        self._tpl_closing.insert("1.0", tpl.get("closing", ""))

    def _collect_template_dict(self) -> dict:
        return {
            "title": self._tpl_title.get().strip(),
            "intro": self._tpl_intro.get("1.0", "end").strip(),
            "bullets": [ln.strip() for ln in self._tpl_bullets.get("1.0", "end").splitlines() if ln.strip()],
            "closing": self._tpl_closing.get("1.0", "end").strip(),
        }

    def _save_template_editor(self) -> None:
        sec = self._tpl_sector_var.get()
        if save_template_json(sec, self._collect_template_dict()):
            messagebox.showinfo("Templates", f"Saved '{sec}' template cleanly.")
        else:
            messagebox.showerror("Templates", "Could not persist template JSON.")

    def _reset_template_editor(self) -> None:
        reset_template_default(self._tpl_sector_var.get())
        self._load_template_editor()
        messagebox.showinfo("Templates", "Restored default template.")

    def _preview_template_browser(self) -> None:
        html = render_html_template(
            "Acme Studio LLC",
            self._collect_template_dict(),
            profile=app_config.active_profile(),
            mail_format="clean_logo",
        )
        if not html:
            return
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as tmp:
            tmp.write(html)
            tmp_path = tmp.name
        webbrowser.open(f"file://{os.path.abspath(tmp_path)}")
