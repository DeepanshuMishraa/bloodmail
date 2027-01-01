import os
import sys

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

interface = "org.freedesktop.Notifications"


class Notifications(dbus.service.Object):
    @dbus.service.method(interface, in_signature="susssasa{sv}i", out_signature="u")
    def Notify(self, app, replaces, icon, title, body, actions, hints, timeout):
        GLib.idle_add(self.dismiss)
        return 1

    @dbus.service.signal(interface, signature="uu")
    def NotificationClosed(self, notification, reason):
        pass

    def dismiss(self):
        self.NotificationClosed(1, 2)
        print("dismissed")


def update_badge(uri, properties, message):
    count = properties.get("count")
    visible = properties.get("count-visible")
    valid = (
        message.get_signature() == "sa{sv}"
        and uri == "application://bloodmail.desktop"
        and set(properties) == {"count", "count-visible"}
        and isinstance(count, dbus.Int64)
        and count >= 0
        and isinstance(visible, dbus.Boolean)
        and bool(visible) == (count > 0)
    )
    with open(os.path.join(os.environ["BLOODMAIL_HOME"], "badges"), "a") as events:
        print(count if valid else "invalid badge", file=events)


def command(stream, condition):
    if stream.readline() == "launcher\n":
        bus.request_name("com.canonical.Unity")
        return True
    loop.quit()
    return False


DBusGMainLoop(set_as_default=True)
bus = dbus.SessionBus()
name = dbus.service.BusName(interface, bus=bus)
service = Notifications(name, "/org/freedesktop/Notifications")
bus.add_signal_receiver(update_badge, "Update", "com.canonical.Unity.LauncherEntry", message_keyword="message")
loop = GLib.MainLoop()
GLib.io_add_watch(sys.stdin, GLib.IO_IN | GLib.IO_HUP, command)
print(os.environ["DBUS_SESSION_BUS_ADDRESS"])
loop.run()
