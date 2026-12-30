"""Security guards, PDF generation, WhatsApp formatting, UI imports, and repo hygiene tests."""

from __future__ import annotations

import os
import re
import tempfile
import unittest
from pathlib import Path

from src.services.ai_orchestrator import _extract_choice_content
from src.services.exporter import ExporterService, _sanitize_csv_cell, _sanitize_excel_cell
from src.services.pdf_factory import generate_competitor_pdf
from src.services.scraper import normalize_and_validate_url
from src.services.traffic_engine import traffic_engine
from src.services.whatsapp import wa_service
from src.ui.app import BusinessCRMApp, _decode_mime_header


class SecurityAndExportTests(unittest.TestCase):
    """Verify SSRF validation, CSV/Excel formula injection guards, PDF creation, and WhatsApp links."""

    def test_ssrf_url_validation_blocks_private_and_local_targets(self):
        self.assertEqual(normalize_and_validate_url("https://example.com/about"), "https://example.com/about")
        self.assertEqual(normalize_and_validate_url("example.org"), "https://example.org")
        for bad in (
            "http://127.0.0.1:8080/admin",
            "http://localhost/secret",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.5/internal",
            "file:///etc/passwd",
            "javascript:alert(1)",
        ):
            self.assertIsNone(normalize_and_validate_url(bad), f"Expected blocked URL: {bad}")

    def test_excel_and_csv_formula_injection_sanitization(self):
        self.assertTrue(_sanitize_excel_cell("=CMD|' /C calc'!A0").startswith("'="))
        self.assertTrue(_sanitize_csv_cell("+SUM(1,2)").startswith("'+"))
        self.assertTrue(_sanitize_csv_cell("-1+1").startswith("'-"))
        self.assertTrue(_sanitize_csv_cell("@HYPERLINK()").startswith("'@"))

        with tempfile.TemporaryDirectory() as tmp:
            xlsx_path = os.path.join(tmp, "leads.xlsx")
            csv_path = os.path.join(tmp, "ads.csv")
            ok_x, _ = ExporterService.export_to_excel(
                xlsx_path,
                [["=BAD()", "a@acme.example", "+1 555 0100"]],
                ["Business", "Email", "Phone"],
            )
            ok_c, _ = ExporterService.export_ads_csv(
                csv_path,
                [{"Email": "+EVIL@acme.example"}],
            )
            self.assertTrue(ok_x)
            self.assertTrue(ok_c)
            self.assertIn("'+EVIL@acme.example", Path(csv_path).read_text(encoding="utf-8"))

            crm_csv_path = os.path.join(tmp, "full_crm.csv")
            ok_full, _ = ExporterService.export_crm_csv(
                crm_csv_path,
                [["=HYPERLINK()", "hi@acme.example", "+1 555 0100"]],
                ["Business", "Email", "Phone"],
            )
            self.assertTrue(ok_full)
            self.assertIn("'=HYPERLINK()", Path(crm_csv_path).read_text(encoding="utf-8-sig"))

            json_path = os.path.join(tmp, "snap.json")
            ok_j, _ = ExporterService.export_crm_json(json_path, {"leads": [{"business_name": "Acme"}]})
            self.assertTrue(ok_j)
            self.assertIn("Acme", Path(json_path).read_text(encoding="utf-8"))

            vcf_path = os.path.join(tmp, "contacts.vcf")
            ok_v, _ = ExporterService.export_contacts_vcf(
                vcf_path,
                [{"business_name": "Acme; Co", "email": "hi@acme.example", "phone": "+1 555 0100", "stage": "Won"}],
            )
            self.assertTrue(ok_v)
            vcf_text = Path(vcf_path).read_text(encoding="utf-8")
            self.assertIn("BEGIN:VCARD", vcf_text)
            self.assertIn("ORG:Acme\\; Co", vcf_text)

    def test_pdf_factory_generates_competitor_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = os.path.join(tmp, "competitor_report.pdf")
            items = [
                {
                    "company": "Northline Interiors",
                    "rating": 4.8,
                    "review_count": 42,
                    "address": "410 Congress Ave, Austin",
                    "website": "https://northline.example",
                    "strengths": ["Fast mobile load", "Schema JSON-LD"],
                    "weaknesses": ["Missing llms.txt"],
                }
            ]
            prof = {"display_name": "Acme Demo Group", "website": "https://acme.example"}
            ok = generate_competitor_pdf(items, "Austin", prof, pdf_path)
            self.assertTrue(ok)
            self.assertGreater(os.path.getsize(pdf_path), 1000)

    def test_cms_ai_whatsapp_and_desktop_imports(self):
        cms = traffic_engine.detect_cms('<meta name="generator" content="WordPress 6.6" /><div>wp-content</div>')
        self.assertTrue(cms["is_wordpress"])

        msg_txt, err = _extract_choice_content({"choices": [{"message": {"content": "Actionable insight"}}]})
        self.assertEqual(msg_txt, "Actionable insight")
        self.assertIsNone(err)

        digits = wa_service.clean_phone("(555) 123-4567")
        self.assertTrue(digits and digits.endswith("5551234567"))
        url = wa_service.build_url(digits, wa_service.build_message("Acme Studio"))
        self.assertIn("https://wa.me/", url)

        self.assertTrue(callable(BusinessCRMApp))
        self.assertEqual(_decode_mime_header("Hello World"), "Hello World")


class RepositoryHygieneTests(unittest.TestCase):
    """Ensure source files stay free of secrets, emojis, invisible marks, and personal brands."""

    def test_source_tree_has_no_watermarks_emojis_or_leaked_tokens(self):
        root = Path(__file__).resolve().parent.parent
        emoji_re = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
        zw_re = re.compile(r"[\u200b-\u200d\ufeff]")
        key_prefix = "sk-" + "or-v1-"
        banned_words = (
            "viz" + "yon",
            "yazici" + "oglu",
            "som" + "ine",
            key_prefix,
        )

        scanned = 0
        for sub in ("src", "assets"):
            base = root / sub
            if not base.exists():
                continue
            for p in base.rglob("*"):
                if p.suffix.lower() not in (".py", ".js", ".html", ".css", ".md"):
                    continue
                txt = p.read_text(encoding="utf-8", errors="replace")
                scanned += 1
                self.assertIsNone(emoji_re.search(txt), f"Emoji found in {p}")
                self.assertIsNone(zw_re.search(txt), f"Invisible Unicode mark found in {p}")
                low = txt.lower()
                for bw in banned_words:
                    self.assertNotIn(bw, low, f"Disallowed literal '{bw}' found in {p}")
        self.assertGreater(scanned, 10)


if __name__ == "__main__":
    unittest.main()
