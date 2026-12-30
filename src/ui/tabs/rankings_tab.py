"""Side-by-side company benchmark and keyword trends tab mixin."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import ttk

from src.services.seo_engine import seo_engine


class RankingsTabMixin:
    """Compare two company websites head-to-head and inspect search interest trends."""

    def _build_rankings_tab(self, parent: ttk.Frame) -> None:
        bar = ttk.LabelFrame(parent, text="Company vs. Competitor Benchmark", padding=10)
        bar.pack(fill="x", padx=10, pady=8)

        ttk.Label(bar, text="Company A URL:").grid(row=0, column=0, sticky="w", padx=4)
        self._cmp_a = tk.StringVar(value="https://example.com")
        ttk.Entry(bar, textvariable=self._cmp_a, width=28).grid(row=0, column=1, padx=4)

        ttk.Label(bar, text="Company B URL:").grid(row=0, column=2, sticky="w", padx=4)
        self._cmp_b = tk.StringVar(value="https://example.org")
        ttk.Entry(bar, textvariable=self._cmp_b, width=28).grid(row=0, column=3, padx=4)

        ttk.Label(bar, text="Keyword:").grid(row=1, column=0, sticky="w", padx=4, pady=(6, 0))
        self._cmp_kw = tk.StringVar(value="b2b services")
        ttk.Entry(bar, textvariable=self._cmp_kw, width=28).grid(row=1, column=1, padx=4, pady=(6, 0))

        ttk.Button(bar, text="Compare Websites", command=self._run_company_compare).grid(row=1, column=2, padx=4, pady=(6, 0))
        ttk.Button(bar, text="Check Search Trends", command=self._run_keyword_trends).grid(row=1, column=3, padx=4, pady=(6, 0))

        self._rank_out = tk.Text(parent, wrap="word", padx=10, pady=10)
        self._rank_out.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    def _run_company_compare(self) -> None:
        ua = self._cmp_a.get().strip()
        ub = self._cmp_b.get().strip()
        kw = self._cmp_kw.get().strip()
        if not ua or not ub:
            return
        self._set_status("Comparing websites...")

        def worker():
            res = seo_engine.compare_companies(ua, ub, keyword=kw)
            lines = [f"{k}: {v}" for k, v in res.items()]
            txt = "\n".join(lines)

            def _apply():
                self._rank_out.delete("1.0", "end")
                self._rank_out.insert("1.0", txt)
                self._set_status("Comparison finished.")

            self.root.after(0, _apply)

        threading.Thread(target=worker, daemon=True).start()

    def _run_keyword_trends(self) -> None:
        kw = self._cmp_kw.get().strip()
        if not kw:
            return
        self._set_status(f"Fetching search trends for '{kw}'...")

        def worker():
            res = seo_engine.get_trends([k.strip() for k in kw.split(",") if k.strip()])
            lines = [f"{k}: {v}" for k, v in res.items()]
            txt = "\n".join(lines)

            def _apply():
                self._rank_out.delete("1.0", "end")
                self._rank_out.insert("1.0", txt)
                self._set_status("Trends query finished.")

            self.root.after(0, _apply)

        threading.Thread(target=worker, daemon=True).start()
