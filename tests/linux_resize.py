import os
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from Xlib import X, Xutil, display
from Xlib.ext import shape

WIDTH, HEIGHT = 2700, 1800


def wait(read, expected):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        actual = read()
        if actual == expected:
            return
        time.sleep(0.025)
    raise AssertionError(f"Expected {expected}, got {actual}")


@contextmanager
def run(args, env):
    with subprocess.Popen(args, env=env, stdout=subprocess.PIPE, text=True) as process:
        try:
            yield process
        finally:
            process.terminate()
            process.wait(timeout=5)


def xdo(env, *args):
    return subprocess.check_output(["xdotool", *map(str, args)], env=env, text=True, timeout=10).strip()


def check(app, scale):
    def px(n):
        return int(n * scale + 0.5)

    def geometry():
        origin = root.translate_coords(window, 0, 0)
        size = window.get_geometry()
        return origin.x, origin.y, size.width, size.height

    def cursor(x, y):
        xdo(host, "mousemove", x, y, "sleep", 0.10)
        return tuple(server.xfixes_get_cursor_image(root).cursor_image)

    def drag(x, y):
        xdo(host, "mousedown", 1, "sleep", 0.10, "mousemove", x, y, "sleep", 0.10, "mouseup", 1)

    def point(direction, size, inset):
        if not direction:
            return size // 2
        return inset if direction < 0 else size - 1 - inset

    wid = xdo(client, "search", "--sync", "--onlyvisible", "--pid", app.pid).splitlines()[0]
    window = server.create_resource_object("window", int(wid))
    x, y, w, h = geometry()
    assert (w, h) == (px(1140), px(740))
    arrow = cursor(x + w // 2, y + px(25))
    hand = cursor(x + w - px(21), y + px(25))
    assert hand != arrow
    images = []
    for dx, dy in [(-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0)]:
        inset = px(16) if dx and dy else px(8) - 1
        i = point(dx, w, inset)
        j = point(dy, h, px(8) - 1)
        mask = window.shape_get_rectangles(shape.SK.Bounding).rectangles
        assert not any(r.x == r.y == 0 for r in mask)
        assert any(r.x <= i < r.x + r.width and r.y <= j < r.y + r.height for r in mask)
        image = cursor(x + i, y + j)
        assert image not in (arrow, hand), (scale, dx, dy)
        if dx and dy:
            i, j = point(dx, w, px(6)), point(dy, h, px(6))
            assert cursor(x + i, y + j) == image
        images.append(image)
        drag(x + i + 24, y + j + 24)
        x += 24 if dx < 0 else 0
        y += 24 if dy < 0 else 0
        w += dx * 24
        h += dy * 24
        wait(geometry, (x, y, w, h))
    assert len(set(images[:4])) == len(set(images[4:])) == 4
    assert cursor(x + w // 2, y + px(25)) == arrow
    drag(x + w // 2 - 40, y + px(25) - 30)
    x -= 40
    y -= 30
    wait(geometry, (x, y, w, h))
    assert cursor(x + w - px(52), y + px(25)) == hand
    xdo(host, "click", 1)
    wait(geometry, (0, 0, WIDTH, HEIGHT))
    assert cursor(WIDTH - px(6), HEIGHT - px(6)) not in images
    drag(WIDTH - 100, HEIGHT - 100)
    assert geometry() == (0, 0, WIDTH, HEIGHT)
    assert cursor(WIDTH - px(52), px(25)) == hand
    xdo(host, "click", 1)
    wait(geometry, (x, y, w, h))
    assert cursor(x + w - px(83), y + px(25)) == hand
    xdo(host, "click", 1)
    wait(lambda: window.get_wm_state().state, Xutil.IconicState)
    xdo(client, "windowactivate", wid)
    wait(lambda: window.get_wm_state().state, Xutil.NormalState)
    assert cursor(x + w - px(21), y + px(25)) == hand
    xdo(host, "click", 1)
    assert app.wait(timeout=5) == 0


nested = "--xwayland" in sys.argv
with tempfile.TemporaryDirectory() as home:
    env = dict(os.environ, HOME=home, XDG_RUNTIME_DIR=home, XDG_CONFIG_HOME=home)
    env.pop("WAYLAND_DISPLAY", None)
    env.pop("DBUS_SESSION_BUS_ADDRESS", None)
    with run(["Xvfb", "-displayfd", "1", "-screen", "0", f"{WIDTH}x{HEIGHT}x24", "-noreset", "-nolisten", "tcp"], env) as xvfb:
        host = dict(env, DISPLAY=":" + xvfb.stdout.readline().strip(), XDG_SESSION_TYPE="x11")
        manager = ["openbox", "--sm-disable"]
        if nested:
            name = Path(home) / "display"
            manager = ["labwc", "-s", """sh -c 'echo "$DISPLAY" > "$XDG_RUNTIME_DIR/display"'"""]
            host.update(WLR_BACKENDS="x11", WLR_RENDERER="pixman")
        with run(manager, host):
            client = host.copy()
            if nested:
                wait(lambda: name.exists() and name.stat().st_size > 0, True)
                client.update(DISPLAY=name.read_text().strip(), XDG_SESSION_TYPE="wayland")
                output = xdo(host, "search", "--onlyvisible", "--maxdepth", 1, "--name", "^$").splitlines()[-1]
                xdo(host, "windowsize", output, WIDTH, HEIGHT)
            server = display.Display(client["DISPLAY"])
            server.xfixes_query_version()
            root = server.screen().root
            assert bool(server.query_extension("XWAYLAND")) == nested
            wait(lambda: root.get_geometry().width, WIDTH)
            ready = server.intern_atom("_NET_SUPPORTED" if nested else "_NET_CLIENT_LIST")
            wait(lambda: root.get_full_property(ready, X.AnyPropertyType) is not None, True)
            for scale in (1, 1.25, 1.5, 1.75, 2):
                print(f"{'XWayland' if nested else 'X11'} at {scale}×", flush=True)
                with run([sys.argv[1], "--demo"], dict(client, BLOODMAIL_HOME=home, BLOODMAIL_SCALE=str(scale))) as app:
                    check(app, scale)
