"""Verify the Linux adapter on a private D-Bus without displaying a real alert."""
from contextlib import contextmanager
import json
import os
import select
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
NAME = "org.freedesktop.Notifications"


def receive_on_private_bus(binary=None):
    from gi.repository import Gio, GLib

    session = Gio.bus_get_sync(Gio.BusType.SESSION)
    loop = GLib.MainLoop()
    spec = Gio.DBusNodeInfo.new_for_xml(
        f'<node><interface name="{NAME}"><method name="Notify">'
        + "".join(f'<arg type="{t}" direction="in"/>' for t in ("s", "u", "s", "s", "s", "as", "a{sv}", "i"))
        + '<arg type="u" direction="out"/></method>'
        + '<method name="CloseNotification"><arg type="u" direction="in"/></method>'
        + '<signal name="ActionInvoked"><arg type="u"/><arg type="s"/></signal>'
        + '<signal name="NotificationClosed"><arg type="u"/><arg type="u"/></signal></interface></node>'
    )

    def called(connection, sender, path, interface, method, parameters, invocation):
        if method == "CloseNotification":
            print(json.dumps(["closed", *parameters.unpack()]), flush=True)
            invocation.return_value(None)
            return
        assert method == "Notify"
        print(json.dumps(parameters.unpack()), flush=True)
        called.number += 1
        invocation.return_value(GLib.Variant("(u)", (called.number,)))
        if binary:
            GLib.timeout_add(100, loop.quit)

    called.number = 0

    def signal(stream, flags):
        line = stream.readline()
        if not line:
            loop.quit()
            return False
        number, action = json.loads(line)
        if action == "dismiss":
            name, value = "NotificationClosed", GLib.Variant("(uu)", (number, 2))
        else:
            name, value = "ActionInvoked", GLib.Variant("(us)", (number, action))
        session.emit_signal(None, "/org/freedesktop/Notifications", NAME, name, value)
        return True

    session.register_object("/org/freedesktop/Notifications", spec.interfaces[0], called, None, None)
    session.call_sync(
        "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "RequestName",
        GLib.Variant("(su)", (NAME, 4)), GLib.VariantType.new("(u)"), Gio.DBusCallFlags.NONE, 1500, None,
    )
    if binary:
        subprocess.run([binary], check=True, timeout=3)
        GLib.timeout_add_seconds(4, loop.quit)
    else:
        print(json.dumps(os.environ["DBUS_SESSION_BUS_ADDRESS"]), flush=True)
        GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, signal)
    loop.run()


def receive(process, timeout=4):
    if not select.select([process.stdout], [], [], timeout)[0]:
        raise AssertionError("Expected a desktop notification on the private bus")
    return json.loads(process.stdout.readline())


@contextmanager
def isolated_notifications(env):
    if not shutil.which("dbus-run-session") or subprocess.run(
            ["/usr/bin/python3", "-c", "from gi.repository import Gio"]).returncode:
        raise unittest.SkipTest("Needs D-Bus and python3-gi")
    with subprocess.Popen(["dbus-run-session", "--", "/usr/bin/python3", __file__, "--mail"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as process:
        env["DBUS_SESSION_BUS_ADDRESS"] = receive(process)
        try:
            yield process
        finally:
            process.stdin.close()
            process.wait(timeout=4)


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
                [], {"suppress-sound": True}, 10000,
            ])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--receive":
        receive_on_private_bus(sys.argv[2])
    elif sys.argv[1:] == ["--mail"]:
        receive_on_private_bus()
    else:
        unittest.main()
