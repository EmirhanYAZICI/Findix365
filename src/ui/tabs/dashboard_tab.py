"""Dashboard overview tab mixin for the fallback Tkinter UI."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from src.core import config as app_config
from src.ui.theme import polish_desktop_tree


class DashboardTabMixin:
    """Executive KPIs and pipeline summary inside Tkinter desktop mode."""

    def _build_dashboard_tab(self, parent: ttk.Frame) -> None:
        header = ttk.Frame(parent, padding=10)
        header.pack(fill="x")
        ttk.Label(header, text="Findix365 Local ERP & CRM Overview", style="Header.TLabel").pack(side="left")
        ttk.Button(header, text="Open Web Workstation", command=self._open_web_workstation).pack(side="right", padx=4)
        ttk.Button(header, text="Refresh Metrics", command=self._refresh_dashboard).pack(side="right", padx=4)

        kpi_frame = ttk.Frame(parent, padding=(10, 4))
        kpi_frame.pack(fill="x")
        self._dash_kpis: dict[str, tk.StringVar] = {}
        cards = [
            ("total_leads", "Total CRM Leads"),
            ("hot_leads", "Hot Leads (70+)"),
            ("email_ready", "Email Verified"),
            ("sent_today", "Emails Sent Today"),
            ("open_tasks", "Open Tasks"),
        ]
        for idx, (key, title) in enumerate(cards):
            var = tk.StringVar(value="0")
            self._dash_kpis[key] = var
            box = ttk.LabelFrame(kpi_frame, text=title, padding=10)
            box.grid(row=0, column=idx, sticky="nsew", padx=4)
            ttk.Label(box, textvariable=var, font=("Segoe UI", 16, "bold"), foreground="#0f4fb8").pack()
            kpi_frame.columnconfigure(idx, weight=1)

        mid = ttk.Frame(parent, padding=10)
        mid.pack(fill="both", expand=True)
        ttk.Label(mid, text="Pipeline Breakdown by Stage", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 6))

        cols = ("stage", "count", "share")
        self._dash_tree = ttk.Treeview(mid, columns=cols, show="headings", height=9)
        for col, title, width in (("stage", "Stage", 220), ("count", "Lead Count", 120), ("share", "Pipeline Share", 120)):
            self._dash_tree.heading(col, text=title)
            self._dash_tree.column(col, width=width, anchor="w" if col == "stage" else "center")
        self._dash_tree.pack(fill="both", expand=True)
        polish_desktop_tree(self._dash_tree)

        footer = ttk.Label(
            parent,
            text=f"Active Workspace Company: {app_config.ACTIVE_COMPANY} | Config source: local .env",
            style="Muted.TLabel",
            padding=(10, 6),
        )
        footer.pack(anchor="w")
        self._dash_footer = footer
        self._refresh_dashboard()

    def _refresh_dashboard(self) -> None:
        leads = self.db.get_leads()
        total = len(leads)
        hot = sum(1 for item in leads if int(item.get("score") or 0) >= 70)
        emailed = sum(1 for item in leads if (item.get("email") or "").strip())

        if hasattr(self, "_dash_kpis"):
            self._dash_kpis["total_leads"].set(str(total))
            self._dash_kpis["hot_leads"].set(str(hot))
            self._dash_kpis["email_ready"].set(str(emailed))
            self._dash_kpis["sent_today"].set(str(self.db.sent_today_count()))
            self._dash_kpis["open_tasks"].set(str(self.db.open_task_count()))

        if hasattr(self, "_dash_tree"):
            for item in self._dash_tree.get_children():
                self._dash_tree.delete(item)
            counts: dict[str, int] = {}
            for row in leads:
                st = row.get("stage") or "New"
                counts[st] = counts.get(st, 0) + 1
            for idx, (st, cnt) in enumerate(sorted(counts.items(), key=lambda x: x[1], reverse=True)):
                pct = f"{(cnt / total * 100):.1f}%" if total else "0%"
                tag = "even" if idx % 2 else "odd"
                self._dash_tree.insert("", "end", values=(st, cnt, pct), tags=(tag,))

        if hasattr(self, "_dash_footer"):
            self._dash_footer.configure(
                text=f"Active Workspace Company: {app_config.ACTIVE_COMPANY} | Queued Outbox: {self.db.queue_summary().get('pending', 0)}"
            )
