"""Traffic sources, CMS stack, and CommonCrawl footprint tab mixin."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import ttk

from src.services.traffic_engine import traffic_engine


class TrafficTabMixin:
    """Inspect a domain's CMS stack, traffic profile, and keywords."""

    def _build_traffic_tab(self, parent: ttk.Frame) -> None:
        bar = ttk.Frame(parent, padding=10)
        bar.pack(fill="x")
        ttk.Label(bar, text="Target Website URL:").pack(side="left", padx=(0, 6))
        self._tr_url = tk.StringVar(value="https://example.com")
        ttk.Entry(bar, textvariable=self._tr_url, width=42).pack(side="left", padx=4)
        ttk.Button(bar, text="Analyze Traffic & CMS", command=self._run_traffic_analysis).pack(side="left", padx=6)

        self._tr_out = tk.Text(parent, wrap="word", padx=10, pady=10)
        self._tr_out.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    def _run_traffic_analysis(self) -> None:
        url = self._tr_url.get().strip()
        if not url:
            return
        self._set_status(f"Analyzing traffic & CMS for {url}...")

        def worker():
            res = traffic_engine.analyze_traffic(url)
            lines = []
            if res.get("error"):
                lines.append(f"Error: {res['error']}")
            else:
                for k, v in res.items():
                    lines.append(f"{k}: {v}")
            txt = "\n".join(lines)

            def _apply():
                self._tr_out.delete("1.0", "end")
                self._tr_out.insert("1.0", txt)
                self._set_status("Traffic analysis finished.")

            self.root.after(0, _apply)

        threading.Thread(target=worker, daemon=True).start()
