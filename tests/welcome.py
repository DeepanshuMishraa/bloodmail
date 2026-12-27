"""Exercise the actual first-run UI without launching a browser or touching a real account."""
import shutil
import time
import unittest

from desktop import Desktop
from pixels import Pixels


@unittest.skipUnless(shutil.which("Xvfb") and shutil.which("xdotool"), "X11 test tools required")
class WelcomeTests(unittest.TestCase):
    def launch(self, scale=1):
        ui = Desktop(scale)
        self.addCleanup(ui.close)
        ui.start("--calendar", "--full-inbox", demo=False)
        view = Pixels(ui)
        self.addCleanup(view.close)
        time.sleep(0.26)
        return ui, view

    def test_shortcuts_do_not_reveal_mail_and_the_welcome_surface_stops_painting(self):
        for scale in (1, 2):
            ui, view = self.launch(scale)
            ui.key("n", "ctrl+n", "ctrl+2", "ctrl+comma", "ctrl+k", "Escape")
            time.sleep(0.11)
            self.assertEqual(view.at(300, 103), view.at(20, 91))
            self.assertEqual(view.at(445, 461), 0xFFFFFF)
            # The mark has a dark oxblood face and a bright red rim at both scales.
            face, rim = view.at(545, 236), view.at(550, 217)
            self.assertTrue(60 < face >> 16 < 125)
            self.assertLess((face >> 8) & 255, 25)
            self.assertGreater(rim >> 16, 180)
            self.assertLess((rim >> 8) & 255, 65)
            if view.watch_paints():
                time.sleep(0.34)
                self.assertEqual(view.paints(), 0, "the settled welcome screen kept repainting")
            ui.key("ctrl+w")
            self.assertEqual(ui.app.wait(timeout=4), 0)

    def test_keyboard_focus_and_privacy_switch_work_before_sign_in(self):
        ui, view = self.launch()
        rest = view.at(432, 461)
        ui.key("Tab")
        time.sleep(0.07)
        self.assertNotEqual(view.at(432, 461), rest)
        ui.key("Tab", "Return")
        time.sleep(0.28)
        # A blue track, raised white rim and gently shaded face.
        self.assertEqual(view.at(739, 360), 0x085BF5)
        self.assertEqual(view.at(768, 367), 0xFFFFFF)
        self.assertEqual(view.at(761, 367), 0xF8F8F8)
        ui.key("Tab", "space")
        time.sleep(0.23)
        self.assertEqual(view.at(741, 367), 0xF8F8F8)
        self.assertEqual(view.at(764, 360), 0x545458)
        # Fast indexing is a separate, optional grant.
        self.assertEqual(view.at(764, 425), 0x545458)
        ui.key("Tab", "space")
        time.sleep(0.23)
        self.assertEqual(view.at(739, 425), 0x085BF5)
        ui.key("Escape")
        ui.xdo("windowsize", ui.wid, 560, 420)
        time.sleep(0.26)
        ui.click(280, 350)
        time.sleep(0.28)
        self.assertEqual(view.at(450, 195), 0xF8F8F8)
        self.assertEqual(view.at(470, 247), 0xF8F8F8)
        self.assertEqual(view.at(155, 360), 0xFFFFFF)
        ui.key("Escape")
        ui.click(434, 26)
        self.assertGreater(view.at(296, 72) & 0xFF, 240)
        ui.key("ctrl+w")
        self.assertEqual(ui.app.wait(timeout=4), 0)
