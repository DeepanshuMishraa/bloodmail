"""Read the native contents of a test window directly from its private X server."""
import ctypes as c
from ctypes.util import find_library


def assert_blue_button(case, pixels, x, top, height):
    """Sample through the rim, short reflection, opaque face and lower edge."""
    for dy, expected in ((0, 0xADBFFF), (1, 0x4D77FF), (height // 2, 0x085EFC),
                         (height - 2, 0x0957EB), (height - 1, 0x184EB4)):
        actual = pixels.at(x, top + dy)
        # XRender samples pixel centers, which differ at 1x and 2x.
        error = max(abs(((actual >> n) & 255) - ((expected >> n) & 255)) for n in (16, 8, 0))
        case.assertLessEqual(error, 6, f"({x}, {top + dy}): #{actual:06x} vs #{expected:06x}")


class Pixels:
    def __init__(self, desktop):
        lib = self.lib = c.CDLL(find_library("X11"))
        lib.XOpenDisplay.argtypes = [c.c_char_p]
        lib.XOpenDisplay.restype = c.c_void_p
        lib.XCloseDisplay.argtypes = [c.c_void_p]
        lib.XGetImage.argtypes = [c.c_void_p, c.c_ulong, c.c_int, c.c_int,
                                  c.c_uint, c.c_uint, c.c_ulong, c.c_int]
        lib.XGetImage.restype = c.c_void_p
        lib.XGetPixel.argtypes = [c.c_void_p, c.c_int, c.c_int]
        lib.XGetPixel.restype = c.c_ulong
        lib.XDestroyImage.argtypes = [c.c_void_p]
        self.display = lib.XOpenDisplay(desktop.env["DISPLAY"].encode())
        if not self.display:
            raise OSError("Could not open private X display")
        self.ui = desktop

    def close(self):
        if self.display:
            self.lib.XCloseDisplay(self.display)
            self.display = None

    def at(self, x, y):
        image = self.lib.XGetImage(self.display, int(self.ui.wid),
                                   x * self.ui.scale, y * self.ui.scale, 1, 1, -1, 2)
        if not image:
            raise OSError("Could not read the test window")
        try:
            return self.lib.XGetPixel(image, 0, 0) & 0xFFFFFF
        finally:
            self.lib.XDestroyImage(image)

    def root(self):
        self.lib.XDefaultRootWindow.argtypes = [c.c_void_p]
        self.lib.XDefaultRootWindow.restype = c.c_ulong
        return self.lib.XDefaultRootWindow(self.display)

    def watch_paints(self):
        """Use a separate X client to observe real screen updates, not app counters."""
        name = find_library("Xdamage")
        if not name:
            return False
        lib = self.damage = c.CDLL(name)
        lib.XDamageQueryExtension.argtypes = [c.c_void_p, c.POINTER(c.c_int), c.POINTER(c.c_int)]
        lib.XDamageCreate.argtypes = [c.c_void_p, c.c_ulong, c.c_int]
        lib.XDamageCreate.restype = c.c_ulong
        self.lib.XSync.argtypes = [c.c_void_p, c.c_int]
        self.lib.XCheckTypedEvent.argtypes = [c.c_void_p, c.c_int, c.c_void_p]
        base, error = c.c_int(), c.c_int()
        if not lib.XDamageQueryExtension(self.display, c.byref(base), c.byref(error)):
            return False
        self.notify = base.value
        lib.XDamageCreate(self.display, int(self.ui.wid), 0)
        self.paints()
        return True

    def paints(self):
        self.lib.XSync(self.display, 0)
        event = (c.c_long * 24)()
        count = 0
        while self.lib.XCheckTypedEvent(self.display, self.notify, c.byref(event)):
            count += 1
        return count
