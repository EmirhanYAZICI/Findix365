"""OpenFreeMap territory bridge, email templates, spintax, and MIME mailer tests."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from src.services.mailer import MailerService
from src.services.map_server import (
    OPENFREEMAP_STYLES,
    LocalMapServer,
    compute_nearest_route,
)
from src.services.templates import (
    SECTOR_TEMPLATES,
    analyze_recipient_email,
    apply_spintax,
    build_plain_text_template,
    render_html_template,
)


class OpenFreeMapAndRouteTests(unittest.TestCase):
    """Verify MapLibre OpenFreeMap styles, nearest-neighbor route, and GeoJSON state."""

    def test_styles_nearest_route_and_payload(self):
        self.assertIn("liberty", OPENFREEMAP_STYLES)
        self.assertIn("positron", OPENFREEMAP_STYLES)

        pts = [
            {"name": "Alpha Studio", "lat": 30.2672, "lng": -97.7431},
            {"name": "Gamma Builders", "lat": 30.4021, "lng": -97.7253},
            {"name": "Beta Interiors", "lat": 30.2711, "lng": -97.7410},
        ]
        ordered, total_km = compute_nearest_route(pts)
        self.assertEqual(len(ordered), 3)
        self.assertGreater(total_km, 0)
        self.assertEqual(ordered[1]["name"], "Beta Interiors")

        srv = LocalMapServer()
        srv.set_scrape_points(pts)
        srv.set_focus("Beta Interiors", lat=30.2711, lng=-97.7410)
        payload = srv.build_state_payload(mode="scrape")
        self.assertEqual(payload["focus"]["name"], "Beta Interiors")
        self.assertEqual(len(payload["geojson"]["features"]), 3)


class TemplatesAndMailerTests(unittest.TestCase):
    """Verify English sector templates, XSS HTML escaping, spintax, and MIME preparation."""

    def test_all_sector_templates_present_and_rendered_safely(self):
        expected_keys = {
            "architecture",
            "construction",
            "hospitality",
            "restaurant",
            "real_estate",
            "general",
            "followup",
            "competitor_switch",
        }
        self.assertTrue(expected_keys.issubset(set(SECTOR_TEMPLATES.keys())))

        prof = {
            "display_name": "Northline Systems",
            "smtp_email": "hello@northline.example",
            "website": "https://northline.example",
            "phone": "+1 555 0140",
            "color": "#0f4fb8",
            "signature_title": "B2B Partnerships",
            "signature_text": "Best regards,\nNorthline Team",
        }
        html_out = render_html_template(
            'A & B <script>alert("xss")</script>',
            SECTOR_TEMPLATES["architecture"],
            profile=prof,
            mail_format="clean_logo",
        )
        self.assertIsNotNone(html_out)
        self.assertNotIn("<script>alert", html_out)
        self.assertIn("&lt;script&gt;", html_out)

        plain_out = build_plain_text_template("Acme Architects", SECTOR_TEMPLATES["construction"], profile=prof)
        self.assertIn("Acme Architects", plain_out)
        self.assertIn("Northline", plain_out)

    def test_spintax_and_recipient_analysis(self):
        for _ in range(10):
            choice = apply_spintax("{Hello|Greetings} {team|partners}")
            self.assertIn(choice.split()[0], ("Hello", "Greetings"))

        info = analyze_recipient_email("projects@studio.example", business_name="Beacon Architecture", query="architecture")
        self.assertEqual(info["domain"], "studio.example")
        self.assertTrue(info["greeting"])

    def test_prepare_email_inline_logo_and_utf8_headers(self):
        mailer = MailerService()
        msg = mailer.prepare_email(
            business_name="Studio Nord",
            email_addr="bids@studionord.example",
            query="architecture",
            sender="sales@acme.example",
            mail_format="clean_logo",
            attach_logo=True,
            personalize=True,
            subject_override="Proposal for Studio Nord",
        )
        raw = msg.as_string()
        self.assertIn("Proposal for Studio Nord", raw)
        self.assertIn("bids@studionord.example", raw)

    def test_smtp_ssl_starttls_connection_and_crlf_guard(self):
        mailer = MailerService()
        fake_conn = MagicMock()
        fake_conn.noop.return_value = (250, b"OK")

        with patch("src.services.mailer.smtplib.SMTP_SSL", return_value=fake_conn) as mock_ssl:
            ok, msg = mailer.test_smtp_connection(
                sender="sales@acme.example",
                password="app-password",
                host="mail.acme.example",
                port=465,
            )
            self.assertTrue(ok, msg)
            self.assertTrue(mock_ssl.called)

        with patch("src.services.mailer.smtplib.SMTP", return_value=fake_conn) as mock_tls:
            ok2, msg2 = mailer.test_smtp_connection(
                sender="sales@gmail.com",
                password="app-password",
                host="smtp.gmail.com",
                port=587,
            )
            self.assertTrue(ok2, msg2)
            self.assertTrue(mock_tls.called)
            self.assertTrue(fake_conn.starttls.called)

        with patch("src.services.mailer.smtplib.SMTP_SSL", return_value=fake_conn):
            sent_ok, sent_msg = mailer.send_test_email("sales@acme.example", "app-password")
            self.assertTrue(sent_ok, sent_msg)
            self.assertTrue(fake_conn.sendmail.called)

        injected = mailer.prepare_email(
            "Studio Test",
            "victim@acme.example\r\nBcc: attacker@bad.example",
            sender="sales@acme.example",
        )
        self.assertNotIn("\r", injected["To"])
        self.assertNotIn("\n", injected["To"])


if __name__ == "__main__":
    unittest.main()
