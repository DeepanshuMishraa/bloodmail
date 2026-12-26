"""Verify every packed raster byte against the private Solid and sender SVGs."""
from importlib.util import find_spec
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))


@unittest.skipUnless(shutil.which("cc") and find_spec("cairosvg"), "Requires C compiler and CairoSVG")
class RasterTests(unittest.TestCase):
    def test_lossless_at_both_scales(self):
        from compile_assets import render
        program = r"""
#include "pixels.h"
int main(void) {
    uint8_t bytes[BM_ICON_CAPACITY];
    for (size_t i = 0; i < sizeof bitmaps / sizeof bitmaps[0]; ++i) {
        const Bitmap *b = &bitmaps[i];
        for (int high = 0; high < 2; ++high) {
            unsigned n = b->size * (1 + high);
            unsigned len = n * n * b->channels;
            if (bm_unpack(b, high, bytes, len - 1)) return 1;
            if (!bm_unpack(b, high, bytes, sizeof bytes)) return 2;
            if (fwrite(bytes, 1, len, stdout) != len) return 3;
        }
    }
}
"""
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d) / "read-pixels"
            subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-I", ROOT / "native",
                            "-x", "c", "-", "-o", exe], input=program.encode(), check=True)
            data = subprocess.check_output([exe])
        offset = 0
        for group, mask, size in (("glyphwork", True, 16), ("senders", False, 24)):
            for path in sorted((ROOT / "assets" / group).glob("*.svg")):
                for scale in (1, 2):
                    with self.subTest(asset=path.name, scale=scale):
                        expected = render(path, size * scale, mask)
                        self.assertEqual(expected, data[offset:offset+len(expected)])
                        offset += len(expected)
        self.assertEqual(len(data), offset)


if __name__ == "__main__":
    unittest.main()
