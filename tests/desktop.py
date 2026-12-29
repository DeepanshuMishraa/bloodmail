"""Run a real Linux window on an isolated X server with synthetic data only."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

from mcp import EXE, call
from pixels import Pixels, assert_blue_button


class Desktop:
    def __init__(self, scale=1):
        self.scale = scale
        self.home = tempfile.TemporaryDirectory()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("BLOODMAIL_")}
        # A synthetic delivery must never reach the developer's desktop.
        self.env.pop("DBUS_SESSION_BUS_ADDRESS", None)
        self.env.update(BLOODMAIL_HOME=self.home.name, XDG_CONFIG_HOME=self.home.name,
                        BLOODMAIL_SCALE=str(scale), TZ="Etc/UTC")
        self.xvfb = self.app = None

    def start(self, *args, **options):
        read_fd, write_fd = os.pipe()
        try:
            self.xvfb = subprocess.Popen(
                ["Xvfb", "-displayfd", str(write_fd), "-screen", "0", f"{1280*self.scale}x{708*self.scale + 112}x24", "-nolisten", "tcp", "-noreset"],
                pass_fds=(write_fd,), env=self.env)
        finally:
            os.close(write_fd)
        with os.fdopen(read_fd) as f:
            number = f.readline().strip()
        assert number.isdecimal()
        self.env["DISPLAY"] = f":{number}"
        self.launch(*args, **options)

    def launch(self, *args, exe=EXE, demo=True, pass_fds=()):
        self.exe = exe
        flags = ["--demo"] if demo else []
        self.app = subprocess.Popen([exe, *flags, "--dark", *args], env=self.env, pass_fds=pass_fds)
        self.wid = self.xdo("search", "--sync", "--onlyvisible", "--name", "^Bloodmail$").strip().splitlines()[0]
        self.xdo("windowfocus", self.wid)
        time.sleep(0.1)

    def xdo(self, *args):
        return subprocess.check_output(["xdotool", *map(str, args)], env=self.env,
                                       timeout=8, text=True)

    def click(self, x, y, button=1):
        self.xdo("mousemove", "--window", self.wid, x * self.scale, y * self.scale, "click", button)

    def drag(self, x, y, to_x, to_y, cancel=False):
        self.xdo("mousemove", "--window", self.wid, x * self.scale, y * self.scale,
                 "mousedown", 1, "mousemove", "--window", self.wid,
                 to_x * self.scale, to_y * self.scale)
        if cancel:
            # --clearmodifiers would release the held mouse button first.
            self.xdo("key", "Escape")
        self.xdo("mouseup", 1)

    def key(self, *keys):
        self.xdo("key", "--clearmodifiers", *keys)

    def clipboard(self):
        return subprocess.check_output(["xclip", "-selection", "clipboard", "-o"],
                                       env=self.env, timeout=3).decode()

    def relay(self, key, name, args):
        response = subprocess.run([self.exe, "--mcp"], env={**self.env, "BLOODMAIL_MCP_KEY": key},
                                  input=call(name, args) + b"\n", capture_output=True,
                                  timeout=6, check=True)
        return json.loads(response.stdout)["result"]

    def close(self):
        for process in [self.app, self.xvfb]:
            if process and process.poll() is None:
                process.terminate()
                process.wait(timeout=5)
        self.home.cleanup()


@unittest.skipUnless(all(shutil.which(x) for x in ("Xvfb", "xdotool", "xclip")), "X11 test tools required")
class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.ui = Desktop()
        self.addCleanup(self.ui.close)
        self.ui.start()

    def test_interactive_notification_previews_follow_all_six_positions_and_settle(self):
        ui = self.ui
        pixels = Pixels(ui)
        self.addCleanup(pixels.close)
        ui.key("ctrl+comma")
        ui.click(201, 348)  # Notifications.
        for i in range(6):
            with self.subTest(position=i):
                x = (16, 428, 840)[i % 3] + 6
                y = (54 if i < 3 else 638) + 27
                idle = pixels.at(x, y)
                ui.click(475 + 218 * (i % 3), 359 + 101 * (i // 3))
                time.sleep(.35)
                self.assertEqual(pixels.at(x, y), 0x222222)
                if i == 2 and pixels.watch_paints():
                    time.sleep(.22)
                    self.assertEqual(pixels.paints(), 0, "stationary banner kept repainting")
                ui.key("Escape")
                time.sleep(.26)
                self.assertEqual(pixels.at(x, y), idle)
        ui.click(997, 225)  # Hide previews.
        ui.click(972, 287)
        time.sleep(.4)
        self.assertEqual(pixels.at(964, 672), 0x222222)
        self.assertNotEqual(pixels.at(964, 631), 0x222222)
        ui.key("Escape")
        time.sleep(.22)
        ui.xdo("windowsize", ui.wid, 560, 420)
        ui.click(464, 303)
        time.sleep(.4)
        self.assertEqual(pixels.at(384, 384), 0x222222)

    def test_original_connected_tab_shell_uses_the_exported_palette(self):
        ui = self.ui
        pixels = Pixels(ui)
        self.addCleanup(pixels.close)
        for chrome, surface, accent in [(0x141414, 0x1A1A1A, 0x3B82F6),
                                         (0xFAFAFA, 0xFFFFFF, 0x437DFB)]:
            # One continuous reading surface from the Inbox tab to the
            # right margin. Calendar remains in the surrounding material.
            for x, y in [(164, 40), (364, 10), (720, 20)]:
                self.assertEqual(pixels.at(x, y), chrome)
            for x, y in [(260, 14), (270, 48), (390, 58), (1050, 211)]:
                self.assertEqual(pixels.at(x, y), surface)
            self.assertEqual(pixels.at(251, 120), accent)
            ui.click(1015, 25)

    def test_refresh_ends_on_the_original_icon_at_both_scales(self):
        for ui in (self.ui, Desktop(2)):
            if ui is not self.ui:
                self.addCleanup(ui.close)
                ui.start()
            pixels = Pixels(ui)
            self.addCleanup(pixels.close)

            def icon():
                return [pixels.at(x, y) for y in range(17, 33) for x in range(905, 921)]

            resting = icon()
            ui.key("ctrl+r")
            time.sleep(0.06)
            moving = icon()
            self.assertNotEqual(resting, moving)
            self.assertGreater(max(c & 255 for c in moving), 100)
            time.sleep(0.43)
            self.assertEqual(resting, icon())

    def test_subscription_card_opens_the_receipt_and_narrow_paging_is_local(self):
        ui = self.ui
        ui.key("ctrl+comma")
        ui.click(799, 289)  # Blue
        ui.key("Escape")
        ui.click(93, 574)
        ui.click(517, 253)  # View email
        ui.key("ctrl+a", "ctrl+c")
        self.assertIn("Studio Pro", ui.clipboard())
        ui.key("Escape")
        ui.click(939, 81)  # Mailing lists
        pixels = Pixels(ui)
        self.addCleanup(pixels.close)
        time.sleep(.2)
        self.assertEqual(pixels.at(896, 169), 0x1A1A1A)  # No standing row button
        ui.xdo("windowsize", ui.wid, 560, 420)

        def rows():
            time.sleep(.19)
            return [pixels.at(x, y) for x in range(110, 135, 2) for y in range(175, 199, 2)]

        first = rows()
        ui.click(526, 126)
        second = rows()
        self.assertNotEqual(first, second)
        ui.click(526, 126)  # Last page stays put
        self.assertEqual(second, rows())
        ui.key("bracketleft")
        self.assertEqual(first, rows())
        ui.key("bracketright")
        self.assertEqual(second, rows())
        ui.click(344, 81)  # Paid plans
        ui.click(470, 81)
        self.assertEqual(second, rows())

    def test_sender_bell_toggles_independently_of_selection_and_bulk_mute(self):
        ui = self.ui
        ui.key("ctrl+comma")
        ui.click(799, 289)  # Blue
        ui.key("Escape")
        ui.click(93, 574)
        ui.click(939, 81)  # Mailing lists
        pixels = Pixels(ui)
        self.addCleanup(pixels.close)

        def aim(x, y):
            ui.xdo("mousemove", "--window", ui.wid, x, y)
            time.sleep(.2)

        def bells():
            # Only muted senders keep a bell after the pointer leaves.
            aim(500, 94)
            return pixels.at(607, 174), pixels.at(509, 238)

        paper, accent = 0x1A1A1A, 0x77A6FD
        self.assertEqual(bells(), (paper, paper))
        aim(752, 184)
        self.assertEqual(pixels.at(607, 174), 0x8D8D8D)
        assert_blue_button(self, pixels, 896, 169, 30)
        self.assertEqual(pixels.at(896, 233), paper)  # Second list stays quiet.
        ui.click(607, 174)
        self.assertEqual(bells(), (accent, paper))
        self.assertEqual(pixels.at(379, 184), paper)  # Row checkbox stays clear.
        aim(752, 184)
        ui.click(607, 174)
        self.assertEqual(bells(), (paper, paper))
        ui.click(379, 126)  # Select all
        aim(752, 184)
        assert_blue_button(self, pixels, 893, 111, 30)  # One toolbar action
        self.assertEqual(pixels.at(896, 169), pixels.at(752, 169))
        ui.click(499, 126)  # Mute selected senders
        self.assertEqual(bells(), (accent, accent))
        self.assertEqual(pixels.at(379, 126), paper)

    def test_pager_stays_fixed_and_does_not_cover_mail(self):
        for scale in (1, 2):
            ui = Desktop(scale)
            self.addCleanup(ui.close)
            ui.start("--full-inbox")
            pixels = Pixels(ui)
            self.addCleanup(pixels.close)

            def avatar():
                time.sleep(0.15)
                return pixels.at(262, 119)

            pinned = avatar()
            self.assertEqual(pinned, 0xFFFFFF)
            ui.click(1074, 78)  # Previous is disabled.
            self.assertEqual(avatar(), pinned)
            for _ in range(4):
                ui.click(650, 400, button=5)
            self.assertNotEqual(avatar(), pinned)
            ui.click(1104, 78)  # The range stays in the heading after scrolling.
            second = avatar()
            self.assertEqual(second, 0x413924)
            ui.key("bracketleft")
            self.assertEqual(avatar(), pinned)
            ui.click(993, 78)
            ui.key("2", "Return")
            self.assertEqual(avatar(), second)
            ui.key("ctrl+g")
            ui.click(970, 202)  # Last page
            time.sleep(0.2)
            ui.key("Return", "ctrl+a", "ctrl+c")
            last = ui.clipboard()
            ui.key("Escape")
            ui.click(1104, 78)
            ui.key("Return", "ctrl+a", "ctrl+c")
            self.assertEqual(ui.clipboard(), last)
            ui.key("Escape")
            ui.xdo("windowsize", ui.wid, 560 * scale, 420 * scale)
            time.sleep(0.18)
            ui.click(405, 78)
            ui.click(401, 170)  # First page
            ui.key("ctrl+2", "ctrl+1")
            time.sleep(0.2)
            self.assertEqual(pixels.at(90, 140), 0xFFFFFF)
            ui.click(27, 159)  # Single-page Drafts has no jump popover.
            ui.key("ctrl+g")
            time.sleep(0.15)
            self.assertEqual(pixels.at(490, 114), 0x1A1A1A)

    def test_mail_calendar_transition_accepts_rapid_reversals_then_sleeps(self):
        ui = self.ui
        pixels = Pixels(ui)
        self.addCleanup(pixels.close)
        if not pixels.watch_paints():
            self.skipTest("XDamage unavailable")
        ui.key("ctrl+1")
        time.sleep(.09)
        baseline = pixels.paints()
        self.assertGreater(baseline, 0)
        inbox = pixels.at(207, 123)
        ui.key("ctrl+2")
        time.sleep(.29)
        self.assertGreater(pixels.paints(), baseline)
        self.assertNotEqual(pixels.at(207, 123), inbox)
        ui.key("ctrl+1", "ctrl+2", "ctrl+1")
        time.sleep(.30)
        self.assertGreater(pixels.paints(), baseline)
        self.assertEqual(pixels.at(207, 123), inbox)
        time.sleep(.15)
        self.assertEqual(pixels.paints(), 0, "a completed switch kept the app repainting")

    def test_motion_settles_and_reduced_motion_needs_only_one_redraw(self):
        def collapse(ui):
            pixels = Pixels(ui)
            self.addCleanup(pixels.close)
            if not pixels.watch_paints():
                self.skipTest("XDamage unavailable")
            # One present can generate several rectangles on rounded windows.
            # Count a single static redraw on this display as the baseline.
            ui.key("ctrl+1")
            time.sleep(0.12)
            baseline = pixels.paints()
            self.assertGreater(baseline, 0)
            self.assertEqual(pixels.at(170, 55), 0x141414)
            ui.key("ctrl+b")
            time.sleep(0.34)
            count = pixels.paints()
            self.assertEqual(pixels.at(170, 55), 0x1A1A1A)
            time.sleep(0.18)
            self.assertEqual(pixels.paints(), 0, "animation kept the idle window painting")
            return count, baseline

        animated, baseline = collapse(self.ui)
        self.assertGreater(animated, baseline)
        reduced = Desktop()
        self.addCleanup(reduced.close)
        gtk = Path(reduced.home.name) / "gtk-4.0"
        gtk.mkdir()
        (gtk / "settings.ini").write_text("[Settings]\ngtk-enable-animations=false\n")
        reduced.start()
        instant, baseline = collapse(reduced)
        self.assertEqual(instant, baseline)

    def test_mixed_script_paste_survives_font_fallback_and_resize(self):
        ui = self.ui
        value = "Café · Привет · 文書 · Ελληνικά · ✉ · " + "alpha " * 64
        ui.key("n", "Tab", "Tab")
        subprocess.run(["xclip", "-selection", "clipboard", "-in"], env=ui.env,
                       input=value.encode(), check=True, timeout=3)
        ui.key("ctrl+v")
        ui.xdo("windowsize", ui.wid, 680, 452)
        ui.xdo("windowsize", ui.wid, 1140, 708)
        ui.key("ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), value)

    def test_close_background_draft_then_cancel_close_in_a_compact_window(self):
        ui = self.ui
        ui.key("n", "Tab")
        ui.xdo("type", "First")
        ui.key("ctrl+n", "Tab")
        ui.xdo("type", "Second")
        ui.click(542, 26)  # First draft's close control
        ui.click(699, 405)  # Confirm discard
        ui.key("ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "Second")
        ui.xdo("windowsize", ui.wid, 560, 420)
        ui.key("ctrl+comma", "ctrl+w", "ctrl+w", "Escape", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "Second")
        ui.key("ctrl+w")
        ui.click(411, 259)
        ui.key("ctrl+2", "ctrl+w", "ctrl+w", "n", "Tab")
        ui.xdo("type", "Still open")
        ui.key("ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "Still open")
        self.assertIsNone(ui.app.poll())

    def test_live_grant_review_and_revocation(self):
        ui = self.ui
        ui.key("ctrl+comma")
        ui.click(172, 268)  # Agents
        ui.click(1003, 158)
        ui.click(703, 405)  # explicit grant
        ui.click(977, 225)
        key = ui.clipboard()
        self.assertEqual(len(key), 43)
        self.assertTrue(ui.relay("0" * 43, "mail_get", {"id": "m2"})["isError"])

        def message():
            result = ui.relay(key, "mail_get", {"id": "m2"})
            self.assertFalse(result["isError"])
            return json.loads(result["content"][0]["text"])

        self.assertEqual(message()["textStatus"], "permission_required")
        change = ui.relay(key, "propose_mail_change", {"action": "mark_read", "id": "m2"})
        self.assertFalse(change["isError"])
        self.assertTrue(message()["unread"])
        ui.click(981, 354)  # Review pending requests
        ui.click(1064, 181)
        self.assertTrue(message()["unread"])
        ui.click(700, 405)  # Apply change
        self.assertFalse(message()["unread"])
        ui.key("ctrl+comma")
        ui.click(172, 268)
        ui.click(1000, 289)  # message text grant
        ui.click(703, 405)
        self.assertEqual(message()["textStatus"], "not_opened")
        ui.key("ctrl+1")
        ui.click(385, 216)  # open Priya's message in the reader
        self.assertIn("proofs", message()["text"])
        ui.key("ctrl+comma")
        ui.click(172, 268)
        ui.click(1000, 159)
        self.assertTrue(ui.relay(key, "mail_get", {"id": "m2"})["isError"])
        ui.key("ctrl+q")
        self.assertEqual(ui.app.wait(timeout=3), 0)
        self.assertEqual([x.name for x in Path(ui.home.name).iterdir()], ["agent.lock"])

    def test_reply_proposal_stays_in_the_editor(self):
        ui = self.ui
        ui.key("ctrl+comma")
        ui.click(172, 268)
        ui.click(1003, 158)
        ui.click(703, 405)
        ui.click(977, 225)
        key = ui.clipboard()
        text = "Thursday will work for the review."
        reply = ui.relay(key, "propose_reply", {"id": "m2", "body": text})
        self.assertFalse(reply["isError"])
        ui.click(981, 354)
        ui.click(1064, 181)
        ui.key("ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), text)
        ui.key("shift+Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "Re: Studio visit")
        ui.key("shift+Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "priya@example.com")
        ui.key("ctrl+q")
        self.assertEqual(ui.app.wait(timeout=3), 0)

    def test_copy_verification_code_keeps_the_inbox_and_user_clipboard(self):
        ui = self.ui
        ui.click(955, 310)
        self.assertEqual(ui.clipboard(), "580293")
        ui.click(410, 216)
        ui.key("ctrl+a", "ctrl+c")
        self.assertIn("Thursday afternoon", ui.clipboard())
        time.sleep(3.1)
        self.assertIn("Thursday afternoon", ui.clipboard())

    @unittest.skipUnless(os.getenv("BLOODMAIL_LONG_TESTS"), "one-minute native clipboard expiry")
    def test_sensitive_clipboard_expires_without_clearing_replacement_text(self):
        expired = self.ui
        replaced = Desktop()
        self.addCleanup(replaced.close)
        replaced.start()
        for ui in (expired, replaced):
            ui.click(955, 310)
            self.assertEqual(ui.clipboard(), "580293")
        replaced.click(410, 216)
        replaced.key("ctrl+a", "ctrl+c")
        body = replaced.clipboard()
        self.assertIn("Thursday afternoon", body)
        time.sleep(61)
        self.assertIsNone(expired.app.poll())
        clip = subprocess.run(["xclip", "-selection", "clipboard", "-o"], env=expired.env,
                              timeout=3, capture_output=True)
        self.assertEqual(clip.stdout, b"")
        self.assertEqual(replaced.clipboard(), body)

    def test_reply_context_selection_and_calendar_insertion(self):
        ui = self.ui
        ui.click(385, 216)
        ui.key("r")
        ui.xdo("type", "Could we meet ")
        ui.key("ctrl+shift+Return")
        time.sleep(.25)
        ui.click(127, 245)
        ui.key("ctrl+a", "ctrl+c")
        self.assertIn("new proofs", ui.clipboard())
        ui.click(975, 668)  # Insert availability in the side-by-side reply.
        ui.key("Down", "Return", "ctrl+a", "ctrl+c")
        answer = ui.clipboard()
        self.assertTrue(answer.startswith("Could we meet "), answer)
        self.assertIn(" from ", answer)
        ui.key("ctrl+2", "ctrl+Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), answer)

    def test_new_email_floats_over_calendar_and_expands_in_place(self):
        ui = self.ui
        pixels = Pixels(ui)
        self.addCleanup(pixels.close)
        ui.key("ctrl+2", "w")
        time.sleep(.27)
        calendar = pixels.at(712, 190)
        ui.click(207, 25)  # New email at the right edge of the calendar sidebar.
        time.sleep(.27)
        self.assertNotEqual(pixels.at(712, 190), calendar)
        self.assertEqual(pixels.at(615, 347), 0x222222)
        ui.click(881, 273)
        time.sleep(.25)
        self.assertEqual(pixels.at(712, 190), calendar)
        ui.key("ctrl+n")
        ui.xdo("type", "reader@example.test")
        ui.key("Tab")
        ui.xdo("type", "Board meeting")
        ui.key("Tab")
        ui.xdo("type", "Bring the figures")
        time.sleep(.27)
        ui.click(847, 158)  # Expand into a full-height tab.
        time.sleep(.24)
        self.assertEqual(pixels.at(615, 347), 0x1A1A1A)
        ui.key("ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "Bring the figures")
        ui.key("ctrl+2", "ctrl+Tab", "shift+Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "Board meeting")
        ui.key("shift+Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "reader@example.test")

    def test_new_mail_over_a_draft_keeps_its_tab_selected_and_returns_to_the_selection(self):
        ui = self.ui
        pixels = Pixels(ui)
        self.addCleanup(pixels.close)
        ui.key("ctrl+n", "ctrl+shift+Return")
        ui.xdo("type", "alex@example.test")
        ui.key("Tab")
        ui.xdo("type", "First proposal")
        ui.key("Tab")
        ui.xdo("type", "A separate note")
        ui.key("ctrl+a")
        time.sleep(.26)
        active = pixels.at(516, 14)
        self.assertGreater(active, pixels.at(277, 14))
        ui.key("ctrl+n")
        time.sleep(.27)
        # Keep the first draft's surface connected to its tab, under the shade.
        self.assertGreater(pixels.at(516, 14), pixels.at(277, 14))
        self.assertEqual(pixels.at(516, 14), pixels.at(111, 348))
        self.assertNotEqual(pixels.at(516, 14), active)
        ui.key("ctrl+w", "ctrl+c")
        self.assertEqual(ui.clipboard(), "A separate note")
        time.sleep(.23)
        self.assertEqual(pixels.at(516, 14), active)

    def test_compose_contact_autocomplete_and_tab_focus(self):
        ui = self.ui
        ui.key("n")
        ui.xdo("type", "Pri")
        ui.key("Down", "Return", "shift+Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "priya@example.com")
        ui.key("Tab")
        ui.xdo("type", "New subject")
        ui.key("Tab")
        ui.xdo("type", "Important note")
        ui.key("ctrl+n", "ctrl+shift+Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "Important note")
        ui.key("ctrl+1", "ctrl+Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "Important note")

    def test_pick_a_recent_person_and_continue_a_conversation(self):
        ui = self.ui
        ui.key("n")
        ui.click(298, 413)
        ui.key("Down", "Return")
        ui.xdo("type", "Meet me there")
        ui.key("shift+Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "Re: Studio visit")
        ui.key("Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "Meet me there")
        ui.click(1069, 74)  # Focus the reply
        ui.key("ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "Meet me there")
        ui.key("ctrl+n", "alt+1")
        ui.xdo("type", "New project")
        ui.key("Return", "shift+Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "New project")

    def test_quick_find_actions_and_open(self):
        ui = self.ui
        ui.key("ctrl+k")
        ui.xdo("type", 'from:priya "studio visit"')
        ui.key("Down", "Return", "ctrl+a", "ctrl+c")
        self.assertIn("What day works", ui.clipboard())
        ui.key("Escape", "ctrl+k")
        ui.xdo("type", "from:priya is:unread")
        ui.key("ctrl+r", "shift+Tab", "shift+Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "priya@example.com")

    def test_date_picker_and_time_picker_in_a_small_window(self):
        ui = self.ui
        ui.key("ctrl+2", "d", "g", "Right", "Return", "n", "Tab")
        ui.key("ctrl+a", "ctrl+c")
        from datetime import date, datetime, timedelta, timezone
        expected = datetime.now(timezone.utc).date() + timedelta(days=1)
        self.assertEqual(date.fromisoformat(ui.clipboard()), expected)
        ui.xdo("windowsize", ui.wid, 560, 420)
        ui.click(264, 129)  # Start date inside the compact inspector.
        ui.key("Right", "Return", "ctrl+a", "ctrl+c")
        self.assertEqual(date.fromisoformat(ui.clipboard()), expected + timedelta(days=1))
        ui.key("Tab", "alt+Down", "End", "Return", "Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(date.fromisoformat(ui.clipboard()), expected + timedelta(days=2))
        ui.key("Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "00:45")
        ui.key("ctrl+z", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "09:00")

    def test_mail_sidebar_reopens_calendar_at_the_last_date(self):
        from datetime import datetime, timedelta, timezone
        ui = self.ui
        ui.key("ctrl+2", "d", "Right", "ctrl+w")
        ui.click(82, 502)
        ui.key("n", "Tab", "ctrl+a", "ctrl+c")
        expected = datetime.now(timezone.utc).date() + timedelta(days=1)
        self.assertEqual(ui.clipboard(), expected.isoformat())

    def test_calendar_sidebar_and_view_dropdown(self):
        ui = self.ui
        ui.key("ctrl+2")
        pixels = Pixels(ui)
        self.addCleanup(pixels.close)
        time.sleep(0.25)
        self.assertEqual(pixels.at(23, 423), 0x0981DF)
        ui.click(31, 421)  # Deliveries
        ui.xdo("mousemove", "0", "0")
        time.sleep(0.2)
        self.assertNotEqual(pixels.at(23, 423), 0x0981DF)
        ui.click(31, 421)
        ui.click(969, 77)
        ui.click(930, 118)  # Day
        ui.key("Right", "n", "Tab", "ctrl+a", "ctrl+c")
        from datetime import datetime, timedelta, timezone
        expected = datetime.now(timezone.utc).date() + timedelta(days=1)
        self.assertEqual(ui.clipboard(), expected.isoformat())
        ui.key("Escape", "w", "t")
        ui.click(207, 76)  # Browse a month without changing the displayed week.
        ui.click(25, 125)  # Select the first visible Sunday.
        ui.key("Right", "n", "Tab", "ctrl+a", "ctrl+c")
        import calendar
        today = expected - timedelta(days=1)
        first = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
        first_sunday = calendar.Calendar(6).monthdatescalendar(first.year, first.month)[0][0]
        self.assertEqual(ui.clipboard(), (first_sunday + timedelta(days=7)).isoformat())

    def test_drag_a_time_block_cancel_then_resize_an_existing_event(self):
        ui = self.ui
        ui.key("ctrl+2", "d")
        ui.drag(440, 230, 448, 305)
        ui.key("Tab", "Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "08:00")
        ui.key("Tab", "Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "09:15")
        ui.key("Escape")
        view = Pixels(ui)
        self.addCleanup(view.close)
        def wait_for_card(y, visible):
            limit = time.monotonic() + 2
            while time.monotonic() < limit and (view.at(568, y) == event) != visible:
                time.sleep(0.01)
            self.assertEqual(view.at(568, y) == event, visible)

        event = view.at(568, 330)
        empty = view.at(568, 374)
        self.assertNotEqual(event, empty)
        ui.drag(440, 335, 440, 400, cancel=True)
        self.assertEqual(view.at(568, 330), event)
        ui.drag(440, 355, 440, 389)
        wait_for_card(374, True)
        ui.drag(440, 342, 440, 400)
        wait_for_card(330, False)
        wait_for_card(408, True)
        ui.key("ctrl+z")
        wait_for_card(330, True)
        self.assertEqual(view.at(568, 374), event)

    def test_search_files_then_schedule_in_a_free_slot_without_saving(self):
        ui = self.ui
        ui.key("ctrl+k")
        ui.xdo("type", "files from Priya")
        ui.key("Return", "ctrl+a", "ctrl+c")
        self.assertIn("print samples", ui.clipboard())
        ui.key("Escape", "ctrl+k", "ctrl+6")
        ui.xdo("type", "tomorrow")
        ui.key("Return", "Tab", "Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "09:00")
        ui.key("Escape")

    def test_highlight_selects_the_source_and_a_chip_opens_its_label(self):
        ui = self.ui
        ui.click(410, 216)
        time.sleep(0.3)  # Highlights expands automatically on open.
        ui.click(960, 227)
        self.assertEqual(ui.clipboard(), "Can you make Thursday afternoon?\nBring the print samples if you still have them.")
        ui.click(512, 298)  # The second excerpt selects its source.
        ui.key("ctrl+c")
        self.assertEqual(ui.clipboard(), "Bring the print samples if you still have them.")
        ui.key("Escape")
        ui.click(410, 216)
        ui.click(372, 176)
        ui.key("Return", "ctrl+a", "ctrl+c")
        self.assertIn("Thursday afternoon", ui.clipboard())
        ui.xdo("windowsize", ui.wid, 560, 420)
        ui.key("ctrl+a", "ctrl+c")
        self.assertIn("new proofs", ui.clipboard())

    def test_highlights_collapse_and_reopen_in_a_narrow_reader(self):
        ui = self.ui
        ui.click(410, 216)
        ui.xdo("windowsize", ui.wid, 560, 500)
        time.sleep(0.2)
        ui.click(499, 227)
        time.sleep(0.2)
        ui.click(170, 227)
        time.sleep(0.2)
        ui.click(221, 263)
        ui.key("ctrl+c")
        self.assertEqual(ui.clipboard(), "Can you make Thursday afternoon?")

    def test_inline_link_opens_confirmation_and_selection_keeps_the_caption(self):
        ui = self.ui
        pixels = Pixels(ui)
        self.addCleanup(pixels.close)
        ui.click(473, 117)
        ui.key("ctrl+a", "ctrl+c")
        self.assertIn("You can check the delivery window from your calendar.", ui.clipboard())
        self.assertNotIn("https://", ui.clipboard())
        before = pixels.at(735, 400)
        ui.click(490, 500)
        time.sleep(0.2)
        self.assertGreater(pixels.at(735, 400) & 255, 230)  # Monochrome primary button
        ui.key("Escape")
        self.assertEqual(pixels.at(735, 400), before)

    def test_reader_thread_navigation(self):
        ui = self.ui
        ui.click(410, 216)
        ui.click(946, 143)
        ui.click(495, 193)
        ui.key("ctrl+a", "ctrl+c")
        self.assertIn("What day works", ui.clipboard())
        ui.key("bracketright", "ctrl+a", "ctrl+c")
        self.assertIn("bring the new samples", ui.clipboard())
        ui.key("bracketright", "ctrl+a", "ctrl+c")
        self.assertIn("the new proofs", ui.clipboard())
        ui.key("Escape", "ctrl+q")
        self.assertEqual(ui.app.wait(timeout=3), 0)

    def test_create_and_apply_a_colored_label_from_the_reader(self):
        ui = self.ui
        pixels = Pixels(ui)
        self.addCleanup(pixels.close)
        ui.click(410, 216)
        ui.click(370, 79)
        ui.xdo("type", "Planning")
        ui.key("Return", "ctrl+3", "Return")
        time.sleep(0.1)
        self.assertEqual(pixels.at(424, 172), 0x2C2241)
        ui.key("ctrl+z")
        time.sleep(0.1)
        self.assertNotEqual(pixels.at(424, 172), 0x2C2241)
        ui.key("Escape", "ctrl+l")
        ui.xdo("type", "Planning")
        ui.key("Return")
        ui.click(1033, 78)
        ui.key("ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "Planning")

    def test_nested_label_editor(self):
        ui = self.ui
        ui.key("ctrl+l", "Down", "Return")
        ui.xdo("type", "Projects/Summer")
        ui.key("Return")
        ui.click(1033, 78)
        ui.key("ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "Projects/Summer")
        ui.xdo("type", "Projects/Winter")
        ui.key("Return")
        ui.click(1033, 78)
        ui.key("ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "Projects/Winter")
        ui.key("Escape", "ctrl+q")
        self.assertEqual(ui.app.wait(timeout=3), 0)

    def test_blood_mode_is_on_by_default_and_the_switch_fits_both_settings_layouts(self):
        for ui in (self.ui, Desktop(2)):
            if ui is not self.ui:
                self.addCleanup(ui.close)
                ui.start()
            pixels = Pixels(ui)
            self.addCleanup(pixels.close)
            ui.key("ctrl+comma")
            time.sleep(.28)
            for x, y in ((2, 42), (251, 445), (986, 484), (989, 496)):
                color = pixels.at(x, y)
                self.assertGreater((color >> 16) - (color & 255), 68)
            ui.click(266, 445)
            time.sleep(.35)
            self.assertEqual(pixels.at(2, 42), 0x141414)
            self.assertEqual(pixels.at(986, 478), 0xF9F9FA)
            ui.xdo("windowsize", ui.wid, 560 * ui.scale, 420 * ui.scale)
            time.sleep(.25)
            ui.click(280, 85)
            time.sleep(.35)
            color = pixels.at(2, 42)
            self.assertGreater((color >> 16) - (color & 255), 60)
            ui.click(190, 85)  # The entire label is an accessible hit target.
            time.sleep(.35)
            self.assertEqual(pixels.at(2, 42), 0x141414)

    def test_accent_picker_controls_real_buttons_and_settles_at_both_scales(self):
        for ui in (self.ui, Desktop(2)):
            if ui is not self.ui:
                self.addCleanup(ui.close)
                ui.start()
            pixels = Pixels(ui)
            self.addCleanup(pixels.close)
            ui.key("ctrl+comma")
            ui.click(266, 445)  # Plain switches mirror the accent with Blood mode off.
            time.sleep(.30)
            self.assertEqual(pixels.at(986, 478), 0xF9F9FA)
            ui.click(901, 289)
            self.assertEqual(pixels.at(986, 478), 0xD22D49)
            ui.click(799, 289)  # Blue
            self.assertEqual(pixels.at(986, 478), 0x085EFC)
            time.sleep(.2)
            assert_blue_button(self, pixels, 974, 598, 32)  # Edit
            assert_blue_button(self, pixels, 961, 211, 26)  # Selected appearance
            color = pixels.at(198, 147)
            self.assertGreater((color & 255) - (color >> 16), 15)
            self.assertTrue(any((color & 255) - (color >> 16) > 60
                                for color in (pixels.at(x, 26) for x in range(337, 414))))
            ui.click(988, 614)
            time.sleep(.25)
            assert_blue_button(self, pixels, 688, 437, 34)  # Save
            cancel = pixels.at(581, 453)
            self.assertEqual(cancel, (cancel & 255) * 0x010101)  # Neutral Cancel
            ui.key("Escape")
            ui.click(916, 224)  # Light
            self.assertEqual(pixels.at(986, 478), 0x085EFC)
            ui.click(765, 289)  # Monochrome
            self.assertEqual(pixels.at(986, 478), 0x1D1D1F)
            ui.xdo("windowsize", ui.wid, 560 * ui.scale, 420 * ui.scale)
            time.sleep(.2)
            ui.click(511, 307)  # Last swatch at minimum width
            ui.click(311, 300, 5)
            ui.click(311, 300, 5)
            ui.xdo("mousemove", "--window", ui.wid, 242 * ui.scale, 190 * ui.scale)
            time.sleep(.32)
            self.assertEqual(pixels.at(493, 384), 0x007D86)
            if pixels.watch_paints():
                time.sleep(.32)
                self.assertEqual(pixels.paints(), 0, "accent controls kept repainting while idle")

    def test_calendar_and_composer_button_finish_preserves_toolbar_material(self):
        for ui in (self.ui, Desktop(2)):
            if ui is not self.ui:
                self.addCleanup(ui.close)
                ui.start()
            pixels = Pixels(ui)
            self.addCleanup(pixels.close)
            ui.key("ctrl+comma")
            toolbar = pixels.at(960, 14)
            ui.click(799, 289)  # Blue
            ui.key("Escape", "ctrl+2", "w")
            for light in (False, True):
                if light:
                    ui.click(1015, 25)
                    ui.xdo("mousemove", "--window", ui.wid, 520 * ui.scale, 86 * ui.scale)
                time.sleep(.2)
                for x in (963, 1061):  # Week and Today
                    assert_blue_button(self, pixels, x, 63, 30)
                if not light:
                    self.assertEqual(pixels.at(960, 14), toolbar)
            ui.key("ctrl+1", "n")
            ui.xdo("type", "alex@example.org")
            ui.key("Tab", "Tab")
            time.sleep(.25)
            assert_blue_button(self, pixels, 260, 535, 32)  # Send
            assert_blue_button(self, pixels, 443, 536, 30)  # Add files
            assert_blue_button(self, pixels, 778, 536, 30)  # Save draft

    def test_signature_composer_and_window_resizing(self):
        ui = self.ui
        ui.key("ctrl+comma")
        ui.click(990, 614)
        ui.xdo("type", "Kind regards,")
        ui.key("Return")
        ui.xdo("type", "Alex")
        ui.key("ctrl+Return", "n", "Tab", "Tab", "ctrl+a", "ctrl+c")
        self.assertIn("Kind regards,\nAlex", ui.clipboard())
        ui.key("Escape", "ctrl+2", "d", "m", "w", "a", "ctrl+1")
        ui.xdo("windowsize", ui.wid, 560, 420)
        ui.key("ctrl+comma", "Escape", "ctrl+3", "ctrl+1", "Down", "Return", "Escape")
        ui.xdo("windowsize", ui.wid, 1140, 708)
        ui.key("ctrl+q")
        self.assertEqual(ui.app.wait(timeout=3), 0)


@unittest.skipUnless(all(shutil.which(x) for x in ("Xvfb", "xdotool", "xclip", "clang")), "X11 and Clang required")
class PairedClientTests(unittest.TestCase):
    def test_registration_is_bound_to_the_launcher_and_can_be_revoked_independently(self):
        ui = Desktop()
        self.addCleanup(ui.close)
        home = Path(ui.home.name)
        client = home / "codex"
        subprocess.run(["clang", "-Os", "-o", str(client), str(Path(__file__).with_name("client.c"))], check=True)
        ui.env.update(HOME=str(home), PATH=str(home) + ":" + ui.env["PATH"],
                      BLOODMAIL_CLIENT_SECRET="fake-client-secret", OPENAI_API_KEY="fake-api-key",
                      BLOODMAIL_MCP_KEY="fake-mcp-secret")
        ui.start()
        ui.key("ctrl+comma")
        ui.click(172, 268)
        ui.click(1003, 158)
        ui.click(703, 405)
        ui.click(977, 225)
        access = ui.clipboard()
        ui.click(972, 595)
        registration = home / "registration"

        def invocation(verb):
            for _ in range(50):
                if registration.is_file():
                    args = registration.read_text().splitlines()
                    if len(args) > 3 and args[2] == verb:
                        return args
                time.sleep(.04)
            self.fail(f"Missing MCP {verb}")

        args = invocation("add")
        self.assertNotIn(access, " ".join(args))
        self.assertEqual(args[1:3], ["mcp", "add"])
        self.assertTrue(args[3].startswith("bloodmail-"))
        relay = args[args.index("--") + 1:]
        self.assertEqual(relay[:2], [str(Path(ui.exe).resolve()), "--mcp"])
        self.assertTrue(relay[2].startswith("--registration="))

        def denied(program, tool="mail_get", params=None):
            prefix = [program, "relay"] if program else []
            data = call(tool, params or {"id": "m2"}) + b"\n"
            result = subprocess.run([*prefix, *relay], capture_output=True, env=ui.env, input=data, check=True, timeout=5)
            return json.loads(result.stdout)["result"]["isError"]

        self.assertTrue(denied(None))
        other = home / "other"
        shutil.copy2(client, other)
        self.assertTrue(denied(other))
        self.assertFalse(denied(client))
        self.assertFalse(denied(client, "propose_category", {"id": "m2", "category": "reply"}))
        ui.click(974, 604)
        self.assertEqual(invocation("remove")[2:], ["remove", args[3]])
        self.assertTrue(denied(client))
        self.assertFalse(ui.relay(access, "mail_get", {"id": "m2"})["isError"])


if __name__ == "__main__":
    unittest.main()
