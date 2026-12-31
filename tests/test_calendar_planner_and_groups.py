"""Tests for SQLite calendar workflow links, planner positions, groups, and Team Chat task sync."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
import urllib.request

from src.database.db_core import Database
from src.web.server import Findix24Server


class CalendarPlannerAndGroupsTests(unittest.TestCase):
    """Verify persistent task_links arrows, node positions, groups, and HTTP endpoints."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = Database(db_path=os.path.join(self._tmp.name, "planner_test.db"))

    def tearDown(self):
        self.db.close_connections()
        self._tmp.cleanup()

    def test_task_links_crud_validation_and_cascade_delete(self):
        t1 = self.db.add_task(
            title="Prepare quote",
            company="Acme Systems",
            due_date="2026-12-24",
            priority="High",
            owner_user="alice",
            group_name="Sales & Outreach",
            lead_name="Northline Automation",
            pos_x=60,
            pos_y=80,
        )
        t2 = self.db.add_task(
            title="Schedule site survey",
            company="Acme Systems",
            due_date="2026-12-24",
            priority="Normal",
            owner_user="bob",
            group_name="Operations & Dispatch",
            lead_name="Northline Automation",
        )
        self.assertIsNotNone(t1)
        self.assertIsNotNone(t2)

        # Self-loop and non-existent target must fail
        self.assertIsNone(self.db.add_task_link(t1, t1, "next"))
        self.assertIsNone(self.db.add_task_link(t1, 99999, "blocks"))

        ln = self.db.add_task_link(t1, t2, "blocks", "After quote")
        self.assertIsNotNone(ln)
        self.assertEqual(ln["link_type"], "blocks")
        self.assertEqual(ln["label"], "After quote")

        # Duplicate pair updates cleanly instead of duplicating
        ln2 = self.db.add_task_link(t1, t2, "handoff", "Hand to field")
        self.assertEqual(ln["id"], ln2["id"])
        self.assertEqual(ln2["link_type"], "handoff")
        self.assertEqual(len(self.db.get_task_links()), 1)

        # Batch position persistence & bounds clamping
        updated = self.db.save_task_positions([
            {"id": t1, "pos_x": 120.5, "pos_y": 240.0},
            {"id": t2, "pos_x": 450.0, "pos_y": -10.0},
        ])
        self.assertEqual(updated, 2)
        by_id = {t["id"]: t for t in self.db.get_tasks("All")}
        self.assertAlmostEqual(by_id[t1]["pos_x"], 120.5)
        self.assertAlmostEqual(by_id[t2]["pos_y"], 0.0)

        # Partial update
        self.assertTrue(self.db.update_task(t2, owner_user="carol", group_name="Field Crew", priority="High"))
        by_id = {t["id"]: t for t in self.db.get_tasks("All")}
        self.assertEqual(by_id[t2]["owner_user"], "carol")
        self.assertEqual(by_id[t2]["group_name"], "Field Crew")
        self.assertEqual(by_id[t2]["priority"], "High")

        # Deleting a task removes dangling arrows
        self.assertTrue(self.db.delete_task(t1))
        self.assertEqual(len(self.db.get_task_links()), 0)

    def test_http_planner_endpoints_and_team_chat_group_sync(self):
        srv = Findix24Server(target_db=self.db)
        port = srv.start(host="127.0.0.1", port=0)
        base = f"http://127.0.0.1:{port}"

        def post(path, payload):
            req = urllib.request.Request(
                base + path,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))

        try:
            bs = json.loads(urllib.request.urlopen(base + "/api/bootstrap", timeout=5).read().decode("utf-8"))
            self.assertIn("task_links", bs)
            for pval in (bs.get("profiles") or {}).values():
                self.assertIn("has_custom_logo", pval)

            # Create a custom group channel
            st_ch, ch_res = post("/api/team/channels", {"name": "Site Crew", "kind": "custom"})
            self.assertEqual(st_ch, 200)
            slug = ch_res["channel"]["slug"]

            # Send a /task command inside that group — must sync into tasks with group_name!
            st_send, send_res = post(
                "/api/team/send",
                {
                    "channel_slug": slug,
                    "body": "/task @emir_field Inspect flue piping due:2026-12-24 #high",
                    "lead_name": "Harborview Logistics",
                },
            )
            self.assertEqual(st_send, 200)
            t1_id = send_res["task_id"]
            self.assertIsNotNone(t1_id)
            t1_row = next(t for t in send_res["tasks"] if t["id"] == t1_id)
            self.assertEqual(t1_row["group_name"], "Site Crew")
            self.assertEqual(t1_row["lead_name"], "Harborview Logistics")
            self.assertEqual(t1_row["owner_user"], "emir_field")

            # Add second step via /api/tasks and link them via /api/tasks/links
            _, t2_res = post("/api/tasks", {
                "title": "Send final handover report",
                "due_date": "2026-12-24",
                "owner_user": "alex_pm",
                "group_name": "Site Crew",
                "lead_name": "Harborview Logistics",
                "pos_x": 380,
                "pos_y": 60,
            })
            t2_id = t2_res["task_id"]

            _, ln_res = post("/api/tasks/links", {"from_task_id": t1_id, "to_task_id": t2_id, "link_type": "next"})
            self.assertEqual(len(ln_res["task_links"]), 1)
            link_id = ln_res["task_links"][0]["id"]

            # Save dragged layout
            _, lay_res = post("/api/tasks/layout", {"positions": [{"id": t1_id, "pos_x": 64, "pos_y": 90}]})
            self.assertEqual(lay_res["updated"], 1)

            # Delete link
            _, del_res = post("/api/tasks/links/delete", {"id": link_id})
            self.assertEqual(len(del_res["task_links"]), 0)

            # Verify team health check passes cleanly
            _, hc_res = post("/api/team/health-check", {"channel_slug": slug})
            self.assertTrue(hc_res["ok"])
        finally:
            srv.stop()


if __name__ == "__main__":
    unittest.main()
