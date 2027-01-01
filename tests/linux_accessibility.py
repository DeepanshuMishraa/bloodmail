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


def tab_to(name, key="Tab"):
    current = focus("")
    for _ in range(50):
        if current.name.startswith(name):
            return current
        assert xdo("getwindowfocus") == window
        xdo("key", key)
        current = wait(lambda: next((a for a in nodes(frame) if a != current
                                     and a.getState().contains(at.STATE_FOCUSED)), None))
    raise AssertionError(f"Tab did not reach {name}")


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
    focus("Read, Dropbox", "Home")
    focus("Unread, Amazon.nl", "Down")
    focus("Inbox, ", "Escape")
    for checked in (False, True):
        tab_to("View options", "shift+Tab")
        xdo("key", "Return")
        focus("Detailed rows", "Down")
        pinned = focus("Pinned first", "Down")
        assert pinned.getRole() == at.ROLE_CHECK_MENU_ITEM
        assert pinned.getState().contains(at.STATE_CHECKED) == checked
        focus("View options", "Escape" if checked else "Return")
    focus("Unread, Amazon.nl", "Home")
    focus("Read, The Browser Company", "Down")
    row = focus("Unread, Priya Bennett", "Down")
    assert row.getRole() == at.ROLE_LIST_ITEM and row.getState().contains(at.STATE_SELECTED)
    assert "unread:true" in row.getAttributes()
    message = focus("Priya Bennett", "Return")
    assert message.getState().contains(at.STATE_READ_ONLY)
    assert "Can you make Thursday afternoon?" in message.queryText().getText(0, -1)
    reader = message.queryText()
    text = reader.getText(0, -1)
    offset = text.index("reserved")
    sentence = "I’ve reserved the library for our design review."
    for value, start, end in (
        reader.getStringAtOffset(offset, at.TEXT_GRANULARITY_SENTENCE),
        reader.getTextAtOffset(offset, at.TEXT_BOUNDARY_SENTENCE_START),
        reader.getTextAtOffset(offset, at.TEXT_BOUNDARY_SENTENCE_END),
    ):
        assert value == text[start:end] and value.strip() == sentence
    line, _, _ = reader.getStringAtOffset(offset, at.TEXT_GRANULARITY_LINE)
    assert sentence in line and "The light is lovely" in line
    xdo("key", "ctrl+a")
    wait(lambda: reader if reader.getNSelections() == 1 else None)
    assert tuple(reader.getSelection(0)) == (0, len(text))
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
    focus("Reply body", "r")
    xdo("key", "ctrl+shift+Return")
    original = wait(lambda: next((a for a in frame if a.name == "Original message"), None))
    assert original.getState().contains(at.STATE_READ_ONLY)
    assert sentence in original.queryText().getText(0, -1)
    recipient, = [a for a in frame if a.name == "To"]
    assert recipient.queryText().getText(0, -1) == "priya@example.com"
    left = original.queryComponent().getExtents(at.WINDOW_COORDS)
    right = recipient.queryComponent().getExtents(at.WINDOW_COORDS)
    assert left.x + left.width <= right.x
    focus("Priya Bennett", "Escape")
    general = focus("General", "ctrl+comma")
    assert general.getRole() == at.ROLE_PAGE_TAB and general.getState().contains(at.STATE_SELECTED)
    focus("Privacy", "Tab")
    focus("General", "shift+Tab")
    tab_to("Interface font")
    focus("Allo", "Return")
    search = focus("Search fonts", "ctrl+f")
    xdo("key", "a", "l", "l", "o")
    wait(lambda: search if search.queryText().getText(0, -1) == "allo" else None)
    assert search.getState().contains(at.STATE_FOCUSED)
    focus("Allo", "Down")
    focus("Interface font", "Escape")
    focus("Priya Bennett", "Escape")
    row = focus("Read, Priya Bennett", "Escape")
    assert "unread:false" in row.getAttributes()
    focus("Unread, Priya Bennett", "u")
    xdo("key", "v")
    choice = focus("All mail", "Down")
    assert choice.getRole() == at.ROLE_RADIO_MENU_ITEM and choice.getState().contains(at.STATE_CHECKED)
    command = focus("New view", "Down")
    assert command.getRole() == at.ROLE_MENU_ITEM and not command.getState().contains(at.STATE_CHECKABLE)
    xdo("key", "Escape")
    xdo("windowsize", window, "560", "420")
    xdo("key", "ctrl+2", "ctrl+b")
    calendar = focus("Work", "Down")
    assert calendar.getRole() == at.ROLE_CHECK_MENU_ITEM and calendar.getState().contains(at.STATE_CHECKED)
    assert not next(a for a in frame if a.name == "Holidays").getState().contains(at.STATE_CHECKED)
    focus("Personal", "Down")

print("Linux AT-SPI setup, mail, reply, dialogs and settings passed.")
