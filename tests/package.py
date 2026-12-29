"""Verify the shipped native executable includes all four private font faces."""
from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zlib

from mcp import EXE

FONTS = Path(__file__).resolve().parents[1] / "assets" / "fonts"


class Packaging(unittest.TestCase):
    def test_fonts_are_embedded(self):
        image = EXE.read_bytes()
        # The Linux release compresses each embedded face independently.
        # Decode the shipped bytes, regardless of gzip version or metadata.
        packed = []
        for m in re.finditer(b"\x1f\x8b\x08", image):
            stream = zlib.decompressobj(31)
            try:
                face = stream.decompress(image[m.start():m.start() + 524288], 524288)
            except zlib.error:
                continue
            if stream.eof:
                packed.append(face)
        for font in ["Allo-Regular.otf", "Allo-Medium.otf", "Allo-SemiBold.otf", "GeistMono-Regular.ttf"]:
            original = (FONTS / font).read_bytes()
            self.assertTrue(original in image or original in packed, font)

    def test_size_limit_includes_every_resource_and_accepts_exactly_ten_decimal_mb(self):
        checker = FONTS.parents[1] / "tools" / "stage_build.py"
        with tempfile.TemporaryDirectory() as work:
            app = Path(work) / "Bloodmail.app"
            assets = app / "Contents" / "Frameworks"
            assets.mkdir(parents=True)
            executable = app / "bloodmail"
            library = assets / "library with spaces"
            with executable.open("wb") as file:
                file.truncate(9_000_000)
            with library.open("wb") as file:
                file.truncate(1_000_000)
            def check(path):
                return subprocess.run([sys.executable, checker, "--check-size", path], capture_output=True, timeout=5)
            self.assertEqual(check(app).returncode, 0)
            with library.open("ab") as file:
                file.write(b"x")
            self.assertNotEqual(check(app).returncode, 0)
            self.assertEqual(check(executable).returncode, 0)
            with executable.open("wb") as file:
                file.truncate(10_000_001)
            self.assertNotEqual(check(executable).returncode, 0)
            self.assertNotEqual(check(app / "missing").returncode, 0)

    def test_licenses_available_without_a_display(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("BLOODMAIL_") and k != "DISPLAY"}
        data = subprocess.check_output([EXE, "--font-licenses"], env=env, text=True, timeout=5)
        for notice in FONTS.glob("*-OFL.txt"):
            self.assertIn(notice.read_text().strip(), data)


if __name__ == "__main__":
    unittest.main()
