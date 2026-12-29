"""Verify the authored sounds without playing anything on a real speaker."""
from ctypes.util import find_library
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave

ROOT = Path(__file__).resolve().parents[1]


def file_speaker(env, folder):
    config, raw = folder / "test-asound.conf", folder / "out.raw"
    config.write_text('pcm.!default { type file slave.pcm { type null } file "' + str(raw) + '" format raw }\n')
    env["ALSA_CONFIG_PATH"] = str(config)
    env.pop("PULSE_SERVER", None)
    env.pop("XDG_RUNTIME_DIR", None)
    return raw


class SoundOutput(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "linux" and shutil.which("clang") and find_library("asound"),
                         "Requires clang and the ALSA null device")
    def test_device_playback_matches_every_cue_and_stops_when_idle(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            env = os.environ.copy()
            raw = file_speaker(env, folder)
            exe = folder / "speaker"
            subprocess.run(["clang", "-O2", "-Wall", "-Wextra", "-Werror", "-std=c23", "-D_GNU_SOURCE",
                            "-Inative", "tests/sounds.c", "-pthread", "-ldl", "-o", exe], cwd=ROOT, check=True)
            subprocess.run([exe, raw], env=env, timeout=15, check=True)

    def test_device_and_notification_center_share_an_exact_sound_bank(self):
        bank = (ROOT / "assets/interactions.pcm").read_bytes()
        header = (ROOT / "native/sound_bank.h").read_text()
        names = re.findall(r"\{(\d+), (\d+), \d+\}, // (\w+)", header)
        ids = (ROOT / "src/ui/sound_ids.blood").read_text()
        self.assertIn((ROOT / "packages/ruido/LICENSE").read_bytes(), bank)
        self.assertGreaterEqual(len(names), 20)
        self.assertLess(len(bank), 600_000)
        with tempfile.TemporaryDirectory() as work:
            subprocess.run([sys.executable, ROOT / "tools/compile_sounds.py", "--notifications", work], check=True)
            for i, (start, frames, name) in enumerate(names, 1):
                self.assertIn(f"CUE_{name.upper()}: i32 = {i}", ids)
                if name in ("inbox", "event"):
                    filename = "arrival.wav" if name == "inbox" else "reminder.wav"
                    with wave.open(str(Path(work) / filename), "rb") as wav:
                        self.assertEqual(wav.getparams()[:3], (2, 2, 24000))
                        self.assertEqual(wav.readframes(wav.getnframes()), bank[int(start):int(start)+int(frames)*4])
