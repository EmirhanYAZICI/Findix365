"""Lead discovery tab mixin supporting OpenStreetMap and Google Maps scrapers."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from src.core import config as app_config
from src.services.exporter import ExporterService
from src.services.lead_scoring import calculate_lead_score, lead_label
from src.services.map_server import map_server
from src.services.osm_scraper import OsmScraper
from src.services.scraper import GoogleMapsScraper
from src.ui.theme import polish_desktop_tree


class ScrapeTabMixin:
    """B2B local discovery tab for collecting prospects and pushing to CRM."""

    def _build_scrape_tab(self, parent: ttk.Frame) -> None:
        top = ttk.LabelFrame(parent, text="Search Queries & Discovery Engine", padding=10)
        top.pack(fill="x", padx=10, pady=8)

        default_city = app_config.APP_SETTINGS["default_city"]
        self._scrape_queries = tk.Text(top, height=3, width=60)
        self._scrape_queries.insert("1.0", f"Architecture studio {default_city}\nCommercial contractor {default_city}")
        self._scrape_queries.grid(row=0, column=0, columnspan=4, sticky="ew", pady=(0, 8))
        top.columnconfigure(1, weight=1)

        ttk.Label(top, text="Engine:").grid(row=1, column=0, sticky="w", padx=(0, 6))
        self._scrape_engine_var = tk.StringVar(value="osm")
        ttk.Combobox(
            top,
            textvariable=self._scrape_engine_var,
            values=("osm", "maps"),
            state="readonly",
            width=12,
        ).grid(row=1, column=1, sticky="w")

        ttk.Label(top, text="Quota / query:").grid(row=1, column=2, sticky="e", padx=6)
        self._scrape_quota_var = tk.IntVar(value=15)
        ttk.Spinbox(top, from_=1, to=80, textvariable=self._scrape_quota_var, width=8).grid(row=1, column=3, sticky="w")

        btn_row = ttk.Frame(top)
        btn_row.grid(row=2, column=0, columnspan=4, sticky="w", pady=(8, 0))
        ttk.Button(btn_row, text="Start Discovery", command=self._start_scraping).pack(side="left", padx=4)
        ttk.Button(btn_row, text="Stop", command=self._stop_scraping).pack(side="left", padx=4)
        ttk.Button(btn_row, text="Save All to CRM", command=self._save_scraped_to_crm).pack(side="left", padx=4)
        ttk.Button(btn_row, text="Export CSV", command=self._export_scraped_csv).pack(side="left", padx=4)
        ttk.Button(btn_row, text="Show on 3D Map", command=self._push_scraped_to_map).pack(side="left", padx=4)

        cols = ("name", "score", "email", "phone", "website", "address")
        self._scrape_tree = ttk.Treeview(parent, columns=cols, show="headings", height=14)
        for col, title, width in (
            ("name", "Business Name", 220),
            ("score", "Lead Score", 95),
            ("email", "Email", 190),
            ("phone", "Phone", 130),
            ("website", "Website", 180),
            ("address", "Address", 260),
        ):
            self._scrape_tree.heading(col, text=title)
            self._scrape_tree.column(col, width=width, anchor="w")
        self._scrape_tree.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        polish_desktop_tree(self._scrape_tree)

    def _start_scraping(self) -> None:
        if self.is_scraping:
            messagebox.showinfo("Discovery", "A discovery scan is already running.")
            return
        lines = [ln.strip() for ln in self._scrape_queries.get("1.0", "end").splitlines() if ln.strip()]
        if not lines:
            messagebox.showwarning("Discovery", "Enter at least one search query.")
            return

        quota = max(1, int(self._scrape_quota_var.get() or 15))
        engine = self._scrape_engine_var.get()
        self.scraped_leads = []
        for child in self._scrape_tree.get_children():
            self._scrape_tree.delete(child)
        self.is_scraping = True
        self._set_status(f"Starting {engine.upper()} discovery for {len(lines)} query(ies)...")

        def worker():
            scraper = None
            try:
                scraper = OsmScraper(headless=True) if engine == "osm" else GoogleMapsScraper(headless=True)
                self.scraper = scraper
                targets = scraper.collect_search_urls(lines, [quota] * len(lines), ui_callback_status=self._set_status)
                for idx, target in enumerate(targets, 1):
                    if scraper._stop.is_set():
                        break
                    details = scraper.fetch_place_details(target)
                    if not details or not details.get("name"):
                        continue
                    score = calculate_lead_score(
                        details.get("rating", 0),
                        details.get("email", ""),
                        details.get("phone", ""),
                        details.get("website", ""),
                    )
                    row = {
                        "business_name": details.get("name", ""),
                        "phone": details.get("phone", ""),
                        "email": details.get("email", ""),
                        "website": details.get("website", ""),
                        "rating": float(details.get("rating") or 0),
                        "address": details.get("address", ""),
                        "score": score,
                        "group_name": lines[0],
                        "lat": details.get("lat"),
                        "lng": details.get("lng"),
                    }
                    self.scraped_leads.append(row)
                    tag = "hot" if score >= 70 else ("warm" if score >= 40 else "cold")
                    self.root.after(
                        0,
                        lambda r=row, t=tag: self._scrape_tree.insert(
                            "",
                            "end",
                            values=(r["business_name"], f"{lead_label(r['score'])} ({r['score']})", r["email"], r["phone"], r["website"], r["address"]),
                            tags=(t,),
                        ),
                    )
                    self._set_status(f"Processed {idx}/{len(targets)}: {row['business_name']}")
                self._set_status(f"Discovery completed: {len(self.scraped_leads)} leads found.")
            except Exception as exc:
                self._set_status(f"Discovery failed: {exc}")
            finally:
                self.is_scraping = False
                self.scraper = None
                if scraper is not None:
                    try:
                        scraper.close()
                    except Exception:
                        pass

        threading.Thread(target=worker, daemon=True).start()

    def _stop_scraping(self) -> None:
        if self.scraper is not None:
            self.scraper.stop()
            self._set_status("Stopping discovery after current item...")

    def _save_scraped_to_crm(self) -> None:
        if not self.scraped_leads:
            messagebox.showinfo("Discovery", "No discovered leads to save.")
            return
        for row in self.scraped_leads:
            self.db.upsert_lead({**row, "stage": "New", "company": app_config.ACTIVE_COMPANY})
        self._load_crm_table()
        self._refresh_dashboard()
        self._set_status(f"Saved {len(self.scraped_leads)} leads to SQLite CRM.")

    def _export_scraped_csv(self) -> None:
        emails = [{"Email": r.get("email", "")} for r in self.scraped_leads if (r.get("email") or "").strip()]
        if not emails:
            messagebox.showinfo("Export", "No email addresses found in scraped results.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV Files", "*.csv")])
        if not path:
            return
        ok, msg = ExporterService.export_ads_csv(path, emails)
        messagebox.showinfo("Export CSV", msg if ok else f"Error: {msg}")

    def _push_scraped_to_map(self) -> None:
        pts = [
            {
                "name": r["business_name"],
                "lat": r.get("lat"),
                "lng": r.get("lng"),
                "address": r.get("address", ""),
                "phone": r.get("phone", ""),
                "email": r.get("email", ""),
                "score": r.get("score", 0),
                "stage": "New",
            }
            for r in self.scraped_leads
            if r.get("lat") is not None and r.get("lng") is not None
        ]
        map_server.set_scrape_points(pts)
        map_server.open_in_browser(mode="scrape")
