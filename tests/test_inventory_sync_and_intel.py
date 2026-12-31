"""Unit tests for customizable multi-channel inventory, Logo ERP mapping, Trendyol sync, and Open-Source Intel."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.database.db_core import Database
from src.services.exporter import ExporterService
from src.services.inventory_sync import (
    build_logo_rest_item_payload,
    build_trendyol_headers,
    build_trendyol_price_inventory_payload,
    map_logo_items_to_inventory,
    parse_logo_xml_or_csv_records,
    push_trendyol_inventory,
    set_channel_secret,
)
from src.services.seo_engine import seo_engine
from src.services.traffic_engine import traffic_engine


class InventoryAndConnectorTests(unittest.TestCase):
    """Verify custom fields, atomic channel deductions, Logo XML/CSV mapping, and Trendyol sync."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Database(db_path=os.path.join(self._tmp.name, "inventory_test.db"))

    def tearDown(self):
        self.db.close_connections()
        self._tmp.cleanup()

    def test_custom_attributes_and_linked_channel_deduction(self):
        fields = self.db.set_inventory_custom_fields([
            {"label": "Dimensions", "type": "text"},
            {"label": "Surface Finish", "type": "text"},
            {"label": "Warranty Months", "type": "number"},
        ])
        self.assertEqual([f["key"] for f in fields], ["dimensions", "surface_finish", "warranty_months"])

        web_ch = self.db.upsert_sales_channel(
            slug="company-website",
            name="Company Website",
            channel_type="website",
            sync_mode="shared",
            safety_buffer=0,
        )
        ty_ch = self.db.upsert_sales_channel(
            slug="trendyol-store",
            name="Trendyol TR",
            channel_type="trendyol",
            seller_id="778899",
            sync_mode="buffer",
            safety_buffer=2,
        )
        self.assertIsNotNone(web_ch)
        self.assertIsNotNone(ty_ch)

        created = self.db.upsert_inventory_item({
            "sku": "FX-100",
            "barcode": "8690001001008",
            "name": "Acoustic Cladding Panel",
            "quantity": 20,
            "sale_price": 250.0,
            "attributes": {"dimensions": "120x60cm", "surface_finish": "Brushed Bronze", "warranty_months": "24"},
        })
        self.assertIsNotNone(created)
        links = {l["channel_slug"]: l for l in created["channel_links"]}
        self.assertEqual(links["company-website"]["channel_qty"], 20)
        self.assertEqual(links["trendyol-store"]["channel_qty"], 18)

        ok, _msg, res = self.db.record_channel_stock_movement(
            sku="FX-100",
            delta_qty=-3,
            channel_slug="company-website",
            movement_type="WEBSITE_ORDER",
            order_ref="WEB-4001",
            operator="checkout_webhook",
        )
        self.assertTrue(ok)
        self.assertEqual(res["item"]["quantity"], 17)
        after_links = {l["channel_slug"]: l for l in res["item"]["channel_links"]}
        self.assertEqual(after_links["company-website"]["channel_qty"], 17)
        self.assertEqual(after_links["trendyol-store"]["channel_qty"], 15)

        moves = self.db.get_stock_movements(sku="FX-100")
        self.assertEqual(moves[0]["order_ref"], "WEB-4001")
        self.assertEqual(moves[0]["balance_before"], 20)
        self.assertEqual(moves[0]["balance_after"], 17)

        ok_over, err_over, _ = self.db.record_channel_stock_movement(
            sku="FX-100", delta_qty=-50, channel_slug="trendyol-store", movement_type="TRENDYOL_ORDER"
        )
        self.assertFalse(ok_over)
        self.assertIn("Insufficient stock", err_over)
        self.assertEqual(self.db.get_inventory_item("FX-100")["quantity"], 17)

    def test_logo_xml_and_csv_import_mapping_and_export(self):
        logo_xml = """<?xml version="1.0" encoding="utf-8"?>
        <ITEMS>
          <ITEM>
            <CODE>LG-201</CODE>
            <NAME>Architectural Oak Baffle</NAME>
            <PRODUCERCODE>8691112223334</PRODUCERCODE>
            <STGRPCODE>WOODWORK</STGRPCODE>
            <SPECODE>OAK-24</SPECODE>
            <UNITCODE>ADET</UNITCODE>
            <ONHAND>30</ONHAND>
            <SALEPRICE>185.50</SALEPRICE>
          </ITEM>
        </ITEMS>"""
        parsed_xml = parse_logo_xml_or_csv_records(logo_xml)
        self.assertEqual(len(parsed_xml), 1)
        mapped = map_logo_items_to_inventory(parsed_xml, warehouse="Logo Central")
        self.assertEqual(mapped[0]["sku"], "LG-201")
        self.assertEqual(mapped[0]["barcode"], "8691112223334")
        self.assertEqual(mapped[0]["quantity"], 30)

        csv_txt = "CODE;NAME;PRODUCERCODE;ONHAND;SALEPRICE\nLG-202;Modular Frame;8691112223341;12;99.00"
        parsed_csv = parse_logo_xml_or_csv_records(csv_txt)
        mapped_csv = map_logo_items_to_inventory(parsed_csv)
        self.assertEqual(mapped_csv[0]["sku"], "LG-202")
        self.assertEqual(mapped_csv[0]["quantity"], 12)

        saved = self.db.upsert_inventory_item(mapped[0])
        logo_payload = build_logo_rest_item_payload(saved)
        xml_path = os.path.join(self._tmp.name, "logo_out.xml")
        ok_x, _ = ExporterService.export_logo_xml(xml_path, [logo_payload])
        self.assertTrue(ok_x)
        self.assertIn("<CODE>LG-201</CODE>", Path(xml_path).read_text(encoding="utf-8"))

    def test_trendyol_headers_duplicate_skip_guard_and_live_push_mock(self):
        hdrs = build_trendyol_headers("778899", "key123", "sec456")
        self.assertTrue(hdrs["Authorization"].startswith("Basic "))
        self.assertEqual(hdrs["User-Agent"], "778899 - SelfIntegration")

        self.db.upsert_sales_channel(
            slug="trendyol-tr",
            name="Trendyol TR",
            channel_type="trendyol",
            seller_id="778899",
            sync_mode="shared",
        )
        self.db.upsert_inventory_item({
            "sku": "TY-10",
            "barcode": "8699990001112",
            "name": "Steel Trim Kit",
            "quantity": 14,
            "sale_price": 120.0,
            "list_price": 100.0,  # verify listPrice clamped >= salePrice
        })

        items = self.db.get_inventory_items()
        built, _ = build_trendyol_price_inventory_payload(
            [{**items[0], "channel_qty": 14, "last_pushed_qty": -1}],
            skip_unchanged=True,
        )
        self.assertEqual(len(built), 1)
        self.assertGreaterEqual(built[0]["listPrice"], built[0]["salePrice"])

        # Same quantity as last_pushed_qty must be skipped cleanly (15-min duplicate block protection)
        built_same, _ = build_trendyol_price_inventory_payload(
            [{**items[0], "channel_qty": 14, "last_pushed_qty": 14}],
            skip_unchanged=True,
        )
        self.assertEqual(built_same, [])

        ch = self.db.get_sales_channel("trendyol-tr")
        with tempfile.TemporaryDirectory() as cred_tmp:
            with patch("src.services.inventory_sync._cred_path", return_value=os.path.join(cred_tmp, "creds.json")):
                set_channel_secret("trendyol-tr", api_key="ty_key", api_secret="ty_secret")
                fake_resp = MagicMock(status_code=200, text=json.dumps({"batchRequestId": "batch-999"}))
                fake_resp.json.return_value = {"batchRequestId": "batch-999"}
                with patch("src.services.inventory_sync.requests.post", return_value=fake_resp) as mock_post:
                    ok, msg, res = push_trendyol_inventory(self.db, ch, dry_run=False)
                    self.assertTrue(ok, msg)
                    self.assertEqual(res["batchRequestId"], "batch-999")
                    self.assertEqual(mock_post.call_count, 1)

                # Immediate repeat without stock change must skip HTTP POST cleanly
                with patch("src.services.inventory_sync.requests.post") as mock_post_2:
                    ok2, _msg2, res2 = push_trendyol_inventory(self.db, ch, dry_run=False)
                    self.assertTrue(ok2)
                    self.assertEqual(res2["count"], 0)
                    mock_post_2.assert_not_called()


class OpenSourceIntelIntegrityTests(unittest.TestCase):
    """Ensure traffic, backlinks, and people extraction strictly use verified open-source data."""

    def test_channel_credentials_default_under_logs_with_legacy_fallback(self):
        from src.services import inventory_sync as inv_sync

        self.assertEqual(os.path.normpath(inv_sync._CRED_FILE), os.path.normpath(os.path.join("logs", "channel_credentials.json")))
        with tempfile.TemporaryDirectory() as tmp:
            legacy_file = os.path.join(tmp, "channel_credentials.json")
            Path(legacy_file).write_text(json.dumps({"legacy-shop": {"api_key": "k1"}}), encoding="utf-8")
            with patch("src.services.inventory_sync.get_data_path", side_effect=lambda rel: os.path.join(tmp, rel)):
                loaded = inv_sync.load_channel_credentials()
                self.assertEqual(loaded["legacy-shop"]["api_key"], "k1")
                inv_sync.set_channel_secret("new-shop", api_key="k2")
                self.assertTrue(os.path.isfile(os.path.join(tmp, "logs", "channel_credentials.json")))

    def test_no_synthetic_traffic_or_backlink_multipliers_and_people_osint(self):
        fake_html = """<!doctype html><html><head>
        <title>Beacon Commercial Studio</title>
        <meta name="description" content="Commercial architecture specs" />
        <script type="application/ld+json">
        {"@context":"https://schema.org","@type":"Organization","name":"Beacon Studio",
         "founder":{"@type":"Person","name":"Alex Mercer","jobTitle":"Principal Architect","email":"alex@beacon-arch.example"}}
        </script></head><body>
        <h1>Beacon Studio</h1>
        <a href="mailto:bids@beacon-arch.example">Email Bids</a>
        <a href="tel:+15125550101">Call Studio</a>
        <a href="https://linkedin.com/company/beacon-studio">LinkedIn</a>
        <a href="javascript:alert(1)//linkedin.com">Malicious JS Link</a>
        <a href="https://evil.example/linkedin.com">Spoofed Host Link</a>
        </body></html>"""

        fake_bytes = fake_html.encode("utf-8")
        fake_home = MagicMock(
            status_code=200,
            url="https://beacon-arch.example/",
            text=fake_html,
            content=fake_bytes,
            encoding="utf-8",
            headers={"Content-Type": "text/html; charset=utf-8"},
        )
        fake_home.iter_content.side_effect = lambda chunk_size=32768: iter([fake_bytes])
        fake_home.__enter__.return_value = fake_home
        fake_home.__exit__.return_value = False

        fake_404 = MagicMock(status_code=404, text="", content=b"", headers={})

        def _fake_get(url, **kwargs):
            if "tranco-list.eu" in url:
                return MagicMock(status_code=200, json=lambda: {"ranks": [{"rank": 42100}]})
            if "crt.sh" in url:
                return MagicMock(status_code=200, json=lambda: [{"name_value": "shop.beacon-arch.example"}])
            if "commoncrawl.org" in url and "showNumPages" in url:
                return MagicMock(status_code=200, json=lambda: {"pages": 0})
            if "cloudflare-dns" in url:
                return MagicMock(status_code=200, json=lambda: {"Answer": []})
            if "rdap.org" in url:
                return MagicMock(status_code=200, json=lambda: {"events": [{"eventAction": "registration", "eventDate": "2010-03-01T00:00:00Z"}], "entities": []})
            return fake_404

        with patch("src.services.traffic_engine.TrafficEngine._fetch_domain_home", return_value=(fake_home, 0.25)), \
             patch("src.services.traffic_engine.requests.get", side_effect=_fake_get), \
             patch("src.services.seo_engine.requests.get", side_effect=_fake_get), \
             patch("src.services.scraper.requests.Session.get", return_value=fake_home):

            bl = seo_engine.estimate_backlinks("beacon-arch.example", da_score=80)
            self.assertTrue(bl["measured_only"])
            # When CommonCrawl returns 0 pages, backlink count must stay 0 (NEVER 3000 + age*200!)
            self.assertEqual(bl["estimated_backlinks"], 0)
            self.assertEqual(bl["ct_subdomains"], 1)

            telem = traffic_engine._open_source_telemetry("beacon-arch.example")
            self.assertTrue(telem["measured_only"])
            self.assertEqual(telem["tranco"]["rank"], 42100)
            self.assertNotIn("10K - 100K", str(telem))

            people = seo_engine.extract_public_contacts_and_people("https://beacon-arch.example")
            self.assertTrue(people["ok"])
            self.assertEqual(people["people"][0]["name"], "Alex Mercer")
            self.assertEqual(people["people"][0]["role"], "Principal Architect")
            self.assertIn("bids@beacon-arch.example", people["emails"])
            self.assertEqual(len(people["socials"]), 1)
            self.assertEqual(people["socials"][0]["platform"], "Linkedin")
            self.assertEqual(people["socials"][0]["url"], "https://linkedin.com/company/beacon-studio")


if __name__ == "__main__":
    unittest.main()
