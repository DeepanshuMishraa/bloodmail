#!/usr/bin/env python3
"""Measure a release build against a synthetic Gmail and credential store.

This uses the real desktop, cache, MIME, history reconciliation and encryption.
Socket pairs replace TLS and Secret Service. No Google account is accessed.
"""
import argparse
import json
from pathlib import Path
import re
import sys
import time

from measure import memory
from provider import FakeGoogle, ProviderTests, GMAIL


class Mailbox(FakeGoogle):
    remaining = 0

    def response(self, kind, method, parsed, query, body, token, etag):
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
                row = self.message()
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

    def replay(self, count, size):
        ui = self.ui
        phases = {}

        def sample(name):
            time.sleep(0.08)
            if self.provider.failure:
                raise self.provider.failure
            rss, peak = memory(ui.app.pid)
            phases[name] = dict(rss_bytes=rss, high_water_bytes=peak)

        sample("startup")
        self.connect()
        sample("connected")
        if count > 1:
            self.provider.remaining = count - 1
            existing = len(self.calls("/batch"))
            ui.key("ctrl+r")
            self.wait_for("/batch", existing + 1 + (count - 1 + 34) // 35)
        sample("sync")
        cache = self.home / "mailbox.bm"
        self.until(lambda: cache.exists() and cache.stat().st_size > 240 * count, "encrypted headers")
        sample("encrypted_cache")
        ui.key("Return")
        self.wait_for("messages/a123")
        sample("reader")
        ui.key("Escape", "n")
        ui.xdo("type", "recipient@example.test")
        ui.key("Tab")
        ui.xdo("type", "Fresh proofs")
        ui.key("Tab")
        ui.xdo("type", "Ready for review.")
        if size:
            picker = Path(self.work.name) / "zenity"
            picker.write_text('#!/bin/sh\nprintf "%s" "$BLOODMAIL_HOME/proof.bin"\n')
            picker.chmod(0o700)
            (self.home / "proof.bin").write_bytes(bytes(range(256)) * (size * 4))
            ui.click(359, 624)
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
        raw = json.loads(self.wait_for("/drafts")[3])["message"]["raw"]
        if len(raw) < size * 1024:
            raise RuntimeError("Missing attachment in outgoing MIME")
        self.wait_for("messages/d123")
        sample("draft_uploaded")
        self.quit()
        return dict(mode="synthetic provider and keyring", headers=count,
                    attachment_kib=size, phases=phases)


def run(count, size):
    Replay.setUpClass()
    try:
        case = Replay()
        try:
            case.setUp()
            return case.replay(count, size)
        finally:
            case.doCleanups()
    finally:
        Replay.doClassCleanups()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--headers", type=int, default=512)
    parser.add_argument("--attachment-kib", type=int, default=1024)
    options = parser.parse_args()
    if not 1 <= options.headers <= 512 or not 0 <= options.attachment_kib <= 6144:
        parser.error("Use 1..512 headers and an attachment of 0..6144 KiB")
    print(json.dumps(run(options.headers, options.attachment_kib), indent=2))
