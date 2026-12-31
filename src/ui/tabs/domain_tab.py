"""Domain authority, SERP positioning, GEO audit, and market benchmark tab mixin."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import ttk

from src.services.ai_orchestrator import ai_orchestrator
from src.services.seo_engine import seo_engine
from src.services.traffic_engine import traffic_engine


class DomainTabMixin:
    """Inspect domain age, DA score, backlinks, GEO AI readiness, and industry SERP benchmark."""

    def _build_domain_tab(self, parent: ttk.Frame) -> None:
        bar = ttk.Frame(parent, padding=10)
        bar.pack(fill="x")

        ttk.Label(bar, text="Domain / URL:").pack(side="left", padx=(0, 6))
        self._dom_url = tk.StringVar(value="https://example.com")
        ttk.Entry(bar, textvariable=self._dom_url, width=32).pack(side="left", padx=4)

        ttk.Label(bar, text="Target Keyword:").pack(side="left", padx=6)
        self._dom_kw = tk.StringVar(value="commercial interiors")
        ttk.Entry(bar, textvariable=self._dom_kw, width=24).pack(side="left", padx=4)

        ttk.Button(bar, text="Run Full Audit", command=self._run_domain_audit).pack(side="left", padx=6)
        ttk.Button(bar, text="Industry Benchmark", command=self._run_domain_benchmark).pack(side="left", padx=4)

        self._dom_out = tk.Text(parent, wrap="word", padx=10, pady=10)
        self._dom_out.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    def _run_domain_audit(self) -> None:
        url = self._dom_url.get().strip()
        kw = self._dom_kw.get().strip()
        if not url:
            return
        self._set_status(f"Auditing domain SEO, GEO, and authority for {url}...")

        def worker():
            domain = traffic_engine.clean_domain(url)
            age_info = seo_engine.get_domain_age(domain)
            da_info = seo_engine.get_domain_authority_score(url, domain_age_years=int(age_info.get("age_years") or 0))
            backlinks = seo_engine.estimate_backlinks(domain, da_score=int(da_info.get("da_score") or 0), age_info=age_info)
            seo_res = seo_engine.analyze_competitor_website(url)
            geo_res = seo_engine.analyze_geo_readiness(url)
            serp = seo_engine.get_serp_position(domain, kw, da_score=int(da_info.get("da_score") or 0)) if kw else {}

            lines = [
                f"Domain: {domain}",
                f"Archive Age: {age_info.get('age_years', 0)} yrs (first seen: {age_info.get('first_seen', 'Unknown')})",
                f"Authority Score: {da_info.get('da_score', 0)}/100 ({da_info.get('level', '-')})",
                f"Estimated Backlinks: {backlinks.get('estimated_backlinks', 0)} (OpenPageRank: {backlinks.get('page_rank', '-')})",
                f"Technical Trust Score: {seo_res.get('trust_score', 0)}/100",
                f"GEO / AI Readiness Score: {geo_res.get('geo_score', 0)}/100 ({geo_res.get('grade', '-')})",
            ]
            if serp:
                lines.append(f"SERP Position for '{kw}': {serp.get('position', 'Not in top 30')} ({serp.get('status', '')})")
            txt = "\n".join(lines)

            def _apply():
                self._dom_out.delete("1.0", "end")
                self._dom_out.insert("1.0", txt)
                self._set_status(f"Domain audit completed for {domain}.")

            self.root.after(0, _apply)

        threading.Thread(target=worker, daemon=True).start()

    def _run_domain_benchmark(self) -> None:
        url = self._dom_url.get().strip()
        kw = self._dom_kw.get().strip()
        if not kw:
            return
        self._set_status(f"Running industry SERP benchmark for '{kw}'...")

        def worker():
            domain = traffic_engine.clean_domain(url)
            bench = seo_engine.analyze_industry_benchmark(kw)
            own = seo_engine.get_domain_authority_score(url)
            ai_advice = ai_orchestrator.generate_macro_market_strategy(
                {"domain": domain, "da": own.get("da_score", 0)},
                bench,
                kw,
            )
            lines = [
                f"Industry Benchmark for '{kw}':",
                f"  Sites Analyzed: {bench.get('sites_analyzed', 0)}",
                f"  Avg Domain Age: {bench.get('avg_age', 0)} yrs",
                f"  Avg Authority Score: {bench.get('avg_da', 0)}",
                f"  Avg Backlinks: {bench.get('avg_backlinks', 0)}",
                "",
                "AI Strategy Recommendation:",
                ai_advice.get("result") or ai_advice.get("error") or "Configure OpenRouter API key in Settings for AI recommendations.",
            ]
            txt = "\n".join(lines)

            def _apply():
                self._dom_out.delete("1.0", "end")
                self._dom_out.insert("1.0", txt)
                self._set_status("Industry benchmark complete.")

            self.root.after(0, _apply)

        threading.Thread(target=worker, daemon=True).start()
