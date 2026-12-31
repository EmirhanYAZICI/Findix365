"""Tests for admin email allowlist, 6-digit OTP verification, Roundcube preset, and 100-lead group export/queue."""

from __future__ import annotations

import json
import os
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch
import urllib.error
import urllib.request

from src.database.db_core import Database
from src.services.mailer import MAIL_PROVIDER_PRESETS, send_verification_code_email
from src.web.server import Findix24Server


class EmailOtpRoundcubeAndBatchTests(unittest.TestCase):
    """Verify allowlisted OTP login, Roundcube preset/SMTP send, and 100-lead Ankara machinery pipeline."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = Database(db_path=os.path.join(self._tmp.name, "otp_batch.db"))

    def tearDown(self):
        self.db.close_connections()
        self._tmp.cleanup()

    def test_allowlist_otp_hash_bruteforce_single_use_and_revoke(self):
        # Unlisted email rejected
        ok_u, msg_u, code_u = self.db.create_email_verification_code("stranger@example.com")
        self.assertFalse(ok_u)
        self.assertTrue(msg_u.startswith("UNAUTHORIZED_EMAIL:"))
        self.assertIsNone(code_u)

        # Admin authorizes employee email
        ok_a, _, item = self.db.add_authorized_email(
            email="ayse.satis@company.example",
            display_name="Ayse Satis",
            department="Sales",
            role="member",
            invited_by="admin",
        )
        self.assertTrue(ok_a)
        self.assertEqual(item["status"], "pending")

        # Generate OTP and confirm plaintext code is NOT stored in SQLite
        ok_c, _, code = self.db.create_email_verification_code("ayse.satis@company.example", cooldown_seconds=30)
        self.assertTrue(ok_c)
        self.assertEqual(len(code), 6)
        self.assertTrue(code.isdigit())
        with self.db._get_connection() as conn:
            row = conn.execute("SELECT code_hash FROM email_verification_codes WHERE email='ayse.satis@company.example'").fetchone()
            self.assertNotIn(code, row["code_hash"])

        # Cooldown blocks immediate re-request
        ok_cd, msg_cd, _ = self.db.create_email_verification_code("ayse.satis@company.example", cooldown_seconds=30)
        self.assertFalse(ok_cd)
        self.assertTrue(msg_cd.startswith("COOLDOWN:"))

        # Wrong code fails
        ok_bad, _, _ = self.db.verify_email_code("ayse.satis@company.example", "000000" if code != "000000" else "111111")
        self.assertFalse(ok_bad)

        # Right code succeeds once, marks verified, auto-provisions operator!
        ok_v, _, usr = self.db.verify_email_code("ayse.satis@company.example", code)
        self.assertTrue(ok_v)
        self.assertEqual(usr["email"], "ayse.satis@company.example")
        self.assertEqual(usr["department"], "Sales")
        self.assertEqual(usr["email_verified"], 1)

        # Reuse of same single-use code rejected
        ok_re, _, _ = self.db.verify_email_code("ayse.satis@company.example", code)
        self.assertFalse(ok_re)

        # Brute-force lock after 5 bad guesses
        ok_c2, _, code2 = self.db.create_email_verification_code("ayse.satis@company.example", cooldown_seconds=0)
        self.assertTrue(ok_c2)
        wrong = "999999" if code2 != "999999" else "888888"
        for _ in range(5):
            ok_w, _, _ = self.db.verify_email_code("ayse.satis@company.example", wrong)
            self.assertFalse(ok_w)
        ok_locked, _, _ = self.db.verify_email_code("ayse.satis@company.example", code2)
        self.assertFalse(ok_locked)

        # Revoking kills active sessions and disables user
        tok = self.db.create_session(usr["username"])
        self.assertIsNotNone(self.db.validate_session(tok))
        ok_rv, _, _ = self.db.set_authorized_email_status("ayse.satis@company.example", "revoked")
        self.assertTrue(ok_rv)
        self.assertIsNone(self.db.validate_session(tok))

    def test_roundcube_preset_and_smtp_otp_delivery(self):
        self.assertIn("roundcube", MAIL_PROVIDER_PRESETS)
        self.assertEqual(MAIL_PROVIDER_PRESETS["roundcube"]["smtp_port"], 465)
        self.assertEqual(MAIL_PROVIDER_PRESETS["roundcube"]["imap_port"], 993)

        # Missing credentials reports honest SMTP_NOT_CONFIGURED
        ok_miss, msg_miss = send_verification_code_email("u@example.com", "123456", "Acme", profile={"smtp_email": "", "smtp_password": ""})
        self.assertFalse(ok_miss)
        self.assertIn("SMTP_NOT_CONFIGURED", msg_miss)

        # Mocked Roundcube SSL SMTP delivery succeeds
        with patch("src.services.mailer.smtplib.SMTP_SSL") as mock_ssl:
            ctx = MagicMock()
            mock_ssl.return_value.__enter__.return_value = ctx
            ok_sent, _ = send_verification_code_email(
                "member@mycompany.example",
                "654321",
                "MyCompany",
                profile={
                    "smtp_email": "info@mycompany.example",
                    "smtp_password": "secret-mailbox-password",
                    "smtp_host": "mail.mycompany.example",
                    "smtp_port": 465,
                },
            )
            self.assertTrue(ok_sent)
            ctx.login.assert_called_once()
            ctx.sendmail.assert_called_once()

    def test_100_ankara_machinery_group_export_and_email_only_http(self):
        # Seed 100 Ankara Machinery leads + 2 unrelated leads
        t0 = time.perf_counter()
        batch = [
            {
                "business_name": f"Ankara Makina {i:03d} Ltd.",
                "email": f"satis{i:03d}@ankaramakina{i:03d}.example",
                "phone": f"+90 312 555 {1000 + i}",
                "website": f"https://ankaramakina{i:03d}.example",
                "address": f"OSTIM OSB {i}. Cadde, Ankara",
                "group_name": "Ankara Makina",
                "stage": "New",
                "score": 65 + (i % 30),
                "source": "Overpass",
            }
            for i in range(1, 101)
        ]
        batch.append({"business_name": "Other Firm A", "email": "a@other.example", "group_name": "Izmir Mobilya", "stage": "New"})
        batch.append({"business_name": "Other Firm B", "email": "b@other.example", "group_name": "Izmir Mobilya", "stage": "New"})
        saved = self.db.upsert_leads_batch(batch)
        write_ms = (time.perf_counter() - t0) * 1000
        self.assertEqual(saved, 102)
        self.assertLess(write_ms, 3000)

        srv = Findix24Server(target_db=self.db)
        port = srv.start(host="127.0.0.1", port=0)
        base = f"http://127.0.0.1:{port}"
        try:
            # Group-filtered CSV export contains ONLY 100 Ankara Makina rows (+1 header = 101 lines)
            t1 = time.perf_counter()
            csv_bytes = urllib.request.urlopen(base + "/api/export/crm.csv?group=Ankara%20Makina", timeout=10).read()
            csv_ms = (time.perf_counter() - t1) * 1000
            csv_lines = [ln for ln in csv_bytes.decode("utf-8-sig").splitlines() if ln.strip()]
            self.assertEqual(len(csv_lines), 101)
            self.assertNotIn("Other Firm A", csv_bytes.decode("utf-8-sig"))

            # Group-filtered XLSX export succeeds and returns valid zip/xlsx bytes
            t2 = time.perf_counter()
            xlsx_bytes = urllib.request.urlopen(base + "/api/export/crm.xlsx?group=Ankara%20Makina", timeout=10).read()
            xlsx_ms = (time.perf_counter() - t2) * 1000
            self.assertTrue(xlsx_bytes[:2] == b"PK")

            # Verify email-only mode blocks open signup
            req_mode = urllib.request.Request(
                base + "/api/auth/email-mode",
                data=json.dumps({"enabled": True}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            urllib.request.urlopen(req_mode, timeout=5).read()
            req_reg = urllib.request.Request(
                base + "/api/auth/register",
                data=json.dumps({"username": "intruder", "password": "Password123"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx_err:
                urllib.request.urlopen(req_reg, timeout=5)
            self.assertEqual(ctx_err.exception.code, 403)

            print(f"\nBATCH_100_BENCH: upsert_102={write_ms:.1f}ms csv_100={csv_ms:.1f}ms xlsx_100={xlsx_ms:.1f}ms xlsx_bytes={len(xlsx_bytes)}")
        finally:
            srv.stop()


if __name__ == "__main__":
    unittest.main()
