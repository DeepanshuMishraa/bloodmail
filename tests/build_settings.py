"""The shipped sources must not contain desktop OAuth credentials."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from stage_build import stage_build


class BuildSettings(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for folder in ("tools", "assets", "src", "native"):
            (self.root / folder).mkdir()
        for name in ("package.blood", "package.lock", "tools/stage_build.py"):
            shutil.copyfile(ROOT / name, self.root / name)

    def test_build_ignores_dotenv_exported_credentials_and_private_downloads(self):
        client, secret = "12345-release-test.apps.googleusercontent.com", "fixture-build-secret"
        env = dict(os.environ, GOOGLE_CLIENT_ID=client, GOOGLE_CLIENT_SECRET=secret,
                   BLOODMAIL_CLIENT_ID=client, BLOODMAIL_CLIENT_SECRET=secret)
        for path in (".env", "src/.env.local", "assets/client_secret_test.json", "native/credentials.json"):
            (self.root / path).write_text(f"GOOGLE_CLIENT_ID={client}\nGOOGLE_CLIENT_SECRET={secret}\n")
        target = self.root / "stage"
        result = subprocess.run([sys.executable, self.root / "tools/stage_build.py", target],
                                env=env, capture_output=True, check=True)
        for value in (client.encode(), secret.encode()):
            self.assertNotIn(value, result.stdout + result.stderr)
            for path in target.rglob("*"):
                if path.is_file():
                    self.assertNotIn(value, path.read_bytes())
        self.assertFalse((target / "src/google/build_client.blood").exists())
        self.assertFalse((target / ".env").exists())

    def test_clean_checkout_needs_no_client_or_dotenv(self):
        subprocess.run([sys.executable, self.root / "tools/stage_build.py", self.root / "stage"], check=True)
        self.assertFalse((self.root / ".env").exists())

    def test_distributed_sources_have_no_client_override(self):
        target = self.root / "stage"
        stage_build(target)
        self.assertFalse((target / "src/google/build_client.blood").exists())
        for path in (target / "src").rglob("*.blood"):
            self.assertNotRegex(path.read_text(), r"(?:GOOGLE|BLOODMAIL)_CLIENT_(?:ID|SECRET)")
        with self.assertRaises(ValueError):
            stage_build(target)
