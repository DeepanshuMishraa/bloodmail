"""Verify the Linux adapter on a private D-Bus without displaying a real alert."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
NAME = "org.freedesktop.Notifications"


def receive_on_private_bus(binary):
    from gi.repository import Gio, GLib

    session = Gio.bus_get_sync(Gio.BusType.SESSION)
    loop = GLib.MainLoop()
    spec = Gio.DBusNodeInfo.new_for_xml(
        f'<node><interface name="{NAME}"><method name="Notify">'
        + "".join(f'<arg type="{t}" direction="in"/>' for t in ("s", "u", "s", "s", "s", "as", "a{sv}", "i"))
        + '<arg type="u" direction="out"/></method></interface></node>'
    )

    def called(connection, sender, path, interface, method, parameters, invocation):
        assert method == "Notify"
        print(json.dumps(parameters.unpack()), flush=True)
        invocation.return_value(GLib.Variant("(u)", (1,)))
        GLib.timeout_add(100, loop.quit)

    session.register_object("/org/freedesktop/Notifications", spec.interfaces[0], called, None, None)
    session.call_sync(
        "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "RequestName",
        GLib.Variant("(su)", (NAME, 4)), GLib.VariantType.new("(u)"), Gio.DBusCallFlags.NONE, 1500, None,
    )
    subprocess.run([binary], check=True, timeout=3)
    GLib.timeout_add_seconds(4, loop.quit)
    loop.run()


class DesktopNotifications(unittest.TestCase):
    @unittest.skipUnless(shutil.which("dbus-run-session") and Path("/usr/bin/gdbus").exists(), "Needs D-Bus")
    def test_calendar_reminder_only_sends_fixed_text(self):
        if subprocess.run(["/usr/bin/python3", "-c", "from gi.repository import Gio"]).returncode:
            self.skipTest("Needs python3-gi")
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work) / "notify"
            subprocess.run(
                ["clang", "-D_GNU_SOURCE", "-ffunction-sections", "-fdata-sections", "-std=c23", "-Inative",
                 "-I/usr/include/freetype2", "-Wl,--gc-sections", "native/linux.c", "-xc", "-", "-o", str(exe)],
                check=True, cwd=ROOT, input='#include "window.h"\nint main(void) { return !bm_alert(0) || !bm_alert(1); }',
                text=True,
            )
            result = subprocess.run(
                ["dbus-run-session", "--", "/usr/bin/python3", __file__, "--receive", str(exe)],
                capture_output=True, check=True, timeout=8, text=True,
            )
            self.assertEqual(json.loads(result.stdout), [
                "Bloodmail", 0, "x-office-calendar", "Calendar reminder", "Open Bloodmail for event details.",
                [], {}, 10000,
            ])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--receive":
        receive_on_private_bus(sys.argv[2])
    else:
        unittest.main()
