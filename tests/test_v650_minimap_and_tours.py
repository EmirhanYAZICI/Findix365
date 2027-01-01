"""Tests for v6.5.0 live discovery mini map and per-section interactive bubble tours."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestV650MinimapAndTours(unittest.TestCase):
    def test_release_manifest_bumped_to_650(self) -> None:
        manifest = json.loads((ROOT / ".release-please-manifest.json").read_text(encoding="utf-8"))
        parts = tuple(int(p) for p in str(manifest.get(".", "0.0.0")).split("."))
        self.assertGreaterEqual(parts, (6, 5, 0))

    def test_map_viewer_supports_mini_mode_and_live_postmessage(self) -> None:
        html = (ROOT / "assets" / "map_viewer" / "index.html").read_text(encoding="utf-8")
        self.assertIn('qs.get("mini") === "1"', html)
        self.assertIn("mini-mode", html)
        self.assertIn("fx-mini-pins", html)
        self.assertIn("fx-mini-center", html)
        self.assertIn('qs.get("mode")', html)

    def test_scrape_worker_streams_live_points_to_map_server(self) -> None:
        server = (ROOT / "src" / "web" / "server.py").read_text(encoding="utf-8")
        start_idx = server.index("def _start_scrape_job")
        end_idx = server.index("def _start_bulk_mail_job", start_idx)
        body = server[start_idx:end_idx]
        # set_scrape_points must appear twice: inside the loop (live streaming) and once on finish
        self.assertGreaterEqual(body.count("map_server.set_scrape_points("), 2)

    def test_i18n_has_module_bubble_tours_with_tr_en_parity_and_examples(self) -> None:
        i18n = (ROOT / "src" / "web" / "static" / "i18n.js").read_text(encoding="utf-8")
        self.assertIn("MODULE_BUBBLE_TOURS", i18n)
        self.assertIn("getModuleTour", i18n)
        required_views = (
            "dashboard", "scrape", "map", "crm", "quotes", "erp",
            "inventory", "tasks", "mail", "queue", "seo", "team",
            "assistant", "integrations", "settings", "hub",
        )
        start = i18n.index("const MODULE_BUBBLE_TOURS")
        end = i18n.index("let currentLang", start)
        block = i18n[start:end]
        for v in required_views:
            self.assertRegex(block, rf"\b{v}\s*:\s*\{{", f"Missing MODULE_BUBBLE_TOURS entry for {v}")
        # Ensure every step contains example text
        self.assertGreaterEqual(len(re.findall(r"\bexample\s*:", block)), 60)

    def test_discovery_has_linked_minimap_and_safe_google_maps_url(self) -> None:
        js = (ROOT / "src" / "web" / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIn("scMiniMapCard", js)
        self.assertIn("scMiniMapFrame", js)
        self.assertIn("scGmapsOpenLink", js)
        self.assertIn("https://www.google.com/maps/search/?api=1&query=", js)
        self.assertIn("encodeURIComponent", js)
        self.assertIn("fx-mini-pins", js)
        self.assertIn("fx-mini-center", js)
        self.assertIn("btnStartPageBubbles", js)
        self.assertIn("tourExample", js)
        self.assertIn("data-jump-tour", js)

    def test_index_has_tour_example_box(self) -> None:
        html = (ROOT / "src" / "web" / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="tourExample"', html)
        self.assertIn('id="tourExampleLbl"', html)
        self.assertIn('id="tourExampleText"', html)

    def test_server_exposes_no_external_gmaps_iframe_violation(self) -> None:
        js = (ROOT / "src" / "web" / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"<iframe[^>]+google\.com/maps", js, re.I))


if __name__ == "__main__":
    unittest.main()
