"""Core configuration, path resolution, SQLite WAL database, and lead scoring tests."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.core import config as app_config
from src.core.paths import get_data_path, get_resource_path
from src.database.db_core import Database
from src.services.lead_scoring import calculate_lead_score, lead_label


class PathsAndEnvConfigTests(unittest.TestCase):
    """Verify frozen/dev path separation and environment-based company profiles."""

    def test_resource_and_data_paths_separate_in_frozen_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_meipass = os.path.join(tmp, "_internal")
            fake_exe_dir = os.path.join(tmp, "app_dist")
            os.makedirs(fake_meipass, exist_ok=True)
            os.makedirs(fake_exe_dir, exist_ok=True)
            fake_exe = os.path.join(fake_exe_dir, "Findix24.exe")

            with patch.object(sys, "frozen", True, create=True), \
                 patch.object(sys, "_MEIPASS", fake_meipass, create=True), \
                 patch.object(sys, "executable", fake_exe):
                res_path = Path(get_resource_path("assets/fonts/DejaVuSans.ttf"))
                dat_path = Path(get_data_path("logs/crm_database.db"))

            self.assertEqual(res_path, Path(fake_meipass) / "assets/fonts/DejaVuSans.ttf")
            self.assertEqual(dat_path, Path(fake_exe_dir) / "logs/crm_database.db")

    def test_build_profile_uses_env_and_safe_port_parsing(self):
        self.assertEqual(app_config._safe_int("587", 465), 587)
        self.assertEqual(app_config._safe_int("not-a-port", 465), 465)

        fake_env = {
            "COMPANY_1_DISPLAY_NAME": "Demo Alpha Corp",
            "COMPANY_1_SMTP_EMAIL": "sales@alpha.example",
            "COMPANY_1_SMTP_PORT": "587",
            "COMPANY_1_COLOR": "#123456",
        }
        with patch.dict(os.environ, fake_env, clear=False):
            prof = app_config._build_profile("COMPANY_1", "Fallback Name", "Fallback Sig")
        self.assertEqual(prof["display_name"], "Demo Alpha Corp")
        self.assertEqual(prof["smtp_email"], "sales@alpha.example")
        self.assertEqual(prof["smtp_port"], 587)
        self.assertEqual(prof["color"], "#123456")


class DatabaseRegressionTests(unittest.TestCase):
    """Verify SQLite WAL operations, CRM timeline, tasks, and cooldown queue checks."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Database(db_path=os.path.join(self._tmp.name, "test_findix24.db"))

    def tearDown(self):
        self._tmp.cleanup()

    def test_upsert_crm_stage_timeline_and_delete(self):
        self.db.upsert_lead(
            {
                "business_name": "Acme Architecture LLC",
                "phone": "+1 555 0100",
                "email": "hello@acme.example",
                "website": "https://acme.example",
                "rating": 4.9,
                "address": "100 Main St",
                "score": 92,
                "group_name": "Architects",
                "notes": "Initial import",
                "stage": "New",
                "company": "Company 1",
                "lat": 30.2672,
                "lng": -97.7431,
            }
        )
        leads = self.db.get_leads()
        self.assertEqual(len(leads), 1)
        self.assertEqual(leads[0]["business_name"], "Acme Architecture LLC")

        self.db.update_crm_stage("Acme Architecture LLC", "Proposal Sent")
        self.db.log_timeline("Acme Architecture LLC", "STAGE_CHANGE", "Sent architecture proposal")
        leads = self.db.get_leads()
        self.assertEqual(leads[0]["stage"], "Proposal Sent")

        tl = self.db.get_timeline("Acme Architecture LLC")
        self.assertTrue(any("proposal" in row["detail"].lower() for row in tl))

        self.db.delete_lead("Acme Architecture LLC")
        self.assertEqual(self.db.get_leads(), [])

    def test_tasks_and_campaign_log_lifecycle(self):
        tid = self.db.add_task("Call Northline Studio", company="Northline Studio", due_date="2026-05-01", priority="High")
        self.assertIsNotNone(tid)
        self.assertEqual(self.db.open_task_count(), 1)

        self.db.update_task_status(tid, "Completed")
        self.assertEqual(self.db.open_task_count(), 0)
        self.assertEqual(len(self.db.get_tasks("Completed")), 1)
        self.assertTrue(self.db.delete_task(tid))
        self.assertEqual(self.db.get_tasks("All"), [])

        self.db.add_campaign_log("Northline Studio", "team@northline.example", "MAIL", "SENT", "Company 1")
        self.assertEqual(self.db.sent_today_count(), 1)

    def test_enqueue_respects_cooldown_and_force_override(self):
        self.db.upsert_lead({"business_name": "Beacon Labs", "email": "contact@beacon.example", "stage": "New", "score": 80})
        self.db.mark_email_sent("Beacon Labs")

        skipped_res = self.db.enqueue_mail_batch(
            [{"business_name": "Beacon Labs", "email": "contact@beacon.example"}],
            cooldown_days=7,
            force=False,
        )
        self.assertEqual(skipped_res["added"], 0)
        self.assertEqual(skipped_res["skipped_cooldown"], 1)

        forced_res = self.db.enqueue_mail_batch(
            [{"business_name": "Beacon Labs", "email": "contact@beacon.example"}],
            cooldown_days=7,
            force=True,
        )
        self.assertEqual(forced_res["added"], 1)

    def test_lead_scoring_tiers(self):
        hot = calculate_lead_score(4.8, "info@acme.example", "+1 555 0100", "https://acme.example")
        cold = calculate_lead_score(0, "", "", "")
        self.assertGreaterEqual(hot, 70)
        self.assertEqual(lead_label(hot), "Hot")
        self.assertEqual(lead_label(cold), "Cold")

    def test_local_operator_auth_sessions_hot_backup_and_health(self):
        ok, msg, u = self.db.create_user("lead_ops", "Secret#2026", display_name="Lead Ops", email="ops@acme.example")
        self.assertTrue(ok, msg)
        self.assertEqual(u["role"], "admin")

        dup_ok, _, _ = self.db.create_user("lead_ops", "Secret#2026")
        self.assertFalse(dup_ok)

        auth_ok, signed = self.db.authenticate_user("lead_ops", "Secret#2026")
        self.assertTrue(auth_ok)
        self.assertEqual(signed["username"], "lead_ops")

        bad_ok, _ = self.db.authenticate_user("lead_ops", "WrongPassword")
        self.assertFalse(bad_ok)

        token = self.db.create_session("lead_ops")
        resolved = self.db.validate_session(token)
        self.assertIsNotNone(resolved)
        self.assertEqual(resolved["username"], "lead_ops")

        chg_ok, _ = self.db.change_user_password("lead_ops", "Secret#2026", "NewSecret#2026")
        self.assertTrue(chg_ok)
        self.assertIsNone(self.db.validate_session(token))
        reauth_ok, _ = self.db.authenticate_user("lead_ops", "NewSecret#2026")
        self.assertTrue(reauth_ok)

        self.db.upsert_lead({"business_name": "Backup Check Co", "email": "hi@backup.example", "owner_user": "lead_ops", "tags": "vip", "estimated_value": 24000})
        bak_path = os.path.join(self._tmp.name, "snapshot.db")
        b_ok, _ = self.db.create_backup(bak_path)
        self.assertTrue(b_ok)
        self.assertGreater(os.path.getsize(bak_path), 4096)

        health = self.db.get_db_health()
        self.assertTrue(health["ok"])
        self.assertEqual(health["journal_mode"], "wal")
        self.assertEqual(health["tables"]["users"], 1)
        self.assertEqual(health["tables"]["leads"], 1)


if __name__ == "__main__":
    unittest.main()
