"""HTTP workstation integration tests against a temporary SQLite database."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
import urllib.request

from src.database.db_core import Database
from src.ui.theme import _normalize_font_val
from src.web.server import Findix24Server


class WebWorkstationTests(unittest.TestCase):
    """Verify HTTP routes, secret masking, CRM mutations, queue, exports, and UI theme helpers."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Database(db_path=os.path.join(self._tmp.name, "web_workstation.db"))
        self.srv = Findix24Server(target_db=self.db)
        self.port = self.srv.start(host="127.0.0.1", port=0)
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self):
        self.srv.stop()
        self._tmp.cleanup()

    def _get_json(self, path: str) -> dict:
        with urllib.request.urlopen(self.base + path, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            return json.loads(resp.read().decode("utf-8"))

    def _post_json(self, path: str, body: dict) -> dict:
        req = urllib.request.Request(
            self.base + path,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            return json.loads(resp.read().decode("utf-8"))

    def test_static_assets_bootstrap_masking_and_theme_helper(self):
        for route in ("/", "/styles.css", "/app.js", "/map-viewer", "/favicon.ico"):
            with urllib.request.urlopen(self.base + route, timeout=5) as resp:
                self.assertEqual(resp.status, 200)

        bs = self._get_json("/api/bootstrap")
        self.assertIn("New", bs["stages"])
        self.assertIn("Won", bs["stages"])
        for profile in bs["profiles"].values():
            self.assertEqual(profile["smtp_password"], "")
        for key_entry in bs["api_keys"].values():
            self.assertEqual(key_entry["key"], "")

        self.assertEqual(_normalize_font_val(("Segoe UI", 10, "bold")), "Segoe UI 10 bold")

    def test_crm_tasks_queue_and_exports_over_http(self):
        created = self._post_json(
            "/api/leads",
            {
                "business_name": "Summit Design Group",
                "email": "hello@summit.example",
                "phone": "+1 555 0199",
                "website": "https://summit.example",
                "address": "250 Oak Blvd, Austin",
                "lat": 30.268,
                "lng": -97.745,
                "stage": "New",
            },
        )
        self.assertTrue(created["ok"])
        self.assertEqual(len(created["leads"]), 1)

        moved = self._post_json(
            "/api/leads/stage",
            {"business_name": "Summit Design Group", "stage": "Interested"},
        )
        self.assertEqual(moved["leads"][0]["stage"], "Interested")

        tl = self._get_json("/api/leads/timeline?business_name=Summit%20Design%20Group")
        self.assertTrue(len(tl["timeline"]) >= 1)

        task_res = self._post_json(
            "/api/tasks",
            {"title": "Follow up with Summit Design Group", "company": "Summit Design Group", "priority": "High"},
        )
        self.assertEqual(task_res["open_count"], 1)

        prev = self._post_json(
            "/api/mail/preview",
            {"business_name": "Summit Design Group", "email": "hello@summit.example"},
        )
        self.assertTrue(prev["ok"])
        self.assertIn("Summit Design Group", prev["html"])

        spam = self._post_json(
            "/api/mail/spam-check",
            {"subject": "Quick architecture spec sheet", "body_text": "Hello Summit Design Group, happy to help."},
        )
        self.assertEqual(spam["analysis"]["level"], "Low")

        enq = self._post_json(
            "/api/mail/queue/enqueue",
            {"items": created["leads"], "force": True},
        )
        self.assertEqual(enq["added_report"]["added"], 1)

        import email
        with urllib.request.urlopen(self.base + "/api/mail/queue/eml", timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            eml_parsed = email.message_from_bytes(resp.read())
            self.assertEqual(eml_parsed["To"], "hello@summit.example")
            decoded_parts = " ".join(
                part.get_payload(decode=True).decode("utf-8", errors="ignore")
                for part in eml_parsed.walk()
                if part.get_payload(decode=True)
            )
            self.assertIn("Summit Design Group", decoded_parts)

        for exp_route in (
            "/api/export/crm.xlsx",
            "/api/export/crm.csv",
            "/api/export/crm.json",
            "/api/export/contacts.vcf",
            "/api/export/ads.csv",
            "/api/export/database.db",
            "/api/db/health",
            "/api/map/state.geojson",
        ):
            with urllib.request.urlopen(self.base + exp_route, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                payload_bytes = resp.read()
                self.assertGreater(len(payload_bytes), 20)
                if exp_route == "/api/export/ads.csv":
                    self.assertIn(b"hello@summit.example", payload_bytes)
                if exp_route == "/api/export/contacts.vcf":
                    self.assertIn(b"BEGIN:VCARD", payload_bytes)
                if exp_route == "/api/export/database.db":
                    self.assertIn(b"SQLite format 3", payload_bytes)

    def test_auth_lock_session_cookie_and_smtp_connection_endpoint(self):
        import urllib.error
        from http.cookiejar import CookieJar
        from unittest.mock import MagicMock, patch

        jar = CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

        def post_with_jar(path: str, body: dict) -> dict:
            req = urllib.request.Request(
                self.base + path,
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with opener.open(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                return json.loads(resp.read().decode("utf-8"))

        reg = post_with_jar("/api/auth/register", {"username": "ops1", "password": "Password123!"})
        self.assertTrue(reg["ok"])
        locked = post_with_jar("/api/auth/lock", {"enabled": True})
        self.assertTrue(locked["auth"]["auth_required"])

        # Unauthenticated calls must be rejected when locked
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(self.base + "/api/leads", timeout=5)
        self.assertEqual(ctx.exception.code, 401)
        ctx.exception.close()

        # Authenticated opener continues to succeed
        with opener.open(self.base + "/api/db/health", timeout=5) as resp:
            self.assertEqual(resp.status, 200)

        fake_conn = MagicMock()
        fake_conn.noop.return_value = (250, b"OK")
        with patch("src.services.mailer.smtplib.SMTP_SSL", return_value=fake_conn):
            smtp_res = post_with_jar(
                "/api/mail/test-connection",
                {"smtp_email": "ops@acme.example", "smtp_password": "secret", "smtp_host": "mail.acme.example", "smtp_port": 465},
            )
            self.assertTrue(smtp_res["ok"])


if __name__ == "__main__":
    unittest.main()
