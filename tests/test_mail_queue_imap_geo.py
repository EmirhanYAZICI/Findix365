"""Outbox drip queue, spam risk analysis, IMAP parsing, and GEO audit tests."""

from __future__ import annotations

import os
import tempfile
import unittest
from email.message import EmailMessage
from unittest.mock import patch

from src.database.db_core import Database
from src.services.imap_service import (
    ImapService,
    classify_incoming_headers,
    decode_mime_header_safe,
    detect_imap_host,
)
from src.services.outbox_queue import (
    OutboxQueueManager,
    analyze_spam_risk,
    calculate_delivery_plan,
)
from src.services.seo_engine import seo_engine


class _FakeHttpResponse:
    def __init__(self, text: str, status_code: int = 200, url: str = "https://acme.example"):
        self.text = text
        self.status_code = status_code
        self.url = url
        self.headers = {"Content-Type": "text/html; charset=utf-8"}


class OutboxQueueAndSpamTests(unittest.TestCase):
    """Test anti-spam scoring, queue lifecycle, preview, and .eml draft generation."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Database(db_path=os.path.join(self._tmp.name, "queue_test.db"))
        self.mgr = OutboxQueueManager(target_db=self.db)

    def tearDown(self):
        self.db.close_connections()
        self._tmp.cleanup()

    def test_spam_risk_detects_risky_versus_clean_copy(self):
        clean = analyze_spam_risk(
            "Architectural partnership inquiry for Austin projects",
            "Hello team, we supply certified modular acoustic systems for commercial offices. Happy to share specs on request.",
        )
        risky = analyze_spam_risk(
            "FREE MONEY URGENT BUY NOW ACT FAST!!!",
            "100% FREE GUARANTEED WINNER CLICK HERE https://a.example https://b.example https://c.example https://d.example https://e.example",
        )
        self.assertLess(clean["risk_score"], 35)
        self.assertEqual(clean["level"], "Low")
        self.assertGreater(risky["risk_score"], clean["risk_score"])

    def test_delivery_plan_calculation(self):
        plan = calculate_delivery_plan(70, 40, 80, 15, 35)
        self.assertEqual(plan["days_needed"], 2)
        self.assertGreater(plan["pace_per_hour"], 0)

    def test_enqueue_preview_eml_and_manual_completion(self):
        self.db.upsert_lead({"business_name": "Harbor Interiors", "email": "bids@harbor.example", "stage": "New", "score": 85})
        enq = self.mgr.enqueue_targets(
            {
                "targets": [{"business_name": "Harbor Interiors", "email": "bids@harbor.example"}],
                "subject": "Collaboration Proposal",
                "text": "Hello {business_name}, sharing our latest commercial catalog.",
                "force": True,
            }
        )
        self.assertEqual(enq["added_report"]["added"], 1)

        prev = self.mgr.prepare_item_preview()
        self.assertIsNotNone(prev)
        self.assertIn("Harbor Interiors", prev["text"])

        import email
        eml_res = self.mgr.build_eml_draft_bytes(item_id=prev["id"])
        self.assertIsNotNone(eml_res)
        fname, eml_bytes = eml_res
        self.assertTrue(fname.endswith(".eml"))
        parsed_eml = email.message_from_bytes(eml_bytes)
        decoded_body = " ".join(
            p.get_payload(decode=True).decode("utf-8", errors="ignore")
            for p in parsed_eml.walk()
            if p.get_payload(decode=True)
        )
        self.assertIn("Harbor Interiors", decoded_body)

        done_res = self.mgr.mark_item_manual_done(prev["id"], action="sent")
        self.assertEqual(done_res["queue"]["counts"]["sent"], 1)
        self.assertGreaterEqual(self.db.clear_queue(only_completed=True), 1)


class ImapAndGeoTests(unittest.TestCase):
    """Test IMAP host inference, MIME decoding, bounce classification, and GEO audit."""

    def test_imap_host_detection_and_mime_decode(self):
        self.assertEqual(detect_imap_host("team@gmail.com"), "imap.gmail.com")
        self.assertEqual(detect_imap_host("sales@acme.example", smtp_host="smtp.acme.example"), "imap.acme.example")
        self.assertIn("Proposal", decode_mime_header_safe("=?utf-8?B?UHJvcG9zYWwgVXBkYXRl?="))

    def test_bounce_classification_marks_dsn_messages(self):
        kind = classify_incoming_headers(
            from_hdr="MAILER-DAEMON@mx.example",
            subject_hdr="Undelivered Mail Returned to Sender",
            auto_submitted="auto-replied",
        )
        self.assertEqual(kind, "bounce")

        rkind = classify_incoming_headers(
            from_hdr="buyer@acme.example",
            subject_hdr="Re: Commercial Catalog Request",
        )
        self.assertEqual(rkind, "human_reply")

    def test_geo_readiness_audit_parses_schema_and_headings(self):
        sample_html = """<!DOCTYPE html>
        <html lang="en">
        <head>
          <title>Acme Architectural Systems — Commercial Panels</title>
          <meta name="description" content="Certified acoustic panels and modular wall systems for commercial architects." />
          <script type="application/ld+json">{"@context":"https://schema.org","@type":"Organization","name":"Acme Systems"}</script>
        </head>
        <body>
          <h1>What makes Acme acoustic panels ideal for commercial offices?</h1>
          <p>Our Class-A acoustic panels reduce reverberation by 35 dB across conference rooms and lobbies.</p>
          <h2>Technical Specifications &amp; Lead Times</h2>
          <p>Standard orders ship within 10 business days across North America and Europe.</p>
        </body>
        </html>"""

        with patch("src.services.seo_engine.requests.get", return_value=_FakeHttpResponse(sample_html)):
            res = seo_engine.analyze_geo_readiness("https://acme.example", prefetched_resp=_FakeHttpResponse(sample_html), elapsed_ms=120)
        self.assertIn("geo_score", res)
        self.assertGreater(res["geo_score"], 0)
        self.assertIn("grade", res)


if __name__ == "__main__":
    unittest.main()
