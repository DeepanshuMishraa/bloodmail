"""Read the native contents of a test window directly from its private X server."""
import ctypes as c
from ctypes.util import find_library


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
