import os
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager

import pyatspi as at
from gi.repository import GLib


def wait(read):
    until = time.monotonic() + 6
    while time.monotonic() < until:
        while GLib.MainContext.default().iteration(False):
            pass
        try:
            value = read()
            if value is not None:
                return value
        except (GLib.Error, IndexError):
            pass
        time.sleep(0.04)
    raise AssertionError("AT-SPI did not report the expected state")


def xdo(*args):
    return subprocess.check_output(["xdotool", *args], text=True, timeout=8).strip()


@contextmanager
def client(*args):
    with tempfile.TemporaryDirectory() as home:
        env = dict(os.environ, BLOODMAIL_HOME=home, XDG_RUNTIME_DIR=home)
        app = subprocess.Popen([sys.argv[1], *args], env=env)
        try:
            window = xdo("search", "--sync", "--onlyvisible", "--pid", str(app.pid)).splitlines()[0]
            xdo("windowfocus", "--sync", window)
            desktop = at.Registry.getDesktop(0)
            frame = wait(lambda: next((a[0] for a in desktop if a.get_process_id() == app.pid), None))
            yield frame, window
        finally:
            app.terminate()
            app.wait(timeout=5)


def nodes(frame):
    for item in frame:
        if item.getRole() == at.ROLE_DIALOG:
            yield from item
        else:
            yield item


def focus(name, key=None):
    if key:
        assert xdo("getwindowfocus") == window
        xdo("key", key)
    return wait(lambda: next((a for a in nodes(frame)
                              if a.name.startswith(name) and a.getState().contains(at.STATE_FOCUSED)), None))


with client() as (frame, window):
    xdo("windowsize", window, "560", "420")
    focus("Google", "Tab")
    focus("Microsoft", "Tab")
    field = focus("Microsoft application ID", "Return")
    assert field.getRole() == at.ROLE_ENTRY
    xdo("key", "Return")
    alert = wait(lambda: next((a for a in frame if a.getRole() == at.ROLE_ALERT), None))
    assert "Microsoft Entra" in alert.name and field.getState().contains(at.STATE_INVALID_ENTRY)
    focus("Microsoft", "Escape")
    focus("Fastmail", "Tab")
    focus("Email address", "Return")
    secret = focus("App password", "Tab")
    assert secret.getRole() == at.ROLE_PASSWORD_TEXT and "Text" not in secret.get_interfaces()

with client("--demo") as (frame, window):
    focus("Inbox, ")
    focus("Unread, Amazon.nl", "Home")
    focus("Read, The Browser Company", "Down")
    row = focus("Unread, Priya Bennett", "Down")
    assert row.getRole() == at.ROLE_LIST_ITEM and row.getState().contains(at.STATE_SELECTED)
    assert "unread:true" in row.getAttributes()
    message = focus("Priya Bennett", "Return")
    assert message.getState().contains(at.STATE_READ_ONLY)
    assert "Can you make Thursday afternoon?" in message.queryText().getText(0, -1)
    focus("Reply body", "r")
    focus("Subject", "shift+Tab")
    focus("Reply body", "Tab")
    focus("Show beside original", "F6")
    focus("Reply body", "F6")
    xdo("key", "h", "i")
    cancel = focus("Cancel", "Escape")
    assert cancel.parent.getRole() == at.ROLE_DIALOG and "Discard changes?" in cancel.parent.name
    draft = focus("Reply body", "Escape").queryText()
    assert draft.getText(0, -1) == "hi" and draft.caretOffset == 2
    xdo("key", "ctrl+a")
    wait(lambda: draft if draft.getNSelections() == 1 else None)
    assert tuple(draft.getSelection(0)) == (0, 2)
    xdo("key", "Right")
    focus("Cancel", "Escape")
    focus("Discard", "Tab")
    focus("Priya Bennett", "Return")
    general = focus("General", "ctrl+comma")
    assert general.getRole() == at.ROLE_PAGE_TAB and general.getState().contains(at.STATE_SELECTED)
    focus("Privacy", "Tab")
    focus("General", "shift+Tab")
    focus("Priya Bennett", "Escape")
    row = focus("Read, Priya Bennett", "Escape")
    assert "unread:false" in row.getAttributes()
    focus("Unread, Priya Bennett", "u")

print("Linux AT-SPI setup, mail, reply, dialogs and settings passed.")
