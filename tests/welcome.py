"""Exercise the actual first-run UI without launching a browser or touching a real account."""
from pathlib import Path
import shutil
import time
import unittest

from desktop import Desktop
from pixels import Pixels


@unittest.skipUnless(shutil.which("Xvfb") and shutil.which("xdotool"), "X11 test tools required")
class WelcomeTests(unittest.TestCase):
    def launch(self, scale=1, reduced=False):
        ui = Desktop(scale)
        self.addCleanup(ui.close)
        if reduced:
            preferences = Path(ui.home.name) / "gtk-4.0"
            preferences.mkdir()
            (preferences / "settings.ini").write_text("[Settings]\ngtk-enable-animations=false\n")
        ui.start("--calendar", "--full-inbox", demo=False)
        view = Pixels(ui)
        self.addCleanup(view.close)
        time.sleep(0.26)
        return ui, view

    def test_welcome_motion_is_continuous_but_stops_behind_setup(self):
        for scale in (1, 2):
            ui, view = self.launch(scale)
            ui.key("n", "ctrl+n", "ctrl+2", "ctrl+comma", "ctrl+k", "Escape")
            time.sleep(0.65)
            self.assertEqual(view.at(300, 103), view.at(840, 103))
            for x, y in ((18, 68), (1084, 66), (37, 640), (1099, 650), (445, 461)):
                color = view.at(x, y)
                self.assertGreater(color >> 16, ((color >> 8) & 255) + 22)
            self.assertGreater(view.at(445, 461) >> 16, 160)
            # The mark has a dark oxblood face and a bright red rim at both scales.
            face, rim = view.at(545, 236), view.at(550, 217)
            self.assertTrue(60 < face >> 16 < 125)
            self.assertLess((face >> 8) & 255, 25)
            self.assertGreater(rim >> 16, 180)
            self.assertLess((rim >> 8) & 255, 65)
            if view.watch_paints():
                time.sleep(0.38)
                self.assertGreater(view.paints(), 0)
                ui.key("Return")
                time.sleep(0.4)
                view.paints()
                time.sleep(0.35)
                self.assertEqual(view.paints(), 0, "setup must not keep animating the welcome surface")
                ui.key("Escape")
            ui.key("ctrl+q")
            self.assertEqual(ui.app.wait(timeout=4), 0)

    def test_welcome_settles_without_polling_and_resumes_from_real_pointer_input(self):
        ui, view = self.launch()
        if not view.watch_paints():
            self.skipTest("XDamage support required")
        time.sleep(8.1)
        view.paints()
        time.sleep(.45)
        self.assertEqual(view.paints(), 0, "Resting artwork should release its timer")
        ui.xdo("mousemove", "--window", ui.wid, 300, 372)
        time.sleep(.25)
        self.assertGreater(view.paints(), 2)
        ui.key("ctrl+q")
        self.assertEqual(ui.app.wait(timeout=4), 0)

    def test_liquid_resumes_after_resize_and_stays_still_with_reduced_motion(self):
        for reduced in (True, False):
            ui, view = self.launch(reduced=reduced)
            for w, h in ((560, 420), (1136, 710), (798, 514)):
                ui.xdo("windowsize", "--sync", ui.wid, w, h)
                time.sleep(0.13)
                for x, y in ((22, 24), (w - 17, 56), (19, h - 24), (w - 20, h - 21)):
                    color = view.at(x, y)
                    self.assertGreater(color >> 16, ((color >> 8) & 255) + 10)
            time.sleep(.45)
            if view.watch_paints():
                time.sleep(.48)
                if reduced:
                    self.assertEqual(view.paints(), 0)
                else:
                    self.assertGreater(view.paints(), 0)
            ui.key("ctrl+q")
            self.assertEqual(ui.app.wait(timeout=4), 0)

    def test_setup_switch_uses_liquid_red_and_clears_the_drop_when_off(self):
        for scale in (1, 2):
            ui, view = self.launch(scale)
            for theme in ("dark", "light"):
                if theme == "light":
                    ui.click(1014, 26)
                ui.click(570, 461)
                time.sleep(.29)
                self.assert_liquid_switch(view, 736, 512)
                ui.click(754, 512)
                time.sleep(.23)
                self.assertGreater(view.at(742, 512) & 255, 240)
                for x, y in ((766, 512), (743, 524)):
                    color = view.at(x, y)
                    self.assertLess(abs((color >> 16) - (color & 255)), 14)
                ui.click(754, 512)
                time.sleep(.23)
                self.assert_liquid_switch(view, 736, 512)
                ui.click(429, 572)
                time.sleep(.29)
                self.assert_liquid_switch(view, 736, 451)
                ui.key("Escape", "Escape")
                time.sleep(.25)
            ui.key("ctrl+q")
            self.assertEqual(ui.app.wait(timeout=4), 0)

    def assert_liquid_switch(self, view, x, cy):
        for px, py in ((x + 6, cy), (x + 7, cy + 13)):
            color = view.at(px, py)
            self.assertGreater((color >> 16) - (color & 255), 68, f"#{color:06x} at ({px}, {py})")
        self.assertGreater(view.at(x + 26, cy) & 255, 242)

    def test_keyboard_focus_and_privacy_switch_work_before_sign_in(self):
        ui, view = self.launch()
        rest = view.at(432, 461)
        ui.key("Tab")
        time.sleep(0.07)
        self.assertNotEqual(view.at(432, 461), rest)
        ui.key("Tab", "Return")
        time.sleep(0.28)
        self.assert_liquid_switch(view, 732, 367)
        ui.key("Tab", "space")
        time.sleep(0.23)
        self.assertGreater(view.at(741, 367) & 255, 245)
        self.assertEqual(view.at(764, 360), 0x545458)
        # The next focus stop is Continue. Mail indexing has no separate switch.
        self.assertEqual(view.at(764, 425), view.at(764, 448))
        ui.key("Escape")
        ui.xdo("windowsize", ui.wid, 560, 420)
        time.sleep(0.26)
        ui.click(280, 350)
        time.sleep(0.28)
        self.assertGreater(view.at(450, 195) & 255, 245)
        self.assertEqual(view.at(470, 247), view.at(470, 265))
        self.assertGreater(view.at(155, 360) >> 16, 160)
        self.assertLess(view.at(155, 360) & 255, 100)
        ui.key("Escape")
        ui.click(434, 26)
        self.assertGreater(view.at(296, 72) & 0xFF, 240)
        ui.key("ctrl+w")
        self.assertEqual(ui.app.wait(timeout=4), 0)
