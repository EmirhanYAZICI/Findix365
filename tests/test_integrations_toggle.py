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


if __name__ == "__main__":
    unittest.main()
