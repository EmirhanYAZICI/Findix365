"""Tests for AI Assistant Local Privacy Mode, Ollama provider, UI actions, and live HTML mail preview."""

from __future__ import annotations

import os
import tempfile
import unittest

import src.core.paths as paths_mod
from src.database.db_core import Database
from src.web.server import Findix24Server


class TestAiPrivacyUiAndMailPreview(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_get_data = paths_mod.get_data_path
        tmp_dir = self._tmp.name
        paths_mod.get_data_path = lambda rel="": os.path.join(tmp_dir, rel)
        self.db = Database(os.path.join(tmp_dir, "v5.db"))
        self.srv = Findix24Server(target_db=self.db)

    def tearDown(self) -> None:
        try:
            self.srv.stop()
        except Exception:
            pass
        paths_mod.get_data_path = self._orig_get_data
        self._tmp.cleanup()

    def test_ollama_provider_and_privacy_mode_blocks_external_calls(self) -> None:
        cfg_resp = self.srv.assistant.save_config({
            "provider": "openai",
            "model": "gpt-4o-mini",
            "provider_keys": {"openai": "sk-dummy-never-sent"},
            "local_only_privacy_mode": True,
        })
        self.assertTrue(cfg_resp["local_only_privacy_mode"])
        self.assertEqual(cfg_resp["tier"], "local")
        self.assertIn("ollama", cfg_resp["providers_catalog"])

        # Direct ask must NOT leave PC even though an OpenAI key is stored
        res = self.srv.assistant.ask("Summarize overdue tasks", ui_lang="en")
        self.assertTrue(res["ok"])
        self.assertEqual(res["engine"], "local_privacy_copilot")
        self.assertIn("Local Privacy Mode", res["reply"])

        # Direct _call_provider must also refuse external HTTPS endpoints
        raw = self.srv.assistant.load_raw_config()
        ok, err, _, _ = self.srv.assistant._call_provider(raw, [{"role": "user", "content": "hi"}], 16)
        self.assertFalse(ok)
        self.assertIn("PRIVACY_MODE_BLOCKED", err)

    def test_safe_whitelisted_ui_actions(self) -> None:
        r_theme = self.srv.assistant.ask("/tema koyu", ui_lang="tr")
        self.assertEqual(r_theme["engine"], "local_ui_action")
        self.assertEqual(r_theme["ui_effects"], [{"type": "set_theme", "value": "dark"}])

        r_lang = self.srv.assistant.ask("/dil en", ui_lang="tr")
        self.assertEqual(r_lang["ui_effects"], [{"type": "set_lang", "value": "en"}])

        r_nav = self.srv.assistant.ask("/git harita", ui_lang="tr")
        self.assertEqual(r_nav["ui_effects"], [{"type": "navigate", "value": "map"}])

        r_side = self.srv.assistant.ask("menüyü daralt", ui_lang="tr")
        self.assertEqual(r_side["ui_effects"], [{"type": "set_sidebar", "value": "collapsed"}])

    def test_mail_preview_returns_valid_html(self) -> None:
        code, res = self.srv.handle_post("/api/mail/preview", {
            "sector": "general",
            "mail_format": "clean_logo",
            "subject": "Quick B2B Intro",
            "body_text": "Hello {business_name},\n\nWe manufacture precision parts.",
            "attach_logo": True,
            "personalize": True,
        })
        self.assertEqual(code, 200)
        self.assertTrue(res["ok"])
        self.assertIn("<html", res["html"].lower())
        self.assertIn("precision parts", res["html"])


if __name__ == "__main__":
    unittest.main()
