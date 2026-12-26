"""Run the Mac display list checks with Apple Foundation or GNUstep."""
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DisplayListTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("clang") and (sys.platform == "darwin" or
                         (shutil.which("gnustep-config") and shutil.which("gcc"))),
                         "Requires clang and Foundation or GNUstep")
    def test_intermediate_frame_damage(self):
        if sys.platform == "darwin":
            flags = ["-framework", "Foundation"]
        else:
            include = subprocess.check_output(["gcc", "-print-file-name=include"], text=True).strip()
            flags = ["-I" + include]
            for option in ("--objc-flags", "--base-libs"):
                flags.extend(shlex.split(subprocess.check_output(["gnustep-config", option], text=True)))
        with tempfile.TemporaryDirectory() as work:
            exe = Path(work) / "scene"
            subprocess.run(["clang", "-std=c23", "-I", ROOT / "native", ROOT / "tests/mac_scene.m",
                            *flags, "-o", exe], cwd=work, check=True)
            subprocess.run([exe], cwd=work, check=True, timeout=5)
