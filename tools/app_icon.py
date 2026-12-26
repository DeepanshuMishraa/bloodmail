#!/usr/bin/env python3
"""Package the Bloodmail app icon as PNG, ICNS and ICO with librsvg."""
import argparse
import base64
from pathlib import Path
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--check", action="store_true")
args = parser.parse_args()


def write(name, data):
    path = ASSETS / name
    if args.check:
        if path.read_bytes() != data:
            raise SystemExit(f"Regenerate {name} with tools/app_icon.py")
    else:
        path.write_bytes(data)


def render(size):
    # Use a little more of the canvas for menu and small taskbar icons.
    inset = size // 16 if size <= 32 else 0
    side = str(size + inset * 2)
    return subprocess.check_output(["rsvg-convert", "-w", side, "-h", side,
                                    "--page-width", str(size), "--page-height", str(size),
                                    f"--left={-inset}", f"--top={-inset}", ASSETS / "icon.svg"])


sizes = (16, 24, 32, 48, 64, 128, 256, 512, 1024)
png = {n: render(n) for n in sizes}
write("bloodmail.png", png[256])

entries = [(b"icp4", 16), (b"icp5", 32), (b"icp6", 64),
           (b"ic07", 128), (b"ic08", 256), (b"ic09", 512), (b"ic10", 1024),
           (b"ic11", 32), (b"ic12", 64), (b"ic13", 256), (b"ic14", 512)]
data = b"".join(struct.pack(">4sI", tag, len(png[n]) + 8) + png[n] for tag, n in entries)
write("Bloodmail.icns", struct.pack(">4sI", b"icns", len(data) + 8) + data)
entries = sizes[:7]
head = struct.pack("<HHH", 0, 1, len(entries))
payload = b""
for n in entries:
    offset = 6 + len(entries) * 16 + len(payload)
    head += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(png[n]), offset)
    payload += png[n]
write("bloodmail.ico", head + payload)

# EWMH's _NET_WM_ICON is an unpremultiplied CARDINAL array. Unpack a small
# copy at build time so launching the app needs no PNG decoder or file I/O.
from io import BytesIO
import cairocffi as cairo

tile = cairo.ImageSurface.create_from_png(BytesIO(png[48]))
rgba = bytearray()
for pixel, in struct.iter_unpack("=I", bytes(tile.get_data())):
    a = pixel >> 24
    def straight(v):
        return min(255, ((v & 255) * 255 + a // 2) // a) if a else 0
    rgba.extend((a, straight(pixel >> 16), straight(pixel >> 8), straight(pixel)))
write("bloodmail.argb", rgba)

# Ship the transparent mark at 2x in the hosts' native premultiplied format.
# This keeps the full artwork and a PNG decoder off the startup path.
source = base64.b64encode((ASSETS / "mascot.png").read_bytes()).decode("ascii")
wrapper = f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
    width="256" height="256"><image width="256" height="256"
    xlink:href="data:image/png;base64,{source}"/></svg>"""
mark = subprocess.check_output(["rsvg-convert"], input=wrapper.encode())
surface = cairo.ImageSurface.create_from_png(BytesIO(mark))
assert surface.get_width() == surface.get_height() == 256
write("welcome.bgra", b"".join(struct.pack("<I", value)
                             for value, in struct.iter_unpack("=I", surface.get_data())))

# The system browser cannot use an application resource URL. Include a small
# transparent copy in the self-contained loopback response instead.
small = subprocess.check_output(["rsvg-convert", "-w", "112", "-h", "112"], input=wrapper.encode())
encoded = base64.b64encode(small)
write("return-mark.inc", b"".join(b'"' + encoded[i:i + 96] + b'"\n' for i in range(0, len(encoded), 96)))
