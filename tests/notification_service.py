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

    @dbus.service.method("org.freedesktop.DBus.Properties", in_signature="ss", out_signature="v")
    def Get(self, name, prop):
        if name != interface or prop != "Inhibited":
            raise dbus.exceptions.DBusException("Unknown property")
        checks.append("plasma")
        return dbus.Boolean("--dnd" in sys.argv)

    @dbus.service.method(interface, in_signature="susssasa{sv}i", out_signature="u")
    def Notify(self, app, replaces, icon, title, body, actions, hints, timeout):
        self.serial += 1
        if "--sounds" in sys.argv:
            sounds.append("silent" if hints.get("suppress-sound") else hints.get("sound-name", "default"))
            if len(sounds) == 2:
                print(json.dumps(sounds))
        else:
            print(json.dumps([app, title, body]))
        return self.serial

    @dbus.service.method(interface, in_signature="u")
    def CloseNotification(self, notification):
        pass

    @dbus.service.signal(interface, signature="us")
    def ActionInvoked(self, notification, action):
        pass


class Portal(dbus.service.Object):
    @dbus.service.method("org.freedesktop.portal.Settings", in_signature="ss", out_signature="v")
    def ReadOne(self, namespace, key):
        if namespace != "org.gnome.desktop.notifications" or key != "show-banners":
            raise dbus.exceptions.DBusException("Unknown key")
        checks.append("gnome")
        return dbus.Boolean("--dnd" not in sys.argv)


def command(stream, condition):
    action = stream.readline()
    if action == "checks\n":
        print(json.dumps(checks))
        return True
    if action != "open\n":
        loop.quit()
        return False
    service.ActionInvoked(service.serial, "default")
    return True


DBusGMainLoop(set_as_default=True)
sounds = []
checks = []
name = dbus.service.BusName(interface, bus=dbus.SessionBus())
service = Notifications(name, "/org/freedesktop/Notifications")
if "--sounds" in sys.argv:
    portal_name = dbus.service.BusName("org.freedesktop.portal.Desktop", bus=dbus.SessionBus())
    portal = Portal(portal_name, "/org/freedesktop/portal/desktop")
loop = GLib.MainLoop()
GLib.io_add_watch(sys.stdin, GLib.IO_IN | GLib.IO_HUP, command)
print(os.environ["DBUS_SESSION_BUS_ADDRESS"])
loop.run()
