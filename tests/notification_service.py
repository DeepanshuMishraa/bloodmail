import json
import os
import sys

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

interface = "org.freedesktop.Notifications"


class Notifications(dbus.service.Object):
    serial = 0

    @dbus.service.method(interface, in_signature="susssasa{sv}i", out_signature="u")
    def Notify(self, app, replaces, icon, title, body, actions, hints, timeout):
        self.serial += 1
        print(json.dumps([app, title, body]))
        return self.serial

    @dbus.service.method(interface, in_signature="u")
    def CloseNotification(self, notification):
        pass

    @dbus.service.signal(interface, signature="us")
    def ActionInvoked(self, notification, action):
        pass


def command(stream, condition):
    if stream.readline() != "open\n":
        loop.quit()
        return False
    service.ActionInvoked(service.serial, "default")
    return True


DBusGMainLoop(set_as_default=True)
name = dbus.service.BusName(interface, bus=dbus.SessionBus())
service = Notifications(name, "/org/freedesktop/Notifications")
loop = GLib.MainLoop()
GLib.io_add_watch(sys.stdin, GLib.IO_IN | GLib.IO_HUP, command)
print(os.environ["DBUS_SESSION_BUS_ADDRESS"])
loop.run()
