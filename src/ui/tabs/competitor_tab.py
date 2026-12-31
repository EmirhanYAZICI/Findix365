"""Regional competitor intelligence and PDF report tab mixin."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from src.core import config as app_config
from src.services.map_server import map_server
from src.services.pdf_factory import generate_competitor_pdf
from src.services.seo_engine import seo_engine
from src.ui.theme import polish_desktop_tree


class CompetitorTabMixin:
    """Discover nearby competitors, inspect strengths, map coordinates, and export PDF."""

    def _build_competitor_tab(self, parent: ttk.Frame) -> None:
        bar = ttk.Frame(parent, padding=10)
        bar.pack(fill="x")

        ttk.Label(bar, text="Niche Query:").pack(side="left", padx=(0, 6))
        self._comp_query = tk.StringVar(value="Architecture studio")
        ttk.Entry(bar, textvariable=self._comp_query, width=24).pack(side="left", padx=4)

        ttk.Label(bar, text="City:").pack(side="left", padx=6)
        self._comp_city = tk.StringVar(value=app_config.APP_SETTINGS["default_city"])
        ttk.Entry(bar, textvariable=self._comp_city, width=16).pack(side="left", padx=4)

        ttk.Button(bar, text="Audit Competitors", command=self._run_competitor_audit).pack(side="left", padx=6)
        ttk.Button(bar, text="Export PDF Report", command=self._export_competitor_pdf).pack(side="left", padx=4)
        ttk.Button(bar, text="Show on 3D Map", command=lambda: map_server.open_in_browser(mode="competitor")).pack(side="left", padx=4)

        cols = ("company", "rating", "website", "strengths", "weaknesses")
        self._comp_tree = ttk.Treeview(parent, columns=cols, show="headings", height=15)
        for col, title, width in (
            ("company", "Competitor", 220),
            ("rating", "Rating", 85),
            ("website", "Website", 190),
            ("strengths", "Strengths", 230),
            ("weaknesses", "Gaps", 230),
        ):
            self._comp_tree.heading(col, text=title)
            self._comp_tree.column(col, width=width, anchor="w")
        self._comp_tree.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        polish_desktop_tree(self._comp_tree)
        self._competitor_items: list[dict] = []

    def _run_competitor_audit(self) -> None:
        query = self._comp_query.get().strip()
        city = self._comp_city.get().strip() or app_config.APP_SETTINGS["default_city"]
        if not query:
            messagebox.showwarning("Competitor Audit", "Enter a niche query.")
            return
        self._set_status(f"Discovering regional competitors for '{query}' in {city}...")

        def worker():
            res = seo_engine.discover_and_audit_competitors(query, city=city, limit=6)
            items = res.get("analysis") or res.get("items") or []
            self._competitor_items = items
            raw_pts = res.get("map_points") or []
            if raw_pts:
                pts = [
                    {
                        "name": pt.get("name") or pt.get("company") or "Competitor",
                        "lat": pt.get("lat"),
                        "lng": pt.get("lng"),
                        "address": pt.get("address", ""),
                        "website": pt.get("website", ""),
                        "rating": pt.get("rating", 0),
                        "is_competitor": True,
                    }
                    for pt in raw_pts
                    if pt.get("lat") is not None and pt.get("lng") is not None
                ]
            else:
                pts = [
                    {
                        "name": it.get("company", "Competitor"),
                        "lat": it.get("lat"),
                        "lng": it.get("lng"),
                        "address": it.get("address", ""),
                        "website": it.get("website", ""),
                        "rating": it.get("rating", 0),
                        "is_competitor": True,
                    }
                    for it in items
                    if it.get("lat") is not None and it.get("lng") is not None
                ]
            if pts:
                center = res.get("center") or {
                    "lat": round(sum(float(p["lat"]) for p in pts) / len(pts), 6),
                    "lng": round(sum(float(p["lng"]) for p in pts) / len(pts), 6),
                    "name": city,
                }
                map_server.set_competitor_data(center, pts)

            def _update_ui():
                for cid in self._comp_tree.get_children():
                    self._comp_tree.delete(cid)
                for idx, it in enumerate(items):
                    tag = "even" if idx % 2 else "odd"
                    self._comp_tree.insert(
                        "",
                        "end",
                        values=(
                            it.get("company", "-"),
                            f"{it.get('rating', '-')} ({it.get('review_count', 0)})",
                            it.get("website", "-"),
                            ", ".join(it.get("strengths") or []),
                            ", ".join(it.get("weaknesses") or []),
                        ),
                        tags=(tag,),
                    )
                self._set_status(f"Competitor audit finished: {len(items)} company(ies) analyzed.")

            self.root.after(0, _update_ui)

        threading.Thread(target=worker, daemon=True).start()

    def _export_competitor_pdf(self) -> None:
        if not getattr(self, "_competitor_items", None):
            messagebox.showinfo("PDF Report", "Run a competitor audit first.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF Report", "*.pdf")])
        if not path:
            return
        ok = generate_competitor_pdf(
            self._competitor_items,
            self._comp_city.get().strip() or app_config.APP_SETTINGS["default_city"],
            app_config.active_profile(),
            path,
        )
        messagebox.showinfo("PDF Report", "Saved competitor report." if ok else "Failed to generate PDF report.")
