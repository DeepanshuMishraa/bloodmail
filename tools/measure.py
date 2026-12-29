#!/usr/bin/env python3
"""Replay synthetic input against a release build in a private Linux X server."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
os.environ.setdefault("BLOODMAIL_BIN", str(ROOT / "build/bloodmail-release"))
from desktop import Desktop, EXE


def pid_clock(pid):
    # Process CPU time accounts for all threads. The launcher, xdotool and X
    # server are separate processes. Don't infer peaks from coarse ps ticks.
    identifier = ctypes.c_int()
    result = ctypes.CDLL(None).clock_getcpuclockid(pid, ctypes.byref(identifier))
    if result:
        raise OSError(result, os.strerror(result))
    return lambda: time.clock_gettime_ns(identifier.value)


def footprint(pid):
    data = {}
    # VmRSS and VmHWM use asynchronously updated kernel counters. Use the
    # page walk for current RSS and retain the largest observation as well.
    for name in ("status", "smaps_rollup"):
        for line in Path(f"/proc/{pid}/{name}").read_text().splitlines():
            key, _, value = line.partition(":")
            if key in {"Rss", "VmRSS", "VmHWM", "Pss", "Anonymous", "Private_Dirty", "Private_Clean"}:
                data[key] = int(value.split()[0]) * 1024
    return data


def memory(pid, previous_peak=0):
    data = footprint(pid)
    return data["Rss"], max(previous_peak, data["VmHWM"], data["VmRSS"], data["Rss"])


def budget_violations(result):
    issues = []
    if result.get("activity", {}).get("peak_1s_percent", 0) > 3:
        issues.append("Sync replay CPU peak exceeds 3%")
    for name, row in result["phases"].items():
        if row["rss_bytes"] > 4_000_000:
            issues.append(f"{name} RSS exceeds 4 MB")
        if row["high_water_bytes"] > 8_000_000:
            issues.append(f"{name} process peak exceeds 8 MB")
        if row.get("peak_1s_percent", 0) > 3:
            issues.append(f"{name} CPU peak exceeds 3%")
        if name.endswith("_idle"):
            if round(row["one_core_percent"], 1) != 0:
                issues.append(f"{name} CPU exceeds 0.0% at one decimal place")
            if row["rss_delta_bytes"] > 0:
                issues.append(f"{name} RSS increased during idle")
    return issues


def run(scale, seconds, hz, full, welcome=False, plain=False):
    ui = Desktop(scale)
    try:
        if plain and welcome:
            (Path(ui.home.name) / "blood-mode").write_text("off")
        ui.start(*(["--full-inbox"] if full else []), demo=not welcome)
        if plain and not welcome:
            ui.key("ctrl+comma")
            ui.click(266, 445)
            time.sleep(.32)
            ui.key("Escape")
            time.sleep(.32)
        pid = ui.app.pid
        cpu = pid_clock(pid)
        result = dict(binary_bytes=EXE.stat().st_size, scale=scale,
                      screen="1140x708 logical", mode="welcome" if welcome else "demo", full_inbox=full, blood_mode=not plain, phases={})
        peak = 0

        def phase(name, duration, step=None):
            nonlocal peak
            initial = footprint(pid)
            peak = max(peak, initial["VmHWM"], initial["Rss"])
            begin = time.monotonic()
            start = cpu()
            times = [(begin, start)]
            events = 0
            samples = max(round(duration * hz), 1)
            for i in range(samples):
                if step:
                    step(i)
                    events += 1
                deadline = begin + duration * (i+1) / samples
                time.sleep(max(0, deadline - time.monotonic()))
                times.append((time.monotonic(), cpu()))
                if i % max(1, hz // 10) == 0:
                    _, peak = memory(pid, peak)
            elapsed = times[-1][0] - begin
            def percent(a, b):
                return (b[1] - a[1]) / 1e7 / (b[0] - a[0])
            state = footprint(pid)
            rss = state["Rss"]
            peak = max(peak, state["VmHWM"], state["VmRSS"], rss)
            result["phases"][name] = {
                "seconds": round(elapsed, 3), "steps": events,
                "one_core_percent": round(percent(times[0], times[-1]), 3),
                "peak_1s_percent": round(max(percent(a, b) for a, b in zip(times, times[hz:])), 3),
                "rss_bytes": rss, "high_water_bytes": peak,
                "rss_delta_bytes": rss - initial["Rss"], "pss_bytes": state["Pss"],
                "anonymous_bytes": state["Anonymous"],
                "private_bytes": state["Private_Dirty"] + state["Private_Clean"],
            }

        def hover(i):
            ui.xdo("mousemove", "--window", ui.wid, 523 * scale, (120 + 48 * (i % 3)) * scale)

        def scroll(i):
            btn = 5 if i % 16 < 8 else 4
            ui.xdo("mousedown", btn, "mouseup", btn)

        def keys(seq):
            return lambda i: ui.xdo("key", "--delay", "0", seq[i % len(seq)])

        if welcome:
            # Keep launch and visible movement in the report. Measure the
            # quiet window separately after the final droplet has landed.
            phase("welcome_motion", max(8, seconds))
            phase("welcome_idle", seconds)
            ui.click(570, 516)
            time.sleep(0.3)
            phase("permissions_idle", seconds)
            return result

        phase("inbox_entry", 5)
        phase("inbox_idle", seconds)
        phase("inbox_hover", seconds, hover)
        phase("inbox_scroll", seconds, scroll)
        phase("open_and_close", seconds, keys(["Return", "Escape"]))
        ui.key("Escape", "ctrl+2")
        phase("calendar_views", seconds, keys(["w", "m", "a", "d"]))
        ui.key("ctrl+1", "n", "Tab", "Tab")
        phase("typing", seconds, keys(["t", "e", "s", "t", "space"]))
        phase("editor_idle", seconds)
        if ui.app.poll() is not None:
            raise RuntimeError("application exited during replay")
        return result
    finally:
        ui.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--full-inbox", action="store_true")
    mode.add_argument("--welcome", action="store_true", help="Measure the signed-out window before Google sign-in")
    parser.add_argument("--plain", action="store_true", help="Turn off Blood mode in the test profile")
    parser.add_argument("--check-budget", action="store_true", help="Fail when CPU or RSS exceeds docs/performance.md")
    parser.add_argument("--scale", type=int, choices=[1, 2], default=1)
    parser.add_argument("--seconds", type=int, default=5)
    parser.add_argument("--hz", type=int, default=30)
    options = parser.parse_args()
    if options.seconds < 1 or not 1 <= options.hz <= 120:
        parser.error("Use positive seconds and a rate between 1 and 120.")
    report = run(options.scale, options.seconds, options.hz, options.full_inbox, options.welcome, options.plain)
    if options.check_budget:
        report["budget_violations"] = budget_violations(report)
    print(json.dumps(report, indent=2))
    if report.get("budget_violations"):
        raise SystemExit(1)
