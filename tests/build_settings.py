"""Test packaging with disposable settings. Never read a developer's real .env."""
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from stage_build import google_settings, stage_build


class BuildSettings(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = self.root / ".env"
        self.client = "12345-test.apps.googleusercontent.com"
        self.secret = "GOCSPX-test_fake-123"

    def test_build_uses_only_the_requested_keys_and_preserves_checked_in_source(self):
        original = (ROOT / "src/google/build_client.blood").read_bytes()
        self.env.write_text(f"""# developer settings
export GOOGLE_CLIENT_ID = '{self.client}'
GOOGLE_CLIENT_SECRET="{self.secret}" # local only
UNRELATED=should-not-be-copied
""", encoding="utf-8-sig")
        work = self.root / "source"
        self.assertTrue(stage_build(work, self.env))
        code = (work / "src/google/build_client.blood").read_bytes()
        self.assertIn(self.client.encode(), code)
        self.assertIn(self.secret.encode(), code)
        self.assertNotIn(b"should-not-be-copied", code)
        self.assertFalse((work / ".env").exists())
        self.assertEqual(original, (ROOT / "src/google/build_client.blood").read_bytes())
        with self.assertRaises(ValueError):
            stage_build(work, self.env)

    def test_new_checkout_allows_an_unconfigured_offline_build(self):
        self.assertEqual(google_settings(ROOT / ".env.example"), ("", ""))
        self.env.write_text("OTHER_KEY=anything\n")
        self.assertEqual(google_settings(self.env), ("", ""))

    def test_malformed_pairs_stop_the_build_without_echoing_values_or_running_commands(self):
        path = self.root / "must-not-exist"
        for contents in (f"GOOGLE_CLIENT_SECRET={self.secret}",
                         f"GOOGLE_CLIENT_ID={self.client}",
                         f"GOOGLE_CLIENT_ID={self.client}\nGOOGLE_CLIENT_SECRET=$(touch {path})",
                         f"GOOGLE_CLIENT_ID=wrong\nGOOGLE_CLIENT_SECRET={self.secret}",
                         f"GOOGLE_CLIENT_SECRET={self.secret}\nGOOGLE_CLIENT_SECRET=other",
                         f'GOOGLE_CLIENT_ID={self.client}\nGOOGLE_CLIENT_SECRET="{self.secret}"some-code'):
            self.env.write_text(contents)
            with self.assertRaises(ValueError) as error:
                google_settings(self.env)
            self.assertNotIn(self.secret, str(error.exception))
            self.assertNotIn(self.client, str(error.exception))
            self.assertFalse(path.exists())
