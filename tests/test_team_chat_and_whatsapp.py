"""Unit, auto-grouping, command parser, and WhatsApp dispatch tests for internal Team Chat."""

from __future__ import annotations

import os
import tempfile
import unittest

from src.database.db_core import Database
from src.services.team_chat import (
    build_single_source_dispatch,
    parse_chat_command,
    provision_auto_groups,
    run_channel_health_check,
    validate_wa_group_link,
)


class TeamChatAndWhatsAppTests(unittest.TestCase):
    """Verify SQLite channels, auto-grouping, WhatsApp dispatch formatting, and diagnostics."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Database(db_path=os.path.join(self._tmp.name, "team_test.db"))
        self.profiles = {
            "Acme Group": {"display_name": "Acme Group"},
            "Northline Studio": {"display_name": "Northline Studio"},
        }

    def tearDown(self):
        self.db.close_connections()
        self._tmp.cleanup()

    def test_auto_group_provisioning_preserves_wa_link_and_adds_custom_department(self):
        sync1 = provision_auto_groups(self.db, profiles=self.profiles, active_company="Acme Group")
        self.assertGreaterEqual(sync1["synced_count"], 5)

        slugs = {c["slug"] for c in self.db.get_team_channels()}
        self.assertIn("general", slugs)
        self.assertIn("wa-dispatch", slugs)
        self.assertIn("ws-acme-group", slugs)
        self.assertIn("ws-northline-studio", slugs)
        self.assertIn("dept-sales-outreach", slugs)

        wa_url = "https://chat.whatsapp.com/AcmeFieldCrewInvite24"
        self.assertTrue(self.db.update_team_channel_wa_link("general", wa_url))

        ok, _msg, _usr = self.db.create_user(
            username="field_ops",
            password="Password123!",
            display_name="Field Coordinator",
            phone="+1 512 555 0190",
            department="Field Engineering",
        )
        self.assertTrue(ok)

        provision_auto_groups(self.db, profiles=self.profiles, active_company="Acme Group")
        channels = {c["slug"]: c for c in self.db.get_team_channels()}
        self.assertIn("dept-field-engineering", channels)
        self.assertEqual(channels["general"]["wa_group_link"], wa_url)
        self.assertIn("field_ops", channels["dept-field-engineering"]["members"])

    def test_command_parser_and_wa_group_link_validation(self):
        parsed = parse_chat_command("/task @emir_ops Deliver bronze samples due:2026-06-15 #high")
        self.assertTrue(parsed["is_task_cmd"])
        self.assertEqual(parsed["assignee"], "emir_ops")
        self.assertEqual(parsed["due_date"], "2026-06-15")
        self.assertEqual(parsed["priority"], "High")
        self.assertNotIn("#high", parsed["clean_title"])
        self.assertNotIn("due:2026-06-15", parsed["clean_title"])

        ok_empty, res_empty = validate_wa_group_link("")
        self.assertTrue(ok_empty)
        self.assertEqual(res_empty, "")

        ok_good, res_good = validate_wa_group_link("https://chat.whatsapp.com/GroupInviteKey24")
        self.assertTrue(ok_good)
        self.assertEqual(res_good, "https://chat.whatsapp.com/GroupInviteKey24")

        for bad in (
            "javascript:alert(1)",
            "http://chat.whatsapp.com/InsecureLink",
            "https://untrusted.example/chat",
        ):
            ok_bad, err_msg = validate_wa_group_link(bad)
            self.assertFalse(ok_bad, f"Expected rejection for {bad}")
            self.assertTrue(err_msg)

    def test_single_source_dispatch_builds_employee_and_group_payload(self):
        self.db.create_user(
            username="selim_sales",
            password="Password123!",
            display_name="Selim Sales",
            phone="+1 (512) 555-0188",
            department="Sales & Outreach",
        )
        provision_auto_groups(self.db, profiles=self.profiles, active_company="Acme Group")
        self.db.update_team_channel_wa_link("wa-dispatch", "https://chat.whatsapp.com/SalesTeamGroup99")
        ch = self.db.get_team_channel("wa-dispatch")

        dispatch = build_single_source_dispatch(
            self.db,
            channel=ch,
            sender_name="Workspace Lead",
            body="Prepare commercial quote for Beacon Architecture LLC",
            assignee="selim_sales",
            priority="High",
            due_date="2026-06-10",
            lead_name="Beacon Architecture LLC",
            task_id=42,
            company_name="Acme Group",
        )
        self.assertIn("Assignment #42 (High Priority)", dispatch["text"])
        self.assertIn("Selim Sales (@selim_sales)", dispatch["text"])
        self.assertIn("Beacon Architecture LLC", dispatch["text"])
        self.assertTrue(dispatch["employee_wa_url"].startswith("https://wa.me/15125550188?text="))
        self.assertTrue(dispatch["group_share_url"].startswith("https://api.whatsapp.com/send?text="))
        self.assertEqual(dispatch["wa_group_link"], "https://chat.whatsapp.com/SalesTeamGroup99")

    def test_channel_health_check_verifies_hat_and_cleans_probe(self):
        report = run_channel_health_check(self.db, profiles=self.profiles, active_company="Acme Group")
        self.assertTrue(report["ok"])
        self.assertEqual(len(report["checks"]), 4)
        self.assertTrue(all(c["ok"] for c in report["checks"]))
        self.assertEqual(self.db.get_team_messages("__diag_probe__"), [])


if __name__ == "__main__":
    unittest.main()
