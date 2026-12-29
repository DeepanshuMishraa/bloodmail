#!/usr/bin/env python3
"""Measure a release build against a synthetic Gmail and credential store.

This uses the real desktop, cache, MIME, history reconciliation and encryption.
Socket pairs replace Google APIs and Secret Service. With --https, one public
discovery GET warms the actual TLS stack. With --keyring, a disposable GNOME
keyring runs on its own private bus. No Google account is accessed.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
import threading
import time

from measure import budget_violations, memory, pid_clock
from provider import FakeGoogle, ProviderTests, GMAIL, encode


class SyncActivity:
    """Track only the running client, independently of the Python mock server."""

    def __init__(self, pid):
        self.pid = pid
        self.clock = pid_clock(pid)
        self.samples = [(time.monotonic(), self.clock())]
        self.high_water = 0
        self.error = None
        self.done = threading.Event()
        self.worker = threading.Thread(target=self.sample, daemon=True)
        self.worker.start()

    def sample(self):
        while not self.done.wait(.02):
            try:
                self.samples.append((time.monotonic(), self.clock()))
                if len(self.samples) % 5 == 0:
                    _, self.high_water = memory(self.pid, self.high_water)
            except (OSError, ValueError) as error:
                self.error = error
                return

    def stop(self):
        self.done.set()
        self.worker.join()

    def report(self):
        self.stop()
        if self.error:
            raise self.error
        self.samples.append((time.monotonic(), self.clock()))
        times = self.samples
        elapsed = times[-1][0] - times[0][0]
        used = (times[-1][1] - times[0][1]) / 1e9
        peak = 0
        start = 0
        for end, cpu in times:
            if end - times[0][0] < 1:
                continue
            while times[start + 1][0] <= end - 1:
                start += 1
            peak = max(peak, (cpu - times[start][1]) / (end - times[start][0]) / 1e7)
        return dict(seconds=round(elapsed, 3), cpu_seconds=round(used, 3),
                    one_core_percent=round(100 * used / elapsed, 3), peak_1s_percent=round(peak, 3))


class Mailbox(FakeGoogle):
    remaining = 0
    html_size = 0
    contacts = 0

    def message(self, full=False, draft=False):
        message = super().message(full, draft)
        if full and not draft and self.html_size:
            data = ("<html><style>" + "/* desktop */" * ((self.html_size * 1024 - 256) // 13)
                    + '</style><p>Color proofs are ready, thank you.</p>'
                      '<img src="https://example.test/abc/123/hero.png"></html>')
            part = message["payload"]
            if "parts" in part:
                part = part["parts"][0]
            part.update(mimeType="text/html", body={"size": len(data), "data": encode(data)})
        return message

    def response(self, kind, method, parsed, query, body, token, etag):
        if self.contacts and parsed.path == "/v1/people/me/connections":
            offset = int(query.get("pageToken", 0))
            size = int(query["pageSize"])
            assert 0 < size <= 1000 and 0 <= offset < self.contacts
            stop = min(offset + size, self.contacts)
            page = {"totalItems": self.contacts, "connections": [
                {"names": [{"displayName": f"Studio contact {n}"}],
                 "emailAddresses": [{"value": f"person{n}@studio.example.test"}]}
                for n in range(offset, stop)]}
            if stop < self.contacts:
                page["nextPageToken"] = str(stop)
            return 200, page
        if parsed.path == GMAIL + "history" and self.remaining:
            ids = [{"message": {"id": f"h{i}"}} for i in range(self.remaining)]
            self.remaining = 0
            self.history = "702"
            return 200, {"historyId": self.history,
                         "history": [{"id": self.history, "messagesAdded": ids}]}
        if parsed.path == "/batch" and "messages/h" in body:
            ids = re.findall(r"messages/(h\d+)\?", body)
            assert ids
            entries = []
            for mid in ids:
                row = self.message(full=f"messages/{mid}?format=full" in body)
                row.update(id=mid, threadId="t" + mid,
                           internalDate=str(int(row["internalDate"]) - 900000 * (1 + int(mid[1:]))),
                           snippet="Your studio visit has been confirmed " + mid + ".")
                row["payload"]["headers"][2]["value"] = "Design review " + mid
                entries.append("--fixture\r\nContent-Type: application/http\r\n\r\nHTTP/1.1 200 OK\r\n"
                               "Content-Type: application/json\r\n\r\n" + json.dumps(row) + "\r\n")
            return 200, "".join(entries) + "--fixture--\r\n"
        return super().response(kind, method, parsed, query, body, token, etag)


class Replay(ProviderTests):
    provider_factory = Mailbox
    release = True

    def replay(self, count, size, details=False, download=0):
        ui = self.ui
        phases = {}
        peak = 0
        activity = SyncActivity(ui.app.pid)
        self.addCleanup(activity.stop)

        def sample(name):
            nonlocal peak
            time.sleep(0.08)
            if self.provider.failure:
                raise self.provider.failure
            rss, peak = memory(ui.app.pid, max(peak, activity.high_water))
            start, first_cpu = activity.samples[0]
            phases[name] = dict(rss_bytes=rss, high_water_bytes=peak,
                                elapsed_ms=round((time.monotonic() - start) * 1000, 1),
                                cpu_ms=round((activity.clock() - first_cpu) / 1e6, 2))
            if details:
                maps = Counter()
                region = ""
                for line in Path(f"/proc/{ui.app.pid}/smaps").read_text().splitlines():
                    if re.match(r"[0-9a-f]+-[0-9a-f]+ ", line):
                        label = line.split(maxsplit=5)
                        region = Path(label[5]).name if len(label) == 6 else "[anonymous]"
                    if line.startswith("Rss:"):
                        maps[region] += int(line.split()[1]) * 1024
                phases[name]["resident"] = {k: v for k, v in maps.most_common() if v}

        sample("startup")
        if download:
            self.provider.download = bytes(range(256)) * (download * 4)
        self.connect()
        sample("connected")
        if self.provider.contacts:
            pages = (self.provider.contacts + 999) // 1000
            # Apply the timeout to each page. A large address book can
            # legitimately take longer than one request under the CPU budget.
            for i in range(1, pages + 1):
                self.until(lambda: len(self.calls("/connections")) >= i, f"contact page {i}")
            # Other Contacts is a separate feed with one fixture page.
            self.until(lambda: len(list(self.home.glob("contacts-*.bm"))) == pages + 1,
                       "all contact pages checkpointed")
            sample("contacts")
        if count > 1:
            self.provider.remaining = count - 1
            existing = len(self.calls("/batch"))
            ui.key("ctrl+r")
            for i in range(1, (count - 1 + 34) // 35 + 1):
                self.until(lambda: len(self.calls("/batch")) >= existing + i, f"header batch {i}")
        sample("sync")
        cache = self.home / "mailbox.bm"
        self.until(lambda: cache.exists() and cache.stat().st_size > 240 * count, "encrypted headers")
        sample("encrypted_cache")
        ui.key("Return")
        self.wait_for("threads/f123")
        sample("reader")
        if self.provider.html_size:
            ui.key("ctrl+a", "ctrl+c")
            self.assertIn("Color proofs are ready", ui.clipboard())
        if download:
            self.save_attachment()
            sample("download_saved")
        ui.key("Escape", "n")
        if self.provider.contacts:
            # Exercise the last page, even when the visible menu contains
            # thousands of matches. The test only saves a synthetic draft.
            last = f"person{self.provider.contacts - 1}@"
            ui.xdo("type", last)
            ui.key("Down", "Return", "shift+Tab", "ctrl+a", "ctrl+c")
            self.assertEqual(ui.clipboard(), last + "studio.example.test")
            sample("recipient_search")
        else:
            ui.xdo("type", "recipient@example.test")
        ui.key("Tab")
        ui.xdo("type", "Fresh proofs")
        ui.key("Tab")
        ui.xdo("type", "Ready for review.")
        if size:
            self.choose_attachment(bytes(range(256)) * (size * 4))
        sample("compose")
        recovery = self.home / "draft.bm"
        self.until(recovery.exists, "draft recovery")
        sample("recovery_saved")
        ui.key("ctrl+Return")
        self.until((self.home / "pending.bm").exists, "outbox")
        sample("queued")
        ui.key("ctrl+z")
        self.until(lambda: not (self.home / "pending.bm").exists(), "undo")
        ui.key("ctrl+s")
        self.wait_for("/drafts")
        if size:
            attachment, = self.provider.uploads[0][1].iter_attachments()
            if attachment.get_payload(decode=True) != bytes(range(256)) * (size * 4):
                raise RuntimeError("Attachment did not round-trip")
        self.wait_for("messages/d123")
        sample("draft_uploaded")
        activity_report = activity.report()
        self.quit()
        helper = self.home / "helper-peak"
        helper_peak = max(map(int, helper.read_text().splitlines())) if helper.exists() else None
        mode = "synthetic provider and disposable GNOME keyring" if self.keyring else "synthetic provider and keyring"
        return dict(mode=mode, keyring_helper_peak_bytes=helper_peak, https=self.https, headers=count,
                    contacts=self.provider.contacts, activity=activity_report,
                    attachment_kib=size, download_kib=download, html_kib=self.provider.html_size, phases=phases)


def run(count, size, https=None, details=False, download=0, html=0, keyring=False, contacts=0):
    Replay.https = https
    Replay.keyring = keyring
    Replay.setUpClass()
    try:
        case = Replay()
        try:
            case.setUp()
            case.provider.contacts = contacts
            case.provider.html_size = html
            return case.replay(count, size, details, download)
        finally:
            case.doCleanups()
    finally:
        Replay.doClassCleanups()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--https", choices=["system", "compact"],
                        help="also request the public Gmail discovery document without credentials")
    parser.add_argument("--details", action="store_true", help="include resident bytes per mapping")
    parser.add_argument("--keyring", action="store_true", help="use a disposable private GNOME keyring")
    parser.add_argument("--check-budget", action="store_true", help="fail on an app CPU or memory overrun")
    parser.add_argument("--headers", type=int, default=512)
    parser.add_argument("--contacts", type=int, default=0, help="populate an encrypted Google Contacts fixture")
    parser.add_argument("--attachment-kib", type=int, default=1024)
    parser.add_argument("--download-kib", type=int, default=0)
    parser.add_argument("--html-kib", type=int, default=0, help="stress the reader with an HTML newsletter")
    options = parser.parse_args()
    if not 1 <= options.headers <= 512:
        parser.error("Use 1..512 headers")
    if not 0 <= options.contacts <= 100_000:
        parser.error("Use 0..100000 contacts")
    max_kib = 25 * 1024
    if not 0 <= options.attachment_kib <= max_kib or not 0 <= options.download_kib <= max_kib:
        parser.error(f"Use attachment and download sizes of 0..{max_kib} KiB")
    if not 0 <= options.html_kib <= 1536:
        parser.error("Use an HTML size of 0..1536 KiB")
    report = run(options.headers, options.attachment_kib, options.https, options.details,
                 options.download_kib, options.html_kib, options.keyring, options.contacts)
    if options.check_budget:
        report["budget_violations"] = budget_violations(report)
    print(json.dumps(report, indent=2))
    if report.get("budget_violations"):
        raise SystemExit(1)
