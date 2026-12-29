#!/usr/bin/env python3
"""Measure XTest key injection to first paint and the target pixel on Linux.

A pixel on the pinned sender's white tile becomes paper (reader or calendar),
dimmed (floating composer), raised (quick find), or a sender avatar on the next page.
Each frame is presented by one XCopyArea.
Verify both transitions for every sample. This includes the X server, polling
and scheduling but excludes a physical display, Gmail and the compositor.
"""
import argparse
import ctypes as c
from ctypes.util import find_library
import json
import math
import os
from pathlib import Path
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
os.environ.setdefault("BLOODMAIL_BIN", str(ROOT / "build/bloodmail-release"))
from desktop import Desktop, EXE
from pixels import Pixels


class Keyboard:
    def __init__(self, pixels):
        self.pixels = pixels
        self.display = pixels.display
        self.xtest = c.CDLL(find_library("Xtst"))
        self.xtest.XTestFakeKeyEvent.argtypes = [c.c_void_p, c.c_uint, c.c_int, c.c_ulong]
        x = self.x = pixels.lib
        x.XStringToKeysym.argtypes = [c.c_char_p]
        x.XStringToKeysym.restype = c.c_ulong
        x.XKeysymToKeycode.argtypes = [c.c_void_p, c.c_ulong]
        x.XKeysymToKeycode.restype = c.c_ubyte
        x.XFlush.argtypes = [c.c_void_p]
        self.keys = {}
        for name in ("Return", "Escape", "Control_L", "k", "n", "1", "2", "bracketleft", "bracketright"):
            code = x.XKeysymToKeycode(self.display, x.XStringToKeysym(name.encode()))
            if not code:
                raise RuntimeError(f"No key code for {name}")
            self.keys[name] = code

    def transition(self, chord, before, expected):
        if self.pixels.at(262, 119) != before:
            raise RuntimeError(f"Unexpected initial screen for {chord}")
        keys = [self.keys[name] for name in chord.split("+")]
        start = time.perf_counter_ns()
        for down, sequence in ((1, keys), (0, reversed(keys))):
            for key in sequence:
                if not self.xtest.XTestFakeKeyEvent(self.display, key, down, 0):
                    raise RuntimeError("XTest injection failed")
        self.x.XFlush(self.display)
        first_change = None
        target = None
        while True:
            observed = self.pixels.at(262, 119)
            elapsed = (time.perf_counter_ns() - start) / 1e6
            if observed != before and first_change is None:
                first_change = elapsed
            # A fade can briefly pass through the target color. Require
            # two frame intervals of stability before reversing direction,
            # but keep the timestamp of the first matching frame.
            if observed != expected:
                target = None
            elif target is None:
                target = elapsed
            elif elapsed - target >= 35:
                return first_change, target
            if elapsed >= 1500:
                raise TimeoutError(f"{chord} gave {observed:06x}, expected {expected:06x}")
            time.sleep(.002 if target is not None else .00015)


def quantiles(values):
    ordered = sorted(values)
    return dict(p50_ms=round(statistics.median(ordered), 3),
                p95_ms=round(ordered[math.ceil(0.95 * len(ordered)) - 1], 3),
                max_ms=round(ordered[-1], 3))


def run(scale, samples, full):
    ui = Desktop(scale)
    pixels = None
    try:
        ui.start(*(["--full-inbox"] if full else []))
        pixels = Pixels(ui)
        keyboard = Keyboard(pixels)
        result = dict(binary_bytes=EXE.stat().st_size, scale=scale,
                      screen="1140x708 logical", mode="demo", full_inbox=full,
                      samples_per_transition=samples, warmup=3, actions={})
        actions = [
            ("open_message", "Return", 0x1A1A1A, "Escape"),
            ("quick_find", "Control_L+k", 0x222222, "Escape"),
            ("calendar", "Control_L+2", 0x1A1A1A, "Control_L+1"),
            ("new_message", "n", 0x9E9FA0, "Escape"),
        ]
        if full:
            actions.append(("mail_page", "bracketright", 0x413924, "bracketleft"))
        for name, forward, expected, back in actions:
            opening, closing = [], []
            for _ in range(samples + result["warmup"]):
                opening.append(keyboard.transition(forward, 0xFFFFFF, expected))
                closing.append(keyboard.transition(back, expected, 0xFFFFFF))
            start_open, finish_open = zip(*opening[-samples:])
            start_close, finish_close = zip(*closing[-samples:])
            result["actions"][name] = dict(open=quantiles(finish_open), close=quantiles(finish_close),
                                           first_open=quantiles(start_open), first_close=quantiles(start_close))
        return result
    finally:
        if pixels:
            pixels.close()
        ui.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full-inbox", action="store_true")
    parser.add_argument("--scale", type=int, choices=[1, 2], default=1)
    parser.add_argument("--samples", type=int, default=100)
    options = parser.parse_args()
    if options.samples < 1:
        parser.error("Use a positive sample count.")
    print(json.dumps(run(options.scale, options.samples, options.full_inbox), indent=2))
