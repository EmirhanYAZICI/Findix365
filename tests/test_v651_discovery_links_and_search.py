"""Tests for v6.5.1 niche discovery search, website enrichment fix, clickable rows, and bulk grouping."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.database.db_core import Database
from src.services.overpass_scraper import (
    OverpassScraper,
    _to_overpass_diacritic_regex,
    resolve_overpass_query,
    resolve_overpass_tags,
    split_query_and_city,
)
from src.services.scraper import FetchedHtml
from src.web.server import Findix24Server

ROOT = Path(__file__).resolve().parents[1]


class TestV651DiscoveryLinksAndSearch(unittest.TestCase):
    def test_release_manifest_is_651(self) -> None:
        manifest = json.loads((ROOT / ".release-please-manifest.json").read_text(encoding="utf-8"))
        parts = tuple(int(p) for p in str(manifest.get(".", "0.0.0")).split("."))
        self.assertGreaterEqual(parts, (6, 5, 1))

    def test_split_concatenated_query_and_city(self) -> None:
        kw, city = split_query_and_city("fireplacekocaeli")
        self.assertEqual(kw, "fireplace")
        self.assertEqual(city, "kocaeli")
        kw2, city2 = split_query_and_city("bakeryberlin")
        self.assertEqual(kw2, "bakery")
        self.assertEqual(city2, "berlin")

    def test_diacritic_regex_and_injection_guard(self) -> None:
        rx = _to_overpass_diacritic_regex('şömine");DROP')
        self.assertIn("[sş]", rx)
        self.assertIn("[oö]", rx)
        self.assertNotIn('"', rx)
        self.assertNotIn(";", rx)
        self.assertNotIn(")", rx)

    def test_niche_query_does_not_fall_back_to_generic_office_company(self) -> None:
        tags, city, kw = resolve_overpass_query("fireplacekocaeli")
        self.assertEqual(city, "kocaeli")
        self.assertEqual(kw, "fireplace")
        self.assertIn(("shop", "fireplace"), tags)
        self.assertNotIn(("office", "company"), tags)

        # Backwards-compatible 2-tuple helper
        t2, c2 = resolve_overpass_tags("fireplacekocaeli")
        self.assertEqual((t2, c2), (tags, city))

        tags_custom, city_custom, kw_custom = resolve_overpass_query("kilnworks izmir")
        self.assertEqual(city_custom, "izmir")
        self.assertEqual(kw_custom, "kilnworks")
        self.assertEqual(tags_custom, [])

        sc = OverpassScraper()
        ql = sc._build_ql(tags_custom, (27.0, 38.3, 27.3, 38.5), 20, keyword=kw_custom)
        self.assertIn('node["name"~"', ql)
        self.assertIn('way["name"~"', ql)
        self.assertNotIn('"office"="company"', ql)

    def test_overpass_enrich_website_reads_fetched_html_text_and_url(self) -> None:
        sc = OverpassScraper()
        fake = FetchedHtml(
            '<html><body><a href="mailto:sales@hearthdemo.example">Contact</a><div class="wp-content"></div></body></html>',
            url="https://hearthdemo.example/",
            status_code=200,
        )
        with patch("src.services.overpass_scraper.fetch_html_limited", return_value=fake), \
             patch("src.services.overpass_scraper.normalize_and_validate_url", return_value="https://hearthdemo.example/"):
            out = sc._enrich_website("https://hearthdemo.example")
        self.assertEqual(out["email"], "sales@hearthdemo.example")
        self.assertIn("WordPress", out["tech"])

    def test_bulk_group_endpoint_groups_and_upserts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(db_path=os.path.join(tmp, "group_test.db"))
            srv = Findix24Server(target_db=db)
            code, res = srv.handle_post(
                "/api/leads/bulk-group",
                {
                    "group_name": "Priority Batch",
                    "names": ["Northline Heating", "Peak Hearth"],
                    "items": [
                        {"business_name": "Northline Heating", "phone": "+90 212 555 0101", "website": "https://northline.example", "score": 65},
                        {"business_name": "Peak Hearth", "email": "hi@peak.example", "phone": "+90 212 555 0102", "score": 78},
                    ],
                },
            )
            self.assertEqual(code, 200)
            self.assertEqual(res["updated"], 2)
            groups = {l["business_name"]: l["group_name"] for l in db.get_leads()}
            self.assertEqual(groups["Northline Heating"], "Priority Batch")
            self.assertEqual(groups["Peak Hearth"], "Priority Batch")
            db.close_connections()

    def test_discovery_ui_has_clickable_links_and_grouping_controls(self) -> None:
        js = (ROOT / "src" / "web" / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIn('href="mailto:', js)
        self.assertIn('href="${esc(telHref)}"', js)
        self.assertIn('target="_blank" rel="noopener noreferrer"', js)
        self.assertIn("sc-num-btn", js)
        self.assertIn("scGroupSelectedBtn", js)
        self.assertIn("/api/leads/bulk-group", js)
        self.assertIn("scEnqueueSelectedBtn", js)

    def test_readme_documents_open_source_credits_and_roadmap(self) -> None:
        md = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("Open-Source Projects Powering Findix365", md)
        self.assertIn("Windows Code Signing", md)
        self.assertIn("Google Places API", md)
        self.assertNotIn("for-the-badge", md)


if __name__ == "__main__":
    unittest.main()
