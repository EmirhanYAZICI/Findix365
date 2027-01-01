"""Unit & HTTP tests for Google Search Console analytics and SEO Keyword Planner."""

from __future__ import annotations

import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import src.core.paths as paths_mod
from src.database.db_core import Database
from src.services.gsc_service import (
    build_google_service_account_jwt,
    export_gsc_csv,
    get_gsc_dashboard_summary,
    parse_gsc_csv_import,
    save_gsc_rows,
)
from src.services.keyword_planner import (
    classify_intent,
    delete_keyword_plan,
    export_keyword_plan_csv,
    list_keyword_plans,
)
from src.web.server import Findix24Server


class TestGscAndKeywords(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._orig = paths_mod.get_data_path
        tmp_dir = self._tmp.name
        paths_mod.get_data_path = lambda rel="": os.path.join(tmp_dir, rel)
        self.db = Database(os.path.join(tmp_dir, "test_seo.db"))
        self.srv = Findix24Server(target_db=self.db)

    def tearDown(self) -> None:
        self.srv.stop()
        paths_mod.get_data_path = self._orig
        self._tmp.cleanup()

    def test_gsc_csv_parsing_en_and_tr_and_aggregation(self) -> None:
        en_csv = "Top queries,Clicks,Impressions,CTR,Position\ncnc machine,120,2400,5.0%,4.2\nmodular office,80,1000,0.08,2.5\n"
        dim, rows = parse_gsc_csv_import(en_csv, "Queries.csv")
        self.assertEqual(dim, "query")
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["clicks"], 120)
        self.assertAlmostEqual(rows[1]["ctr"], 8.0, places=1)

        tr_csv = "Tarih;Tıklamalar;Gösterimler;TO;Konum\n2026-12-01;45;900;%5,00;6,4\n2026-12-02;55;1100;%5,00;5,2\n"
        dim_tr, rows_tr = parse_gsc_csv_import(tr_csv, "Tarih.csv")
        self.assertEqual(dim_tr, "date")
        self.assertEqual(rows_tr[1]["clicks"], 55)
        self.assertAlmostEqual(rows_tr[0]["position"], 6.4, places=1)

        save_gsc_rows(self.db, "sc-domain:acme.example", rows, source="csv")
        save_gsc_rows(self.db, "sc-domain:acme.example", rows_tr, source="csv")
        summary = get_gsc_dashboard_summary(self.db, "sc-domain:acme.example")
        self.assertEqual(summary["summary"]["clicks"], 100)
        self.assertEqual(summary["summary"]["impressions"], 2000)
        self.assertEqual(len(summary["queries"]), 2)
        self.assertEqual(len(summary["dates"]), 2)
        csv_out = export_gsc_csv(self.db, "sc-domain:acme.example")
        self.assertIn("cnc machine", csv_out)

    def test_gsc_api_fetch_and_http_import(self) -> None:
        fake_resp = MagicMock(status_code=200, text="{}")
        fake_resp.json.return_value = {
            "rows": [{"keys": ["2026-12-10"], "clicks": 32, "impressions": 640, "ctr": 0.05, "position": 3.8}]
        }
        with patch("requests.post", return_value=fake_resp):
            code, body = self.srv.handle_post("/api/gsc/fetch", {
                "property_url": "https://acme.example/",
                "access_token": "ya29.fake-token",
                "days": 14,
            })
            self.assertEqual(code, 200)
            self.assertTrue(body["ok"])
            self.assertGreaterEqual(body["saved_rows"], 5)

        fake_401 = MagicMock(status_code=401, text="Unauthorized")
        with patch("requests.post", return_value=fake_401):
            ec, eb = self.srv.handle_post("/api/gsc/fetch", {"property_url": "https://acme.example/", "access_token": "bad"})
            self.assertEqual(ec, 400)
            self.assertFalse(eb["ok"])
            self.assertIn("401", eb["error"])

    def test_gsc_service_account_rs256_and_oauth_refresh(self) -> None:
        import base64
        import json as _json

        def der_len(n: int) -> bytes:
            if n < 0x80:
                return bytes([n])
            b = n.to_bytes((n.bit_length() + 7) // 8, "big")
            return bytes([0x80 | len(b)]) + b

        def der_int(v: int) -> bytes:
            b = v.to_bytes(max(1, (v.bit_length() + 7) // 8), "big")
            if b[0] & 0x80:
                b = b"\x00" + b
            return b"\x02" + der_len(len(b)) + b

        def der_seq(items: list[bytes]) -> bytes:
            body = b"".join(items)
            return b"\x30" + der_len(len(body)) + body

        def is_prime(n: int) -> bool:
            if n % 2 == 0:
                return False
            d, r = n - 1, 0
            while d % 2 == 0:
                d //= 2
                r += 1
            for a in (2, 3, 5, 7, 11, 13, 17):
                x = pow(a, d, n)
                if x in (1, n - 1):
                    continue
                for _ in range(r - 1):
                    x = pow(x, 2, n)
                    if x == n - 1:
                        break
                else:
                    return False
            return True

        p = (1 << 512) + 1
        while not is_prime(p):
            p += 2
        q = (1 << 513) + 1
        while not is_prime(q):
            q += 2
        n = p * q
        e = 65537
        d = pow(e, -1, (p - 1) * (q - 1))
        pkcs1 = der_seq([der_int(0), der_int(n), der_int(e), der_int(d), der_int(p), der_int(q), der_int(d % (p - 1)), der_int(d % (q - 1)), der_int(pow(q, -1, p))])
        pkcs8 = der_seq([der_int(0), bytes.fromhex("300d06092a864886f70d0101010500"), b"\x04" + der_len(len(pkcs1)) + pkcs1])
        pem = "-----BEGIN PRIVATE KEY-----\n" + base64.encodebytes(pkcs8).decode("ascii") + "-----END PRIVATE KEY-----\n"

        jwt_tok = build_google_service_account_jwt("bot@acme-gsc.iam.gserviceaccount.com", pem, now_epoch=1798700000)
        self.assertEqual(len(jwt_tok.split(".")), 3)

        sa_json = _json.dumps({
            "type": "service_account",
            "client_email": "bot@acme-gsc.iam.gserviceaccount.com",
            "private_key": pem,
            "token_uri": "https://oauth2.googleapis.com/token",
        })
        c_code, c_body = self.srv.handle_post("/api/gsc/config", {
            "property_url": "sc-domain:acme.example",
            "auth_mode": "service_account",
            "service_account_json": sa_json,
        })
        self.assertEqual(c_code, 200)
        self.assertTrue(c_body["config"]["has_service_account"])
        self.assertEqual(c_body["config"]["service_account_email"], "bot@acme-gsc.iam.gserviceaccount.com")

        tok_resp = MagicMock(status_code=200, text="{}")
        tok_resp.json.return_value = {"access_token": "ya29.minted-from-sa"}
        gsc_resp = MagicMock(status_code=200, text="{}")
        gsc_resp.json.return_value = {"rows": [{"keys": ["2026-12-15"], "clicks": 44, "impressions": 880, "ctr": 0.05, "position": 2.9}]}

        def fake_post(url: str, **kwargs):
            if "oauth2.googleapis.com/token" in url:
                return tok_resp
            return gsc_resp

        with patch("requests.post", side_effect=fake_post):
            f_code, f_body = self.srv.handle_post("/api/gsc/fetch", {"days": 7})
            self.assertEqual(f_code, 200)
            self.assertTrue(f_body["ok"])
            self.assertGreaterEqual(f_body["saved_rows"], 5)

        # Reject untrusted/internal token_uri inside Service Account JSON (SSRF/JWT exfil guard)
        evil_sa = _json.dumps({
            "type": "service_account",
            "client_email": "bot@acme-gsc.iam.gserviceaccount.com",
            "private_key": pem,
            "token_uri": "http://127.0.0.1:9999/steal",
        })
        bad_code, bad_body = self.srv.handle_post("/api/gsc/fetch", {
            "property_url": "sc-domain:acme.example",
            "service_account_json": evil_sa,
            "days": 7,
        })
        self.assertEqual(bad_code, 400)
        self.assertFalse(bad_body["ok"])
        self.assertIn("token_uri", bad_body["error"])

    def test_keyword_planner_research_persistence_and_csv(self) -> None:
        self.assertEqual(classify_intent("cnc işleme fiyatı", "tr")[0], "transactional")
        self.assertEqual(classify_intent("en iyi hvac firma", "tr")[0], "commercial")
        self.assertEqual(classify_intent("what is seo geo", "en")[0], "informational")

        fake_sug = MagicMock(status_code=200)
        fake_sug.json.return_value = ["cnc", ["cnc işleme nedir", "cnc işleme fiyat", "en iyi cnc firması"]]
        with patch("requests.get", return_value=fake_sug), \
             patch("src.services.keyword_planner._fetch_pytrends", return_value=([{"date": "2026-06-01", "score": 60}, {"date": "2026-12-01", "score": 85}], [{"query": "5 eksen cnc", "growth": "+180%"}], "rising")):
            code, res = self.srv.handle_post("/api/keywords/research", {
                "seed": "cnc işleme",
                "country": "TR",
                "lang": "tr",
                "include_trends": True,
            })
            self.assertEqual(code, 200)
            self.assertTrue(res["ok"])
            self.assertEqual(res["trend_status"], "rising")
            self.assertGreaterEqual(res["counts"]["total"], 4)
            pid = res["plan_id"]

        plans = list_keyword_plans(self.db)
        self.assertEqual(len(plans), 1)
        csv_txt = export_keyword_plan_csv(self.db, pid)
        self.assertIn("5 eksen cnc", csv_txt)
        self.assertTrue(delete_keyword_plan(self.db, pid))
        self.assertEqual(len(list_keyword_plans(self.db)), 0)


if __name__ == "__main__":
    unittest.main()
