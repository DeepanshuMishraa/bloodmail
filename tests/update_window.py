"""An isolated X11 window exercising the release service through real input."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

import provider
from pixels import Pixels


class UpdateWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class Driver(provider.ProviderTests):
            updates = True
        cls.Driver = Driver
        Driver.setUpClass()
        cls.addClassCleanup(Driver.doClassCleanups)

    def setUp(self):
        driver = self.driver = self.Driver()
        self.addCleanup(driver.doCleanups)
        driver.setUp()
        driver.quit()
        self.ui = ui = driver.ui
        self.temp = self.enterContext(tempfile.TemporaryDirectory())
        root = Path(self.temp)
        self.app = root / "Bloodmail/bloodmail"
        self.app.parent.mkdir()
        shutil.copy(driver.exe, self.app)
        driver.launch["exe"] = self.app
        for archive in Path(driver.work.name).glob("Bloodmail-linux-x86_64.*"):
            shutil.copyfile(archive, root / archive.name)
        ui.env.update(BLOODMAIL_TEST_RELEASE=self.temp, BLOODMAIL_TEST_DELAY="5")
        self.requests = root / "requests"
        self.pending = driver.home / "release.pending"
        self.deferred = driver.home / "release.install"
        self.launched = root / "launched"

    def test_auto_check_manual_check_download_and_restart_later(self):
        ui = self.ui
        ui.launch(**self.driver.launch)
        self.driver.connect()
        self.driver.until(self.requests.exists, "Missing automatic check")
        ui.key("ctrl+comma")
        ui.click(846, 286)  # Purple accent.
        ui.xdo("mousemove", "--window", ui.wid, 650, 337)
        for _ in range(14):
            ui.xdo("mousedown", 5, "mouseup", 5)
        time.sleep(.47)
        pixels = Pixels(ui)
        self.addCleanup(pixels.close)
        ui.click(944, 644, 3)  # A context click can never authorize a download.
        ui.click(861, 644)  # Later.
        time.sleep(.23)
        self.assertEqual(len(self.requests.read_text().splitlines()), 1)
        self.assertFalse(self.pending.exists())
        ui.click(960, 644)  # Last General action.
        self.driver.until(lambda: len(self.requests.read_text().splitlines()) == 2, "Expected manual check")
        time.sleep(.54)
        ui.click(944, 644)  # Download now.
        self.driver.until(lambda: len(self.requests.read_text().splitlines()) == 3, "Missing download")
        self.driver.until(lambda: pixels.at(731, 674) == 0x7244e7, "Expected real accent-colored progress")
        self.assertNotEqual(pixels.at(961, 674), 0x7244e7)
        self.driver.until(self.pending.exists, "Expected verified download")
        self.assertFalse(self.deferred.exists())
        self.assertFalse(self.launched.exists())
        ui.click(974, 644, 3)
        ui.click(883, 644)  # Restart later.
        self.driver.until(self.deferred.exists, "Missing restart preference")
        self.assertFalse(self.launched.exists())
        self.driver.quit()
        result = subprocess.run([self.app], env=dict(ui.env, BLOODMAIL_TEST_OFFLINE="1"), timeout=8)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(self.launched.read_text(), "0.1.1")
        self.assertFalse(self.deferred.exists())

    def test_restarts_immediately_from_welcome_without_auth_or_extra_network(self):
        ui = self.ui
        ui.launch(**self.driver.launch)
        self.driver.until(self.requests.exists, "Missing automatic check")
        time.sleep(.72)
        ui.click(698, 652)  # Download now.
        self.driver.until(self.pending.exists, "Missing verified archive")
        time.sleep(.30)
        ui.click(690, 652)
        self.assertEqual(ui.app.wait(timeout=6), 0)
        self.assertEqual(self.launched.read_text(), "0.1.1")
        self.assertEqual(len(self.requests.read_text().splitlines()), 2)
        self.assertFalse(self.driver.provider.calls)

    def test_disabled_for_demo_and_mcp(self):
        ui = self.ui
        ui.launch(exe=self.app, demo=True)
        ui.key("ctrl+comma")
        self.driver.quit()
        subprocess.run([self.app, "--mcp", "--demo"], env=ui.env, check=True, input=b"", timeout=4)
        from release import project_version
        actual = subprocess.check_output([self.app, "--version"], env=ui.env, text=True, timeout=4)
        self.assertEqual(actual.strip(), project_version())
        self.assertFalse(self.requests.exists())
        self.assertFalse(self.pending.exists())


if __name__ == "__main__":
    unittest.main()
