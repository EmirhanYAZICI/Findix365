"""Tests for SQLite-persisted integration enable/disable toggles."""

from __future__ import annotations

import os
import tempfile
import unittest

import src.core.paths as paths_mod
from src.database.db_core import Database
from src.web.server import Findix24Server


class TestIntegrationsToggle(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_get_data = paths_mod.get_data_path
        tmp_dir = self._tmp.name
        paths_mod.get_data_path = lambda rel="": os.path.join(tmp_dir, rel)
        self.db_path = os.path.join(tmp_dir, "test_crm.db")
        self.db = Database(self.db_path)
        self.srv = Findix24Server(target_db=self.db)

    def tearDown(self) -> None:
        try:
            self.srv.stop()
        except Exception:
            pass
        paths_mod.get_data_path = self._orig_get_data
        self._tmp.cleanup()

    def test_toggle_persists_and_validates(self) -> None:
        initial = self.srv._integration_statuses()
        self.assertIn("slack", initial)
        self.assertTrue(initial["slack"]["enabled"])
        self.assertTrue(initial["zoho_mail"]["enabled"])

        # Disable Slack
        code, resp = self.srv.handle_post("/api/integrations/toggle", {"id": "slack", "enabled": False})
        self.assertEqual(code, 200)
        self.assertTrue(resp["ok"])
        self.assertFalse(resp["integration_statuses"]["slack"]["enabled"])
        self.assertTrue(resp["integration_statuses"]["zoho_mail"]["enabled"])

        # Re-open a fresh server instance against the same SQLite DB to verify persistence
        db2 = Database(self.db_path)
        srv2 = Findix24Server(target_db=db2)
        try:
            st2 = srv2._integration_statuses()
            self.assertFalse(st2["slack"]["enabled"])
            self.assertTrue(st2["zoho_mail"]["enabled"])
            code_on, resp_on = srv2.handle_post("/api/integrations/toggle", {"id": "slack", "enabled": True})
            self.assertEqual(code_on, 200)
            self.assertTrue(resp_on["integration_statuses"]["slack"]["enabled"])
        finally:
            srv2.stop()

        # Unknown id rejected
        code_bad, _ = self.srv.handle_post("/api/integrations/toggle", {"id": "nonexistent_app", "enabled": False})
        self.assertEqual(code_bad, 400)

    def test_toggle_requires_admin_when_auth_locked(self) -> None:
        self.srv.db.set_auth_required(True)
        code, _ = self.srv.handle_post(
            "/api/integrations/toggle",
            {"id": "slack", "enabled": False},
            current_user={"username": "staff1", "role": "operator"},
        )
        self.assertEqual(code, 403)
        code_ok, resp_ok = self.srv.handle_post(
            "/api/integrations/toggle",
            {"id": "slack", "enabled": False},
            current_user={"username": "boss", "role": "admin"},
        )
        self.assertEqual(code_ok, 200)
        self.assertFalse(resp_ok["integration_statuses"]["slack"]["enabled"])

    def test_integration_logo_route_and_traversal_guard(self) -> None:
        import urllib.error
        import urllib.request

        port = self.srv.start("127.0.0.1", 0)
        base = f"http://127.0.0.1:{port}"
        for lid in ("zoho_mail", "google_gmail", "office365", "chatgpt", "logo_erp", "trendyol", "whatsapp", "stripe"):
            with urllib.request.urlopen(f"{base}/api/integration-logo/{lid}.png", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(resp.headers.get("Content-Type"), "image/png")
                self.assertGreater(len(resp.read()), 100)
        with urllib.request.urlopen(f"{base}/favicon.ico", timeout=5) as fav:
            self.assertEqual(fav.status, 200)
            self.assertGreater(len(fav.read()), 1000)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(f"{base}/api/integration-logo/..%2Fserver.py", timeout=5)
        self.assertEqual(ctx.exception.code, 400)

    def test_all_integration_save_sync_and_live_test_handlers(self) -> None:
        from unittest.mock import MagicMock, patch
        import src.core.config as app_config

        orig_profiles = dict(app_config.COMPANY_PROFILES)
        orig_active = app_config.ACTIVE_COMPANY
        orig_keys = {k: dict(v) for k, v in app_config.API_KEYS.items()}
        try:
            app_config.COMPANY_PROFILES = {"TestCo": {"company_name": "TestCo", "smtp_email": "", "smtp_password": "", "smtp_host": "", "smtp_port": 465, "imap_host": ""}}
            app_config.ACTIVE_COMPANY = "TestCo"
            app_config.API_KEYS = {k: {"model": "", "key": ""} for k in ("seo", "content", "crm", "fallback")}

            # 1. Mail preset isolation: save Zoho, Gmail must NOT show Zoho host as its own
            with patch.object(app_config, "save_profiles"):
                code, _ = self.srv.handle_post("/api/integrations/save", {
                    "id": "zoho_mail",
                    "fields": {"smtp_email": "ops@test.example", "smtp_password": "app-password-1234", "smtp_host": "", "smtp_port": ""},
                })
                self.assertEqual(code, 200)
                st = self.srv._integration_statuses()
                self.assertTrue(st["zoho_mail"]["configured"])
                self.assertEqual(st["zoho_mail"]["smtp_host"], "smtp.zoho.eu")
                self.assertFalse(st["google_gmail"]["configured"])
                self.assertEqual(st["google_gmail"]["smtp_host"], "smtp.gmail.com")
                self.assertFalse(st["office365"]["configured"])
                self.assertEqual(st["office365"]["smtp_host"], "smtp.office365.com")

            # 2. AI save + role_models + mocked OpenRouter auth check
            with patch.object(app_config, "save_api_keys"):
                code, _ = self.srv.handle_post("/api/integrations/save", {
                    "id": "claude",
                    "fields": {"ai_role": "content", "model": "anthropic/claude-3.5-sonnet", "api_key": "sk-or-test-123456"},
                })
                self.assertEqual(code, 200)
                st = self.srv._integration_statuses()
                self.assertTrue(st["claude"]["configured"])
                self.assertEqual(st["claude"]["role_models"]["content"], "anthropic/claude-3.5-sonnet")
                self.assertIn("content", st["claude"]["configured_roles"])

            fake_ok = MagicMock(status_code=200, text="{}")
            fake_ok.json.return_value = {"data": {"label": "main-key", "is_free_tier": False}}
            with patch("requests.get", return_value=fake_ok):
                c_ai, r_ai = self.srv.handle_post("/api/integrations/test", {"id": "claude", "fields": {"ai_role": "content"}})
                self.assertEqual(c_ai, 200)
                self.assertTrue(r_ai["ok"])
                self.assertIn("main-key", r_ai["message"])

            # 3. Marketplace/ERP save syncs straight into SQLite sales_channels!
            for cid, fields in (
                ("trendyol", {"seller_id": "12345", "api_key": "tk", "api_secret": "ts", "base_url": "https://apigw.trendyol.com"}),
                ("hepsiburada", {"seller_id": "hb-merchant-1", "api_key": "hk", "api_secret": "hs", "base_url": "https://listing-external.hepsiburada.com"}),
                ("n11", {"api_key": "nk", "api_secret": "ns"}),
                ("shopier", {"bearer_token": "sh-tok"}),
                ("logo_erp", {"base_url": "https://erp.example.com/api/v1.0", "bearer_token": "lg-tok"}),
                ("woocommerce", {"base_url": "https://shop.example.com", "api_key": "ck_123", "api_secret": "cs_456"}),
                ("stripe", {"api_key": "sk_test_1234567890"}),
                ("meta", {"pixel_id": "123456789012345"}),
                ("whatsapp", {"webhook_url": "https://chat.whatsapp.com/AbCdEfGhIjKlMnOpQr1234"}),
            ):
                sc, _ = self.srv.handle_post("/api/integrations/save", {"id": cid, "fields": fields})
                self.assertEqual(sc, 200, f"save failed for {cid}")

            channels_by_type = {(c.get("channel_type") or "").lower(): c for c in self.db.get_sales_channels()}
            self.assertEqual(channels_by_type["trendyol"]["seller_id"], "12345")
            self.assertEqual(channels_by_type["hepsiburada"]["seller_id"], "hb-merchant-1")
            self.assertEqual(channels_by_type["woocommerce"]["base_url"], "https://shop.example.com")
            self.assertIn("n11", channels_by_type)
            self.assertIn("shopier", channels_by_type)
            self.assertIn("logo_erp", channels_by_type)

            # 4. Live test handlers execute real mocked HTTP checks (never fake success!)
            fake_200 = MagicMock(status_code=200, text="{}")
            with patch("requests.get", return_value=fake_200) as mget, \
                 patch("src.services.inventory_sync.normalize_and_validate_url", side_effect=lambda u: "" if "127.0.0.1" in u else u):
                for cid in ("trendyol", "hepsiburada", "n11", "shopier", "logo_erp", "woocommerce", "stripe"):
                    tc, tr = self.srv.handle_post("/api/integrations/test", {"id": cid, "fields": {}})
                    self.assertEqual(tc, 200, f"test failed for {cid}: {tr}")
                    self.assertTrue(tr["ok"])
                self.assertGreaterEqual(mget.call_count, 7)

                # SSRF loopback rejected for logo_erp & woocommerce
                for cid in ("logo_erp", "woocommerce"):
                    bc, br = self.srv.handle_post("/api/integrations/test", {"id": cid, "fields": {"base_url": "http://127.0.0.1:9999"}})
                    self.assertEqual(bc, 400)
                    self.assertFalse(br["ok"])

                # WhatsApp valid invite link & invalid link
                wc, wr = self.srv.handle_post("/api/integrations/test", {"id": "whatsapp", "fields": {}})
                self.assertEqual(wc, 200)
                self.assertTrue(wr["ok"])
                wb, _ = self.srv.handle_post("/api/integrations/test", {"id": "whatsapp", "fields": {"webhook_url": "https://evil.example/group"}})
                self.assertEqual(wb, 400)

                # Meta Pixel ID format check
                mc, mr = self.srv.handle_post("/api/integrations/test", {"id": "meta", "fields": {}})
                self.assertEqual(mc, 200)
                self.assertTrue(mr["ok"])

                # Auth error propagated honestly (401 -> 400 ok:False)
                fake_401 = MagicMock(status_code=401, text="Unauthorized")
                with patch("requests.get", return_value=fake_401):
                    ec, er = self.srv.handle_post("/api/integrations/test", {"id": "trendyol", "fields": {}})
                    self.assertEqual(ec, 400)
                    self.assertFalse(er["ok"])
                    self.assertIn("401", er["message"])

            # 5. Saved webhook channel_id works server-side without exposing secret URL
            self.srv.handle_post("/api/integrations/save", {"id": "slack", "fields": {"webhook_url": "https://hooks.slack.com/services/T0/B0/SECRET"}})
            with patch("src.web.server.send_webhook_test", return_value=(True, "Webhook responded with HTTP 200.", 200)) as mwh:
                hc, hr = self.srv.handle_post("/api/integrations/webhook-test", {"channel_id": "slack", "url": "", "message": "ping"})
                self.assertEqual(hc, 200)
                self.assertTrue(hr["ok"])
                self.assertIn("hooks.slack.com", mwh.call_args[0][0])
        finally:
            app_config.COMPANY_PROFILES = orig_profiles
            app_config.ACTIVE_COMPANY = orig_active
            app_config.API_KEYS = orig_keys


if __name__ == "__main__":
    unittest.main()
