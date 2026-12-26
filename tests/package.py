"""Verify the shipped native executable includes all four private font faces."""
from pathlib import Path
import os
import subprocess
import unittest

from mcp import EXE

FONTS = Path(__file__).resolve().parents[1] / "assets" / "fonts"


class Packaging(unittest.TestCase):
    def test_fonts_are_embedded(self):
        image = EXE.read_bytes()
        for font in ["Allo-Regular.otf", "Allo-Medium.otf", "Allo-SemiBold.otf", "GeistMono-Regular.ttf"]:
            self.assertTrue((FONTS / font).read_bytes() in image, font)

    def test_licenses_available_without_a_display(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("BLOODMAIL_") and k != "DISPLAY"}
        data = subprocess.check_output([EXE, "--font-licenses"], env=env, text=True, timeout=5)
        for notice in FONTS.glob("*-OFL.txt"):
            self.assertIn(notice.read_text().strip(), data)


if __name__ == "__main__":
    unittest.main()
