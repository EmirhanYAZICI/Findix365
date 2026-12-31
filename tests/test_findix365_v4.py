"""Findix365 v4.0.0 comprehensive tests: Branding, FTS5, Rolling Backups, AI Assistant, SEO Tracker, Import Validation & i18n."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import subprocess
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from src.database.db_core import Database
from src.services import ai_assistant as ai_mod
from src.services.seo_tracker import safe_http_get
from src.web.server import Findix365Server


class Findix365V4IntegrationTests(unittest.TestCase):
    """End-to-end HTTP and database tests covering all Findix365 v4.0.0 features."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self._tmp.name, "findix365_v4.db")
        self.vault_path = os.path.join(self._tmp.name, "ai_assistant_config.json")
        self._vault_patch = patch.object(ai_mod, "ASSISTANT_CONFIG_PATH", self.vault_path)
        self._vault_patch.start()
        self.db = Database(db_path=self.db_path)
        self.srv = Findix365Server(target_db=self.db)
        self.port = self.srv.start(port=0)
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self):
        self.srv.stop()
        self.db.close_connections()
        self._vault_patch.stop()
        self._tmp.cleanup()

    def _get(self, path: str, headers: dict | None = None):
        req = urllib.request.Request(f"{self.base}{path}", headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def _post(self, path: str, body: dict, headers: dict | None = None):
        hdrs = {"Content-Type": "application/json"}
        if headers:
            hdrs.update(headers)
        req = urllib.request.Request(
            f"{self.base}{path}",
            data=json.dumps(body).encode("utf-8"),
            headers=hdrs,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def test_brand_assets_and_favicon_endpoints(self):
        root = Path(__file__).resolve().parent.parent
        self.assertTrue((root / "CRM" / "assets" / "brand" / "findix365-logo.png").is_file())
        self.assertTrue((root / "assets" / "brand" / "findix365-logo.png").is_file())
        self.assertTrue((root / "assets" / "brand" / "findix365.ico").is_file())

        st1, logo_b, h1 = self._get("/api/brand-logo")
        self.assertEqual(st1, 200)
        self.assertIn("image/png", h1.get("Content-Type", ""))
        self.assertGreater(len(logo_b), 1000)

        st2, banner_b, _ = self._get("/api/brand-banner?theme=dark")
        self.assertEqual(st2, 200)
        self.assertGreater(len(banner_b), 1000)

        st3, ico_b, _ = self._get("/favicon.ico")
        self.assertEqual(st3, 200)
        self.assertGreater(len(ico_b), 500)

        # Security headers & CSP on SPA root
        st_idx, _, h_idx = self._get("/")
        self.assertEqual(st_idx, 200)
        self.assertEqual(h_idx.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(h_idx.get("X-Frame-Options"), "SAMEORIGIN")
        self.assertEqual(h_idx.get("Referrer-Policy"), "strict-origin-when-cross-origin")
        self.assertIn("geolocation=()", h_idx.get("Permissions-Policy", ""))
        csp = h_idx.get("Content-Security-Policy", "")
        self.assertIn("default-src 'self'", csp)
        self.assertIn("script-src 'self';", csp)

        # Local Outfit fonts + caching + ETag 304 on brand logo
        st_f, font_b, h_f = self._get("/fonts/Outfit-800.ttf")
        self.assertEqual(st_f, 200)
        self.assertGreater(len(font_b), 10000)
        self.assertIn("max-age=86400", h_f.get("Cache-Control", ""))
        st_fbad, _, _ = self._get("/fonts/DejaVuSans.ttf")
        self.assertEqual(st_fbad, 404)
        self.assertIn("max-age=300", h1.get("Cache-Control", ""))
        etag = h1.get("ETag", "")
        self.assertTrue(etag)
        req_304 = urllib.request.Request(f"{self.base}/api/brand-logo", headers={"If-None-Match": etag})
        try:
            urllib.request.urlopen(req_304, timeout=5)
            self.fail("Expected HTTP 304 Not Modified")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 304)
            self.assertEqual(e.headers.get("X-Frame-Options"), "SAMEORIGIN")

    def test_sqlite_fts5_search_and_rolling_verified_backups(self):
        self.db.upsert_lead({"business_name": "Kuzey Mimarlik Studio", "email": "hi@kuzey.example", "notes": "solar facade project", "stage": "Interested", "score": 85})
        self.db.upsert_lead({"business_name": "South Coast Logistics", "email": "ops@south.example", "notes": "freight pallet contract", "stage": "New", "score": 50})

        st, body, _ = self._get("/api/leads/search?q=facade")
        self.assertEqual(st, 200)
        names = [r["business_name"] for r in json.loads(body.decode("utf-8"))["leads"]]
        self.assertIn("Kuzey Mimarlik Studio", names)
        self.assertNotIn("South Coast Logistics", names)

        st_b, snap = self._post("/api/db/backup-now", {"keep": 3})
        self.assertEqual(st_b, 200)
        self.assertTrue(snap["ok"])
        self.assertGreaterEqual(len(snap["backups"]), 1)

        st_l, raw_l, _ = self._get("/api/db/backups")
        self.assertEqual(st_l, 200)
        self.assertGreaterEqual(len(json.loads(raw_l.decode("utf-8"))["backups"]), 1)

        health = self.db.get_db_health()
        self.assertEqual(health.get("schema_version"), 365)
        self.assertTrue(health.get("fts5_enabled"))

    def test_export_database_db_rbac_under_auth_lock(self):
        ok_a, _, _ = self.db.create_user("boss_u", "BossPass#123", display_name="Boss", role="admin")
        self.assertTrue(ok_a)
        ok_m, _, _ = self.db.create_user("staff_u", "StaffPass#123", display_name="Staff", role="member")
        self.assertTrue(ok_m)
        self.db.set_auth_required(True)

        boss_tok = self.db.create_session("boss_u")
        staff_tok = self.db.create_session("staff_u")

        # Unauthenticated -> 401
        st_unauth, _, _ = self._get("/api/export/database.db")
        self.assertEqual(st_unauth, 401)

        # Member -> 403 (fixes NameError: signed_user regression!)
        st_mem, _, _ = self._get("/api/export/database.db", headers={"Cookie": f"findix365_session={staff_tok}"})
        self.assertEqual(st_mem, 403)

        # Admin -> 200 SQLite bytes
        st_adm, db_bytes, _ = self._get("/api/export/database.db", headers={"Cookie": f"findix365_session={boss_tok}"})
        self.assertEqual(st_adm, 200)
        self.assertTrue(db_bytes.startswith(b"SQLite format 3"))

    def test_ai_assistant_local_copilot_rag_actions_quotas_and_masking(self):
        self.db.add_task("Prepare Q4 quote", company="Atlas Co", due_date="2020-01-01", priority="High")
        self.db.upsert_lead({"business_name": "Atlas Co", "email": "sales@atlas.example", "stage": "Follow-Up", "score": 88, "estimated_value": 12000})

        # Add knowledge doc for RAG retrieval
        st_doc, d_res = self._post("/api/assistant/docs", {"title": "Warranty Policy", "category": "Policy", "content": "Standard industrial warranty period is 36 months with on-site replacement."})
        self.assertEqual(st_doc, 200)
        self.assertTrue(d_res["ok"])
        self.assertEqual(len(d_res["documents"]), 1)

        # Zero-key Local Data Copilot answers from live DB (isolated from developer .env keys)
        with patch.object(ai_mod.app_config, "API_KEYS", {}):
            st_ask, a_res = self._post("/api/assistant/ask", {"prompt": "Gecikmiş görevleri özetle", "lang": "tr"})
        self.assertEqual(st_ask, 200)
        self.assertEqual(a_res["engine"], "local_copilot")
        self.assertIn("Prepare Q4 quote", a_res["reply"])

        # Controlled action proposal + confirmation gate
        st_prop, p_res = self._post("/api/assistant/actions/propose", {"action_type": "create_task", "payload": {"title": "Call Atlas Co", "priority": "High"}})
        self.assertEqual(st_prop, 200)
        act_id = p_res["action"]["id"]
        self.assertEqual(p_res["action"]["status"], "pending")

        st_dec, dec_res = self._post("/api/assistant/actions/decide", {"id": act_id, "approve": True})
        self.assertEqual(st_dec, 200)
        self.assertEqual(dec_res["action"]["status"], "executed")
        self.assertTrue(any(t["title"] == "Call Atlas Co" for t in dec_res["tasks"]))

        # API config masking, 10 sectors, prompt reset, and quota enforcement (HTTP 429)
        st_cfg, cfg_res = self._post("/api/assistant/config", {
            "provider": "openai",
            "model": "gpt-4o-mini",
            "provider_keys": {"openai": "sk-test-secret-9876"},
            "limits": {"daily_request_limit": 1, "monthly_request_limit": 100},
            "persona": {"sector": "manufacturing", "system_prompt": "Custom prompt"},
        })
        self.assertEqual(st_cfg, 200)
        self.assertEqual(len(cfg_res["config"]["sectors_catalog"]), 10)
        self.assertNotIn("sk-test-secret-9876", json.dumps(cfg_res))
        self.assertIn("9876", cfg_res["config"]["provider_keys"]["openai"]["hint"])
        self.assertEqual(cfg_res["config"]["tier"], "paid")

        # Simulate 1 request already logged today -> next API ask hits HTTP 429
        self.srv.assistant._log_usage("openai", "gpt-4o-mini", 10, 10, 50, "ok", "tester")
        st_lim, lim_res = self._post("/api/assistant/ask", {"prompt": "Daily summary", "lang": "en"})
        self.assertEqual(st_lim, 429)
        self.assertIn("Daily AI request limit", lim_res["error"])

        st_rst, rst_res = self._post("/api/assistant/config", {"reset_system_prompt": True})
        self.assertEqual(st_rst, 200)
        self.assertIn("Findix365 Operational CRM & ERP Assistant", rst_res["config"]["persona"]["system_prompt"])

    def test_seo_tracker_crud_and_ssrf_block(self):
        # Private/loopback blocked on add_site and safe_http_get
        st_bad, _ = self._post("/api/seo/sites", {"url": "http://127.0.0.1:8080"})
        self.assertEqual(st_bad, 400)
        ok_http, _, msg_http, _, _, _ = safe_http_get("http://169.254.169.254/latest/meta-data/")
        self.assertFalse(ok_http)
        self.assertIn("Invalid", msg_http)

        # Public domain add, list, history, delete
        st_add, r_add = self._post("/api/seo/sites", {"url": "https://example.com", "label": "Main Site", "keywords": "crm, erp"})
        self.assertEqual(st_add, 200)
        sid = r_add["site"]["id"]
        self.assertEqual(r_add["site"]["domain"], "example.com")

        st_del, r_del = self._post("/api/seo/sites/delete", {"id": sid})
        self.assertEqual(st_del, 200)
        self.assertEqual(r_del["sites"], [])

    def test_lead_import_validation_deduplication_preview_and_commit(self):
        self.db.upsert_lead({"business_name": "Existing Co", "email": "dup@existing.example", "stage": "New", "score": 60})
        csv_text = (
            "business_name,email,phone,website,address,stage\n"
            "Existing Co,dup@existing.example,+901111111111,https://existing.example,Istanbul,New\n"
            "Fresh Steel Ltd,sales@freshsteel.example,+902120000000,freshsteel.example,Bursa,Interested\n"
            "Bad Mail Co,not-an-email,+902120000001,,Ankara,New\n"
            ",missing@name.example,,,Izmir,New\n"
        )
        st_p, prev = self._post("/api/leads/import-preview", {"raw_text": csv_text, "group_name": "Test Batch"})
        self.assertEqual(st_p, 200)
        self.assertEqual(prev["summary"]["total"], 4)
        self.assertEqual(prev["summary"]["ready"], 1)
        self.assertEqual(prev["summary"]["duplicates"], 1)
        self.assertEqual(prev["summary"]["invalid"], 2)

        st_c, com = self._post("/api/leads/import-commit", {"raw_text": csv_text, "group_name": "Test Batch"})
        self.assertEqual(st_c, 200)
        self.assertEqual(com["imported"], 1)
        self.assertTrue(any(l["business_name"] == "Fresh Steel Ltd" for l in com["leads"]))

    def test_findix365_license_prefix_and_inventory_token_masking(self):
        secret = "unit-test-secret-365"
        sig = hmac.new(secret.encode("utf-8"), b"FINDIX365-PRO-20", hashlib.sha256).hexdigest()[:12].upper()
        with patch.dict(os.environ, {"FINDIX365_LICENSE_SECRET": secret}):
            st_p, res_p = self._post("/api/plan/activate", {"license_key": f"FINDIX365-PRO-20-{sig}"})
        self.assertEqual(st_p, 200)
        self.assertEqual(res_p["plan"]["tier"], "pro")

        st_ch, ch_res = self._post("/api/inventory/channels", {"name": "Mask Store", "channel_type": "website"})
        self.assertEqual(st_ch, 200)
        raw_tok = ch_res["channel"]["webhook_token"]
        self.assertGreater(len(raw_tok), 12)
        # Subsequent inventory state read must mask the token
        listed = [c for c in ch_res["inventory"]["channels"] if c["slug"] == ch_res["channel"]["slug"]][0]
        self.assertNotEqual(listed["webhook_token"], raw_tok)

    def test_i18n_tr_en_dictionary_parity(self):
        root = Path(__file__).resolve().parent.parent
        node_script = (
            "const fs = require('fs'); const vm = require('vm');"
            "const ctx = { localStorage: { getItem: () => null, setItem: () => {} }, document: { documentElement: {} } };"
            "ctx.window = ctx; ctx.global = ctx;"
            "vm.runInNewContext(fs.readFileSync('src/web/static/i18n.js', 'utf8'), ctx);"
            "console.log(JSON.stringify(ctx.FindixI18n.checkParity()));"
        )
        proc = subprocess.run(["node", "-e", node_script], cwd=str(root), capture_output=True, text=True, check=True)
        parity = json.loads(proc.stdout.strip())
        self.assertEqual(parity["missingInTr"], [])
        self.assertEqual(parity["missingInEn"], [])


if __name__ == "__main__":
    unittest.main()
