"""Run the native window, OAuth callback, encrypted storage and dispatch loop.

Replace only the remote provider and OS keyring in a disposable build. Neither
the test transport nor a runtime switch to select it ships in Bloodmail.
"""
import base64
import datetime as dt
import email
from email.policy import default
import hashlib
import hmac
import http.client
import json
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from urllib.parse import parse_qs, urlsplit

from desktop import Desktop
from pixels import Pixels, assert_blue_button

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from stage_build import stage_build

CLIENT = "test-only.apps.googleusercontent.com"
ACCOUNT = "reader@example.test"
BODY = "The new sample pages are ready for review."
SUBJECT = "Weekend pages"
GMAIL = "/gmail/v1/users/me/"
PUBSUB = "https://www.googleapis.com/auth/pubsub"
TOPIC = "projects/private-test/topics/inbox"
SUBSCRIPTION = "projects/private-test/subscriptions/desktop"


def build_fixture(work, *, release=False, https=None, keyring=False, updates=False):
    # Use the same credential-free source tree as a release.
    stage_build(work)
    if https:
        if https == "compact":
            subprocess.run([ROOT / "tools/compact-http.sh", work], check=True, timeout=300)
            subprocess.run([ROOT / "tools/compact-fonts.sh", work], check=True, timeout=180)
            subprocess.run([ROOT / "tools/compact-icons.sh", work], check=True, timeout=30)
        (work / "native/https.c").rename(work / "native/public.c")
        test_transport = (ROOT / "tests/fake_provider.c").read_text()
        (work / "native/https.c").write_text("#define PUBLIC_DISCOVERY_PROBE 1\n" + test_transport)
    else:
        shutil.copy(ROOT / "tests/fake_provider.c", work / "native/https.c")
    if updates:
        from updates import stage_fixture
        stage_fixture(work)
    if keyring:
        transport = work / "native/https.c"
        transport.write_text("#define DISPOSABLE_KEYRING 1\n" + transport.read_text())
        (work / "native/vault.c").rename(work / "native/keyring_impl.c")
        shutil.copy(ROOT / "tests/measure_vault.c", work / "native/vault.c")
    else:
        (work / "native/vault.c").write_text("/* Provided by fake_provider.c */\n")
    options = ["--release", "--opt", "z", "--lto", "full"] if release else ["--dev"]
    subprocess.run(["blood", "build", *options, "-o", "test-client"], cwd=work, check=True, timeout=120, stdout=sys.stderr)
    return work / "test-client"


def encode(text):
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


class FakeGoogle:
    def __init__(self):
        self.server, self.client = socket.socketpair()
        self.thread = threading.Thread(target=self.process, daemon=True)
        self.calls = []
        self.failure = None
        self.vault = b""
        self.offline_key = b""
        self.desktop_client = b""
        self.locked = False
        self.labels = {"INBOX", "UNREAD"}
        self.photos = False
        self.photo_offline = False
        self.invitation = ""
        self.due_reminder = False
        self.calendar_day = dt.datetime.now(dt.timezone.utc).date() + dt.timedelta(days=1)
        self.user_labels = {"Label_2": {"id": "Label_2", "type": "user", "name": "Editorial"}}
        self.auth = {}
        self.oauth_id = CLIENT
        self.oauth_secret = "synthetic"
        self.token = ""
        self.refreshes = 0
        self.uploads = []
        self.download = None
        self.expire_download = False
        self.reject_bulk = False
        self.expire_once = True
        self.legacy_grant = False
        self.identity = ACCOUNT
        self.subject = "google-user-001"
        self.history = "101"
        self.events = []
        self.thread.start()

    def close(self):
        self.client.close()
        self.server.shutdown(socket.SHUT_RDWR)
        self.thread.join(timeout=3)
        self.server.close()

    def process(self):
        try:
            with self.server.makefile("rb") as stream:
                while header := stream.read(24):
                    kind, *lengths = struct.unpack("=6I", header)
                    fields = [stream.read(n) for n in lengths]
                    if 100 <= kind < 109:
                        if self.locked:
                            status, data = -1, b""
                        elif kind in (100, 103, 106):
                            data = {100: self.vault, 103: self.offline_key, 106: self.desktop_client}[kind]
                            status = len(data)
                        else:
                            if kind in (101, 102):
                                self.vault = fields[2] if kind == 101 else b""
                            elif kind in (104, 105):
                                self.offline_key = fields[2] if kind == 104 else b""
                            else:
                                self.desktop_client = fields[2] if kind == 107 else b""
                            status, data = 1, b""
                    else:
                        method, url, body, token, etag = (v.decode() for v in fields)
                        parsed = urlsplit(url)
                        path = parsed.path
                        query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
                        status, result = self.response(kind, method, parsed, query, body, token, etag)
                        self.calls.append((method, path, query, body, status))
                        data = result if isinstance(result, bytes) else (result if isinstance(result, str) else json.dumps(result)).encode()
                    self.server.sendall(struct.pack("=iI", status, len(data)) + data)
        except Exception as error:
            self.failure = error
            self.server.shutdown(socket.SHUT_RDWR)

    def calendar_attachment(self):
        day = self.calendar_day.strftime("%Y%m%d")
        return ("\r\n".join(["BEGIN:VCALENDAR", "METHOD:REQUEST", "BEGIN:VEVENT",
                             "UID:demo-invite@example.test", "SEQUENCE:2",
                             "ORGANIZER:mailto:jamie@example.test", "ATTENDEE:mailto:" + ACCOUNT,
                             "SUMMARY:Studio tour", "LOCATION:Print workshop",
                             "DTSTART:" + day + "T120000Z", "DTEND:" + day + "T130000Z",
                             "END:VEVENT", "END:VCALENDAR"]) + "\r\n")

    def message(self, full=False, draft=False):
        headers = {"From": "Jamie <jamie@example.test>", "To": ACCOUNT, "Subject": SUBJECT,
                   "Message-ID": "<pages.1@example.test>"}
        if self.invitation:
            headers["Subject"] = ("Appointment confirmed: Studio tour" if self.invitation == "plain"
                                  else "Invitation: Studio tour")
        if self.photos or self.invitation:
            headers["Authentication-Results"] = "mx.google.com; dmarc=pass header.from=example.test"
        part = {"mimeType": "text/plain", "headers": [{"name": k, "value": v} for k, v in headers.items()]}
        if full:
            part["body"] = {"size": len(BODY), "data": encode(BODY)}
            if self.invitation == "plain":
                note = f"When: {self.calendar_day.isoformat()} 12:00 to 13:00 UTC\nWhere: Print workshop\nAppointment ID: JM-12345"
                part["body"] = {"size": len(note), "data": encode(note)}
            elif self.invitation:
                invite = self.calendar_attachment()
                payload = {"size": len(invite)}
                if self.invitation == "attached":
                    payload["attachmentId"] = "calendar-id"
                else:
                    payload["data"] = encode(invite)
                part = {"mimeType": "multipart/alternative", "headers": part.pop("headers"),
                        "parts": [part, {"mimeType": "text/calendar", "filename": "invite.ics",
                                         "body": payload}]}
            if self.download is not None and not draft:
                part = {"mimeType": "multipart/mixed", "headers": part.pop("headers"),
                        "parts": [part, {"mimeType": "application/octet-stream", "filename": "proof.bin",
                                         "body": {"size": len(self.download), "attachmentId": "att"}}]}
        return {"id": "d123" if draft else "a123", "threadId": "f123", "snippet": "The new sample pages...",
                "internalDate": str(int(time.time()) * 1000), "labelIds": ["DRAFT"] if draft else sorted(self.labels),
                "payload": part}

    def response(self, kind, method, parsed, query, body, token, etag):
        if kind == 11:
            # Exercise the automatic fallback in REST-only fixtures.
            assert parsed.scheme == "imaps" and parsed.hostname == "imap.gmail.com"
            return (200, "") if method == "DISCONNECT" else (503, "")
        assert parsed.scheme == "https"
        path = parsed.path
        if kind == 0 and path == "/v1/userinfo":
            assert method == "GET" and parsed.hostname == "openidconnect.googleapis.com" and token == self.token
            return 200, {"email": self.identity, "email_verified": True, "sub": self.subject}
        if 16 <= kind <= 18:
            assert method == "GET" and not body and not etag
            if kind == 16:
                assert token and (token == "initial" or token.startswith("refreshed-"))
                if self.photo_offline:
                    return 503, {}
                if path == "/v1/userinfo":
                    assert parsed.hostname == "openidconnect.googleapis.com"
                    info = {"name": "Alex Rivera", "email": self.identity, "email_verified": True, "sub": self.subject}
                    if self.photos:
                        info["picture"] = "https://lh3.googleusercontent.com/self=s512"
                    return 200, info
                assert parsed.hostname == "people.googleapis.com"
                assert set(parse_qs(parsed.query)["sources"]) == {"READ_SOURCE_TYPE_CONTACT", "READ_SOURCE_TYPE_PROFILE"}
                if path == "/v1/people/me/connections":
                    assert query["fields"].endswith(",nextPageToken,totalItems")
                    assert query["personFields"] == "emailAddresses,photos,names"
                    if not self.photos:
                        return 200, {}
                    if query.get("pageToken") != "next+":
                        return 200, {"nextPageToken": "next+"}
                    return 200, {"connections": [
                        {"emailAddresses": [{"value": "JAMIE@example.test"}],
                         "photos": [{"url": "https://lh3.googleusercontent.com/default", "default": True},
                                    {"url": "https://lh4.googleusercontent.com/contact=s240-c", "metadata": {"primary": True}}]},
                        {"emailAddresses": [{"value": "other@example.test"}],
                         "photos": [{"url": "https://lh3.googleusercontent.com/unused"}]}]}
                assert query["fields"].endswith(",nextPageToken,totalSize")
                assert path == "/v1/otherContacts" and query["readMask"] == "emailAddresses,photos,names"
                if not self.photos:
                    return 200, {"otherContacts": [{"emailAddresses": [{"value": "demo@example.test"}]}]}
                return 200, {"otherContacts": [{"emailAddresses": [{"value": "demo@example.test"}],
                                               "photos": [{"url": "https://lh3.googleusercontent.com/extra"}]}]}
            if parsed.hostname == "gravatar.com":
                digest = path.removeprefix("/avatar/")
                assert kind == 17 and not token and path.startswith("/avatar/")
                assert len(digest) == 64 and all(c in "0123456789abcdef" for c in digest)
                assert query == {"s": "64", "d": "404", "r": "g"}
                return 404, b""
            if parsed.hostname == "a.favicon.im":
                assert kind == 18 and not token and "@" not in path and path.count("/") == 1
                assert query == {"larger": "true", "throw-error-on-404": "true"}
                return 404, b""
            assert self.photos and not token and parsed.hostname in ("lh3.googleusercontent.com", "lh4.googleusercontent.com")
            assert path in ("/self=s64-c", "/contact=s64-c")
            from PIL import Image
            from io import BytesIO
            fixture = BytesIO()
            own = path.startswith("/self")
            Image.new("RGB", (72, 81), (0xED, 0x62, 0x47) if own else (0x21, 0xAB, 0x52)).save(fixture, "PNG" if own else "JPEG")
            return 200, fixture.getvalue()
        if kind == 1:
            assert parsed.hostname == "oauth2.googleapis.com" and path == "/token" and not token
            form = {k: v[0] for k, v in parse_qs(body).items()}
            assert form["client_id"] == self.oauth_id
            if form.get("client_secret", "") != self.oauth_secret:
                assert self.oauth_id != CLIENT
                return 400, {"error": "invalid_client", "error_description": "untrusted provider text"}
            if form["grant_type"] == "authorization_code":
                challenge = base64.urlsafe_b64encode(hashlib.sha256(form["code_verifier"].encode()).digest())
                assert challenge.rstrip(b"=").decode() == self.auth["code_challenge"]
                assert form["redirect_uri"] == self.auth["redirect_uri"] and form["code"] == "test/auth+code"
                self.token = "initial"
                scopes = self.auth["scope"]
                if self.legacy_grant:
                    scopes = scopes.replace("https://mail.google.com/", "https://www.googleapis.com/auth/gmail.modify")
                    self.legacy_grant = False
                return 200, {"access_token": self.token, "refresh_token": "fixture-persist", "expires_in": 3600,
                             "scope": scopes}
            assert form["grant_type"] == "refresh_token" and form["refresh_token"] == "fixture-persist"
            self.refreshes += 1
            self.token = "refreshed-" + str(self.refreshes)
            return 200, {"access_token": self.token, "expires_in": 3600}
        assert token and token == self.token
        assert parsed.hostname in ("gmail.googleapis.com", "www.googleapis.com")
        if kind == 7:
            assert method == "GET" and not body and parsed.hostname == "gmail.googleapis.com"
            assert path == GMAIL + "messages/a123/attachments/att" and query == {"fields": "size,data"}
            if self.expire_download:
                self.expire_download = False
                return 401, {"error": {"code": 401, "message": "Token expired"}}
            return 200, {"size": len(self.download), "data": base64.urlsafe_b64encode(self.download).decode()}
        if kind == 6:
            assert method == "POST" and parsed.hostname == "gmail.googleapis.com"
            assert path == "/upload" + GMAIL + "drafts" and query == {"uploadType": "multipart"}
            assert "\x00" not in body
            header = "Content-Type: multipart/related; boundary=bloodmail_upload_01\r\n\r\n"
            parts = email.message_from_bytes((header + body).encode(), policy=default).get_payload()
            assert len(parts) == 2 and parts[0].get_content_type() == "application/json"
            assert parts[1].get_content_type() == "message/rfc822"
            meta = json.loads(parts[0].get_payload())
            assert "message" in meta
            self.uploads.append((meta, parts[1].get_payload(0)))
            return 200, {"id": "draft123", "message": {"id": "d123"}}
        if path == GMAIL + "watch":
            assert method == "POST" and json.loads(body) == {"topicName": TOPIC}
            assert PUBSUB in self.auth["scope"]
            return 200, {"historyId": self.history, "expiration": str((int(time.time()) + 604800) * 1000)}
        if path == GMAIL + "stop":
            assert method == "POST"
            return 204, ""
        if path == GMAIL + "profile":
            return 200, {"emailAddress": self.identity, "historyId": self.history}
        if path == GMAIL + "history":
            if self.history == "808" and query["startHistoryId"] != self.history:
                return 200, {"historyId": self.history, "history": [{"messagesAdded": [{"message": {"id": "new808"}}]}]}
            if query["startHistoryId"] == self.history:
                return 200, {"historyId": self.history}
            return 200, {"historyId": self.history, "history": [{"id": self.history, "labelsAdded": [
                {"message": {"id": "a123"}, "labelIds": ["STARRED"]}]}]}
        if path == GMAIL + "drafts" and method == "GET":
            assert query["maxResults"] == "500"
            return 200, {"drafts": []}
        if path == GMAIL + "messages" and "q" not in query and "labelIds" not in query:
            assert query["maxResults"] == "500" and query["includeSpamTrash"] == "true"
            return 200, {"messages": [{"id": "a123"}], "resultSizeEstimate": 1}
        if path == GMAIL + "messages":
            return 200, {"messages": [{"id": "a123"}] if query.get("q") == "in:inbox" else []}
        if path == "/batch":
            assert kind == 2 and body.count("GET /") == 1
            header = self.message(full="?format=full" in body)
            if "messages/new808?format=full" in body:
                header.update(id="new808", threadId="news", internalDate=str(int(time.time() * 1000) + 60000))
                header["payload"]["headers"][2]["value"] = "Live arrival"
            else:
                assert "messages/a123?format=" in body
            payload = json.dumps(header)
            return 200, ("--fixture\r\nContent-Type: application/http\r\n\r\nHTTP/1.1 200 OK\r\n"
                         f"Content-Type: application/json\r\n\r\n{payload}\r\n--fixture--\r\n")
        if path == GMAIL + "labels":
            if method == "POST":
                data = json.loads(body)
                item = dict(data, type="user", id="Label_3")
                self.user_labels[item["id"]] = item
                return 200, item
            return 200, {"labels": [{k: v for k, v in item.items() if k != "color"}
                                     for item in self.user_labels.values()]}
        if path.startswith(GMAIL + "labels/"):
            assert method == "GET" and query["fields"] == "id,color"
            return 200, self.user_labels[path.rsplit("/", 1)[-1]]
        if path == GMAIL + "messages/batchModify":
            assert method == "POST"
            update = json.loads(body)
            assert update["ids"] == ["a123"]
            if self.reject_bulk:
                return 403, {"error": {"code": 403}}
            self.labels.update(update["addLabelIds"])
            self.labels.difference_update(update["removeLabelIds"])
            return 204, ""
        if path == GMAIL + "messages/a123/modify":
            update = json.loads(body)
            self.labels.update(update.get("addLabelIds", []))
            self.labels.difference_update(update.get("removeLabelIds", []))
            return 200, self.message()
        if path == GMAIL + "messages/new808/modify":
            return 200, {"labelIds": ["INBOX"]}
        if path == GMAIL + "messages/new808":
            msg = self.message(full=True)
            msg.update(id="new808", threadId="news")
            return 200, msg
        if path == GMAIL + "threads/news":
            return 200, {"id": "news", "messages": []}
        if path == GMAIL + "messages/a123/attachments/calendar-id":
            data = self.calendar_attachment()
            return 200, {"size": len(data), "data": encode(data)}
        if path == GMAIL + "messages/a123":
            return 200, self.message(full=query["format"] == "full")
        if path == GMAIL + "threads/f123":
            assert query["format"] == "metadata"
            return 200, {"id": "f123", "messages": [self.message()]}
        if path == GMAIL + "drafts" and method == "POST":
            return 200, {"id": "draft123", "message": {"id": "d123"}}
        if path == GMAIL + "messages/d123":
            return 200, self.message(draft=True)
        if path == "/calendar/v3/users/me/calendarList":
            if self.expire_once:
                self.expire_once = False
                return 401, {"error": {"code": 401}}
            return 200, {"items": [{"id": ACCOUNT, "primary": True, "summary": "Publishing",
                                    "timeZone": "Etc/UTC", "accessRole": "owner",
                                    "conferenceProperties": {"allowedConferenceSolutionTypes": ["hangoutsMeet"]}}]}
        if path == "/calendar/v3/calendars/primary/events":
            assert method == "GET" and query["iCalUID"] == "demo-invite@example.test"
            assert query["showDeleted"] == query["showHiddenInvitations"] == "true"
            return 200, {"items": list(self.events)}
        if path == "/calendar/v3/calendars/primary/events/import":
            assert method == "POST" and not self.events and not etag
            data = json.loads(body)
            assert data["visibility"] == "private" and "attendees" not in data and "organizer" not in data
            assert data["transparency"] == "transparent" and data["iCalUID"] == "demo-invite@example.test"
            assert data["start"]["dateTime"] == self.calendar_day.isoformat() + "T12:00:00"
            event = dict(data, id="added123", etag='"local-copy"', organizer={"self": True})
            self.events.append(event)
            return 200, event
        if path == "/calendar/v3/calendars/reader%40example.test/events":
            if method == "POST":
                assert query["sendUpdates"] == "all" and not etag
                event = dict(json.loads(body), id="e2", etag='"version1"', organizer={"self": True})
                self.events.append(event)
                return 200, event
            assert query["singleEvents"] == "true" and query["timeMin"] < query["timeMax"]
            if self.due_reminder:
                start = dt.datetime.now(dt.timezone.utc).replace(second=0, microsecond=0) + dt.timedelta(minutes=10)
                return 200, {"items": [{"id": "near1", "summary": "Editorial calendar", "etag": '"alarm"',
                                        "start": {"dateTime": start.isoformat()},
                                        "end": {"dateTime": (start + dt.timedelta(hours=1)).isoformat()},
                                        "reminders": {"useDefault": False, "overrides": [{"method": "popup", "minutes": 10}]}}]}
            day = str(dt.datetime.now(dt.timezone.utc).date())
            return 200, {"items": [{"id": "e1", "summary": "Proof review", "etag": '"version1"',
                                    "start": {"dateTime": day + "T10:00:00Z"},
                                    "end": {"dateTime": day + "T11:00:00Z"}}, *self.events]}
        raise AssertionError((method, path, query, etag))


class FakeSubscription(FakeGoogle):
    def __init__(self, mail):
        self.mail = mail
        self.waiting = threading.Event()
        self.deliver = threading.Event()
        self.acked = threading.Event()
        super().__init__()

    def close(self):
        self.deliver.set()
        super().close()

    def response(self, kind, method, parsed, query, body, token, etag):
        assert token == self.mail.token and not etag and method == "POST"
        assert parsed.hostname == "pubsub.googleapis.com" and not query
        if kind == 9:
            assert parsed.path == "/v1/" + SUBSCRIPTION + ":acknowledge"
            assert json.loads(body) == {"ackIds": ["a-test"]}
            self.acked.set()
            return 200, {}
        assert kind == 8 and parsed.path == "/v1/" + SUBSCRIPTION + ":pull"
        assert json.loads(body) == {"maxMessages": 8}
        if self.acked.is_set():
            return 200, {}
        self.waiting.set()
        if not self.deliver.wait(timeout=8):
            raise TimeoutError("The interactive channel stalled behind a pull")
        msg = json.dumps({"emailAddress": ACCOUNT, "historyId": 808}).encode()
        return 200, {"receivedMessages": [{"ackId": "a-test", "message": {"data": base64.b64encode(msg).decode()}}]}


def new_device(test):
    test.new_device = True
    return test


@unittest.skipUnless(all(shutil.which(x) for x in ("blood", "Xvfb", "xdotool", "xclip")), "Blood and X11 required")
class ProviderTests(unittest.TestCase):
    provider_factory = FakeGoogle
    release = False
    https = None
    keyring = False
    @classmethod
    def setUpClass(cls):
        cls.work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.work.cleanup)
        cls.exe = build_fixture(Path(cls.work.name), release=cls.release, https=cls.https, keyring=cls.keyring,
                                updates=getattr(cls, "updates", False))
        browser = Path(cls.work.name) / "xdg-open"
        browser.write_text('#!/bin/sh\ntest -z "$BLOODMAIL_CLIENT_SECRET$BLOODMAIL_MCP_KEY" || exit 1\n'
                           'printf "%s" "$1" > "$BLOODMAIL_HOME/sign-in"\n')
        browser.chmod(0o700)

    def setUp(self):
        self.provider = self.provider_factory()
        self.addCleanup(self.provider.close)
        self.ui = ui = Desktop()
        self.addCleanup(ui.close)
        self.home = Path(ui.home.name)
        if self.keyring:
            from isolated_keyring import isolated_keyring
            ui.env.update(self.enterContext(isolated_keyring()))
        fd = self.provider.client.fileno()
        ui.env.update(PATH=self.work.name + os.pathsep + ui.env["PATH"], PROVIDER_TEST_FD=str(fd))
        for name in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"):
            ui.env.pop(name, None)
        self.launch = dict(exe=self.exe, demo=False, pass_fds=(fd,))
        # Existing-account scenarios begin with a simulated user-owned
        # keyring entry. No client is injected into the executable.
        configured = not getattr(getattr(self, self._testMethodName, None), "new_device", False)
        if configured and not self.keyring:
            self.provider.desktop_client = json.dumps({
                "client": {"id": self.provider.oauth_id, "secret": self.provider.oauth_secret, "personal": True},
                "contacts": True,
            }).encode()
            (self.home / "desktop-client").write_text("saved")
        ui.start(**self.launch)
        if configured and self.keyring:
            self.setup_desktop_client()

    def setup_desktop_client(self):
        self.ui.key("Return")
        self.paste_oauth(json.dumps({"installed": {"client_id": self.provider.oauth_id,
                                                    "client_secret": self.provider.oauth_secret}}))
        self.ui.key("Return")
        self.until(lambda: (self.home / "desktop-client").exists(), "Expected an explicit client save")
        self.assertFalse((self.home / "sign-in").exists())

    def until(self, condition, reason):
        stop = time.monotonic() + 6
        while time.monotonic() < stop:
            if self.provider.failure:
                raise self.provider.failure
            self.assertIsNone(self.ui.app.poll(), "Desktop exited")
            if condition():
                return
            time.sleep(0.025)
        self.fail(f"{reason} after {[(c[0], c[1], c[4]) for c in self.provider.calls]}")

    def calls(self, suffix):
        # Draft assertions below refer to writes, independently of draft ID discovery.
        return [v for v in self.provider.calls if v[1].endswith(suffix) and
                (suffix != "/drafts" or v[0] != "GET")]

    def wait_for(self, suffix, count=1):
        self.until(lambda: len(self.calls(suffix)) >= count, "Expected " + suffix)
        time.sleep(0.05)
        return self.calls(suffix)[-1]

    def connect(self, wrong_state=False, *, wait=True):
        self.ui.click(570, 461)  # Only available after the user saves a client.
        self.complete_auth(wrong_state, wait=wait)

    def complete_auth(self, wrong_state=False, *, wait=True):
        page = self.home / "sign-in"
        self.until(lambda: page.exists() and page.stat().st_size, "Expected the authorization URL")
        url = urlsplit(page.read_text())
        self.assertEqual((url.scheme, url.hostname), ("https", "accounts.google.com"))
        params = self.provider.auth = {k: v[0] for k, v in parse_qs(url.query).items()}
        self.assertEqual(params["code_challenge_method"], "S256")
        self.assertEqual(params["client_id"], self.provider.oauth_id)
        self.assertNotIn("client_secret", params)
        self.assertEqual(len(params["state"]), 43)
        callback = urlsplit(params["redirect_uri"])
        self.assertEqual((callback.scheme, callback.hostname, callback.path), ("http", "127.0.0.1", "/"))
        conn = http.client.HTTPConnection("127.0.0.1", callback.port, timeout=4)
        state = "unrelated" if wrong_state else params["state"]
        conn.request("GET", "/?code=test%2Fauth%2Bcode&state=" + state)
        self.assertEqual(conn.getresponse().status, 200)
        conn.close()
        if not wrong_state and wait:
            self.wait_for("/events")

    def paste_oauth(self, value):
        subprocess.run(["xclip", "-i", "-selection", "clipboard"], input=value.encode(), env=self.ui.env,
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.ui.key("ctrl+v")
        time.sleep(0.1)

    @new_device
    def test_device_client_survives_sign_out_and_forgetting_preserves_mail(self):
        ui = self.ui
        self.provider.oauth_id = "1234-private.apps.googleusercontent.com"
        self.provider.oauth_secret = "device-test-only"
        ui.click(570, 461)
        self.paste_oauth(json.dumps({"installed": {"client_id": self.provider.oauth_id,
                                                   "client_secret": self.provider.oauth_secret}}))
        ui.click(753, 460)  # Keep the user's choice about Google Contacts.
        ui.key("Return")  # Save client
        self.until(lambda: self.provider.desktop_client, "Expected the device setup")
        self.assertFalse((self.home / "sign-in").exists())
        self.assertFalse(self.provider.vault or self.provider.calls)
        # Editing a saved client can be completed without authorizing a mailbox.
        ui.click(570, 550)
        ui.click(446, 408)
        self.provider.oauth_secret = "updated-device-fixture"
        self.paste_oauth(self.provider.oauth_secret)
        ui.key("Return")
        self.until(lambda: json.loads(self.provider.desktop_client)["client"]["secret"] == self.provider.oauth_secret,
                   "Expected the updated device setup")
        self.assertFalse((self.home / "sign-in").exists())
        self.assertFalse(self.provider.vault or self.provider.calls)
        device = json.loads(self.provider.desktop_client)
        self.assertEqual(set(device), {"client", "contacts"})
        self.assertFalse(device["contacts"])
        self.assertEqual((self.home / "desktop-client").read_text(), "saved")
        self.quit()
        ui.launch(**self.launch)
        self.connect()
        self.wait_for("/batch")
        self.assertNotIn("contacts", self.provider.auth["scope"])
        self.wait_for("/v1/userinfo")
        self.sign_out()
        self.assertFalse(self.provider.vault)
        self.assertEqual(json.loads(self.provider.desktop_client), device)
        self.quit()
        ui.launch(**self.launch)
        self.connect(wait=False)
        self.wait_for("/events", 2)
        self.assertEqual(len(self.calls("/batch")), 1)
        self.sign_out()
        ui.click(570, 583)  # Manage saved client, below Remove saved mail.
        ui.click(419, 528)
        ui.key("Return")  # Destructive confirmation defaults to Cancel.
        self.assertTrue(self.provider.desktop_client)
        ui.click(419, 528)
        ui.click(707, 405)
        self.until(lambda: not self.provider.desktop_client, "Expected removal of the client only")
        self.assertFalse((self.home / "desktop-client").exists())
        self.assertTrue(self.provider.offline_key)
        self.assertTrue((self.home / "indexes.bm").exists())
        self.quit()
        ui.launch(**self.launch)
        self.setup_desktop_client()
        self.connect(wait=False)
        self.wait_for("/events", 3)

    @new_device
    def test_locked_device_client_never_falls_back_to_the_bundled_project(self):
        ui = self.ui
        self.provider.oauth_id = "4398-locked.apps.googleusercontent.com"
        self.provider.oauth_secret = "synthetic-locked"
        self.setup_desktop_client()
        self.until(lambda: self.provider.desktop_client, "Saved the device setup")
        self.quit()
        self.provider.locked = True
        ui.launch(**self.launch)
        ui.key("Return")
        time.sleep(0.35)
        self.assertFalse((self.home / "sign-in").exists())
        self.assertFalse(self.provider.calls)
        self.provider.locked = False
        ui.key("Return")  # Unlock only. Granting access is always separate.
        time.sleep(0.2)
        self.assertFalse((self.home / "sign-in").exists())
        self.connect()
        self.assertTrue(self.provider.desktop_client)

    @new_device
    def test_use_once_does_not_save_google_credentials_or_mail(self):
        ui = self.ui
        self.provider.oauth_id = "456-once.apps.googleusercontent.com"
        self.provider.oauth_secret = "fake-one-session"
        self.provider.locked = True
        ui.click(570, 461)
        self.paste_oauth(json.dumps({"installed": {"client_id": self.provider.oauth_id,
                                                   "client_secret": self.provider.oauth_secret}}))
        ui.key("Return")
        time.sleep(0.2)
        self.assertFalse((self.home / "sign-in").exists())
        self.provider.locked = False  # Even a late unlock cannot turn Use once into a saved login.
        ui.click(420, 527)
        self.assertFalse((self.home / "sign-in").exists())
        self.connect()
        self.wait_for("/batch")
        self.quit()
        self.assertFalse(self.provider.vault or self.provider.desktop_client)
        self.assertFalse((self.home / "session").exists())
        self.assertFalse((self.home / "desktop-client").exists())
        self.assertFalse(list(self.home.glob("mail-*.bm")))

    @new_device
    def test_personal_client_missing_secret_retry_and_relaunch(self):
        ui = self.ui
        self.provider.oauth_id = "123-private.apps.googleusercontent.com"
        self.provider.oauth_secret = "fixture-secret"
        ui.click(570, 461)
        self.paste_oauth(self.provider.oauth_id)
        ui.key("Return")
        self.assertFalse((self.home / "sign-in").exists())
        self.connect(wait=False)
        self.wait_for("/token")
        self.assertEqual(self.calls("/token")[0][-1], 400)
        self.assertNotIn("client_secret", parse_qs(self.calls("/token")[0][3]))
        self.assertFalse(self.provider.vault)
        page = self.home / "sign-in"
        page.unlink()
        ui.click(415, 409)
        self.paste_oauth(self.provider.oauth_secret)
        ui.key("Return")
        self.connect()
        self.assertNotIn(self.provider.oauth_secret, page.read_text())
        self.assertEqual(json.loads(self.provider.vault)["client"],
                         {"id": self.provider.oauth_id, "secret": self.provider.oauth_secret, "personal": True})
        self.assertIn("https://mail.google.com/", self.provider.auth["scope"])
        self.assertIn("calendar.events", self.provider.auth["scope"])
        self.assertIn("contacts.other.readonly", self.provider.auth["scope"])
        self.quit()
        count = len(self.calls("/token"))
        page.unlink()
        ui.launch(**self.launch)
        self.wait_for("/token", count + 1)
        self.wait_for("/profile", 2)
        self.assertFalse(page.exists())
        self.assertEqual(parse_qs(self.calls("/token")[-1][3])["grant_type"], ["refresh_token"])
        self.quit()
        for path in self.home.rglob("*"):
            if path.is_file():
                self.assertNotIn(self.provider.oauth_secret.encode(), path.read_bytes())

    @new_device
    def test_desktop_client_json_file_without_a_secret_and_guide_scopes(self):
        ui = self.ui
        self.provider.oauth_id = "345-studio.apps.googleusercontent.com"
        self.provider.oauth_secret = ""
        picker = Path(self.work.name) / "zenity"
        picker.write_text('#!/bin/sh\nprintf "%s" "$BLOODMAIL_HOME/client.json"\n')
        picker.chmod(0o700)
        selected = self.home / "client.json"
        selected.write_text(json.dumps({"installed": {"client_id": self.provider.oauth_id,
                            "token_uri": "https://example.test/other", "redirect_uris": ["https://example.test/"]}}))
        ui.click(570, 461)
        ui.click(754, 512)  # No Google Contacts.
        ui.click(732, 383)  # Copy the scope list without opening the browser.
        scopes = ui.clipboard().splitlines()
        self.assertEqual(len(scopes), 6)
        self.assertFalse(any("contacts" in scope for scope in scopes))
        ui.click(692, 573)  # Choose the file Google supplied in step 4.
        time.sleep(0.15)
        selected.unlink()
        ui.key("Return")
        self.connect()
        self.assertNotIn("contacts", self.provider.auth["scope"])
        self.assertNotIn("client_secret", parse_qs(self.calls("/token")[0][3]))
        self.assertFalse(list(self.home.glob("part-*.bm")))
        self.assertFalse(self.calls("/v1/otherContacts"))

    @new_device
    def test_oauth_file_drop_is_local_and_never_uses_an_imported_endpoint(self):
        ui = self.ui
        self.provider.oauth_id = "457-test.apps.googleusercontent.com"
        self.provider.oauth_secret = "fake-file-value"
        page = self.home / "sign-in"
        selected = self.home / "desktop credentials.json"
        selected.write_text(json.dumps({"installed": {
            "client_id": self.provider.oauth_id, "client_secret": self.provider.oauth_secret,
            "auth_uri": "https://example.test/other", "token_uri": "https://example.test/",
            "redirect_uris": ["https://example.test/"]}}))
        self.assertEqual(self.file_drag(selected, x=570, y=250), "outside")
        ui.click(570, 461)
        self.assertEqual(self.file_drag(selected, x=570, y=250), "copied")
        self.assertFalse(page.exists())
        self.assertFalse(list(self.home.glob("part-*.bm")))
        ui.key("Escape", "Escape")
        ui.key("Return")
        time.sleep(0.2)
        self.assertFalse(page.exists(), "A cancelled import must be forgotten")
        self.assertEqual(self.file_drag(selected, x=570, y=250), "copied")
        time.sleep(0.15)
        selected.unlink()
        ui.key("Return")
        self.connect()
        self.assertNotIn(self.provider.oauth_secret, page.read_text())
        self.assertFalse(list(self.home.glob("part-*.bm")))

    def test_previously_bundled_login_waits_for_own_client_and_preserves_mail(self):
        ui = self.ui
        self.connect()
        self.wait_for("/batch")
        self.wait_for("/events")
        self.quit()
        old = json.loads(self.provider.vault)
        old["client"] = {"id": "retired.apps.googleusercontent.com", "secret": "old-test"}
        self.provider.vault = json.dumps(old).encode()
        self.provider.desktop_client = b""
        (self.home / "desktop-client").unlink()
        page = self.home / "sign-in"
        page.unlink()
        sent = len(self.provider.calls)
        ui.launch(**self.launch)
        time.sleep(0.55)
        self.assertFalse(page.exists())
        self.assertEqual(len(self.provider.calls), sent, "No request may use the former build's OAuth client")
        self.provider.oauth_id = "975-private.apps.googleusercontent.com"
        self.provider.oauth_secret = "owner"
        self.paste_oauth(json.dumps({"installed": {"client_id": self.provider.oauth_id,
                                                   "client_secret": self.provider.oauth_secret}}))
        ui.key("Return")
        self.complete_auth(wait=False)
        self.until(lambda: json.loads(self.provider.vault)["client"].get("personal"), "Reconnected with own desktop client")
        self.assertEqual(json.loads(self.provider.vault)["storage"], old["storage"])
        self.assertEqual(len(self.calls("/batch")), 1)
        self.assertFalse(any("retired.apps" in c[3] for c in self.calls("/token")))

    def test_change_client_requires_the_original_identity_and_preserves_the_index(self):
        ui = self.ui
        self.connect()
        self.wait_for("/batch")
        before = json.loads(self.provider.vault)
        page = self.home / "sign-in"
        ui.key("ctrl+comma")
        ui.click(180, 188)
        ui.click(968, 615)
        self.provider.oauth_id = "576-cloud.apps.googleusercontent.com"
        self.provider.oauth_secret = "fixture-switch"
        self.paste_oauth(json.dumps({"installed": {"client_id": self.provider.oauth_id,
                                                   "client_secret": self.provider.oauth_secret}}))
        page.unlink()
        self.provider.identity = "other@example.test"
        self.provider.subject = "different-owner"
        identities = len(self.calls("/v1/userinfo"))
        ui.key("Return")
        self.complete_auth(wait=False)
        self.wait_for("/v1/userinfo", identities + 1)
        self.assertEqual(json.loads(self.provider.vault), before)
        self.provider.identity, self.provider.subject = ACCOUNT, "google-user-001"
        page.unlink()
        ui.key("Return")
        self.complete_auth(wait=False)
        self.until(lambda: json.loads(self.provider.vault)["client"]["id"] == self.provider.oauth_id,
                   "Expected the verified client to be saved")
        self.assertEqual(json.loads(self.provider.vault)["storage"], before["storage"])
        ui.click(968, 615)
        page.unlink()
        self.provider.oauth_id, self.provider.oauth_secret = CLIENT, "synthetic"
        self.paste_oauth(json.dumps({"installed": {"client_id": CLIENT, "client_secret": "synthetic"}}))
        ui.key("Return")
        self.complete_auth(wait=False)
        self.until(lambda: json.loads(self.provider.vault)["client"]["id"] == CLIENT, "Restore the original personal client")
        self.assertEqual(len(self.calls("/batch")), 1)
        self.assertEqual(json.loads(self.provider.vault)["storage"], before["storage"])

    def test_added_mailbox_uses_its_own_client_and_both_refresh_after_restart(self):
        ui = self.ui
        self.provider.expire_once = False
        self.connect()
        self.wait_for("/batch")
        original = self.provider.response
        self.provider.oauth_id = "222-other.apps.googleusercontent.com"
        self.provider.oauth_secret = "fixture-second"
        self.provider.identity, self.provider.subject = "second@example.test", "second-google-id"

        def separate(kind, method, parsed, query, body, token, etag):
            if kind == 1:
                form = parse_qs(body)
                if form["grant_type"] == ["refresh_token"]:
                    if form["client_id"] == [CLIENT]:
                        self.assertEqual(form["client_secret"], ["synthetic"])
                        self.assertEqual(form["refresh_token"], ["fixture-persist"])
                        return 200, {"access_token": "first-account", "expires_in": 3600}
                    self.assertEqual(form["client_id"], [self.provider.oauth_id])
                    self.assertEqual(form["client_secret"], [self.provider.oauth_secret])
                    self.assertEqual(form["refresh_token"], ["fixture-second-refresh"])
                    self.provider.token = "refreshed-second-account"
                    return 200, {"access_token": self.provider.token, "expires_in": 3600}
                status, result = original(kind, method, parsed, query, body, token, etag)
                result["refresh_token"] = "fixture-second-refresh"
                return status, result
            if token == "first-account":
                if parsed.path.endswith("/profile"):
                    return 200, {"emailAddress": ACCOUNT, "historyId": "101"}
                if parsed.path.endswith("/history"):
                    return 200, {"historyId": "101"}
                return 503, {}
            return original(kind, method, parsed, query, body, token, etag)

        self.provider.response = separate
        ui.click(140, 675)
        ui.click(331, 511)
        self.paste_oauth(json.dumps({"installed": {"client_id": self.provider.oauth_id,
                                                   "client_secret": self.provider.oauth_secret}}))
        page = self.home / "sign-in"
        page.unlink()
        ui.key("Return")
        self.complete_auth(wait=False)
        self.assertIn("select_account", self.provider.auth["prompt"])
        self.assertNotIn("login_hint", self.provider.auth)
        self.wait_for("/batch", 2)
        self.assertEqual(list(json.loads(self.provider.vault)), ["accounts_key"])
        self.quit()
        page.unlink()
        tokens = len(self.calls("/token"))
        ui.launch(**self.launch)
        self.wait_for("/token", tokens + 2)
        self.assertEqual({parse_qs(call[3])["client_id"][0] for call in self.calls("/token")[tokens:]},
                         {CLIENT, self.provider.oauth_id})
        self.assertFalse(page.exists())

    def reconnect_legacy_account(self):
        # Older accounts can update access through ordinary account settings.
        # Neither the index nor a second OAuth flow should require a mode picker.
        ui = self.ui
        (self.home / "sign-in").unlink()
        ui.key("ctrl+comma")
        ui.click(180, 188)
        ui.click(977, 418)
        time.sleep(0.25)
        ui.click(661, 459)
        self.complete_auth(wait=False)

    def test_first_sign_in_includes_indexing_without_a_separate_prompt(self):
        self.connect()
        scopes = self.provider.auth["scope"].split()
        self.assertIn("https://mail.google.com/", scopes)
        self.assertNotIn("https://www.googleapis.com/auth/gmail.modify", scopes)
        self.assertTrue(json.loads(self.provider.vault)["imap"])
        self.assertFalse(any(call[0] == "LIST" for call in self.provider.calls))  # Small inbox
        self.quit()

    def test_fast_import_upgrades_partial_mail_and_reconciles_every_id(self):
        ui = self.ui
        response = self.provider.response
        sequence = []
        scans = []
        ids = ["a123"] + [format(n, "x") for n in range(1, 400)]
        scope = "https://mail.google.com/"

        def large(kind, method, parsed, query, body, token, etag):
            if kind == 11:
                assert parsed.hostname == "imap.gmail.com" and len(etag) == 43
                assert scope in self.provider.auth["scope"].split()
                sequence.append((method, body))
                if method == "LIST":
                    assert base64.b64decode(token) == f"user={ACCOUNT}\x01auth=Bearer initial\x01\x01".encode()
                    return 200, '* LIST (\\All) "/" "All Mail"\r\n'
                assert not token
                if method == "EXAMINE":
                    return 200, "* 400 EXISTS\r\n* OK [UIDVALIDITY 98] valid\r\n"
                if method == "FETCH":
                    lo, hi = map(int, body.split(":"))
                    result = []
                    for seq in range(lo, hi + 1):
                        number = int(ids[400 - seq], 16)
                        raw = f"From: Sam <sam@example.test>\r\nSubject: Letter {seq}\r\n\r\n"
                        result.append(f"* {seq} FETCH (X-GM-MSGID {number} X-GM-THRID {number} X-GM-LABELS (\\Inbox) "
                                      f'FLAGS () INTERNALDATE "01-Jan-2026 09:00:00 +0000" '
                                      f"BODY[HEADER.FIELDS (FROM SUBJECT)] {{{len(raw)}}}\r\n{raw})\r\n")
                    return 200, "".join(result)
                assert method == "DISCONNECT"
                return 200, ""
            if parsed.path == GMAIL + "profile":
                return 200, {"emailAddress": ACCOUNT, "historyId": self.provider.history, "messagesTotal": 400}
            if parsed.path == GMAIL + "messages" and "q" not in query:
                if "labelIds" in query:
                    return 200, {"messages": [{"id": ids[0]}]}
                if not sequence:
                    return 503, {}
                scans.append(True)
                return 200, {"messages": [{"id": key} for key in ids]}
            if parsed.path == "/batch" and scans:
                # The only remaining work should be the idle body queue.
                assert "format=metadata" not in body
                return 429, {}
            return response(kind, method, parsed, query, body, token, etag)

        self.provider.response = large
        self.provider.legacy_grant = True
        self.connect(wait=False)
        self.until(lambda: any(v[4] == 503 for v in self.calls("/messages")), "Partial first sync")
        self.assertFalse(json.loads(self.provider.vault)["imap"])
        self.assertFalse(sequence)
        time.sleep(0.35)
        # The ETA counts down through a retry even with the count unchanged.
        # Sample the number to the left of the fixed "s left" suffix.
        pixels = Pixels(ui)
        self.addCleanup(pixels.close)

        def seconds_digit():
            return [pixels.at(x, y) for y in range(623, 632) for x in range(151, 171, 2)]

        before = seconds_digit()
        self.until(lambda: seconds_digit() != before, "Live time remaining")
        self.reconnect_legacy_account()
        self.assertIn(scope, self.provider.auth["scope"])
        self.assertNotIn("gmail.modify", self.provider.auth["scope"])
        self.assertEqual(self.provider.auth["login_hint"], ACCOUNT)
        self.until(lambda: scans and sequence[-1][0] == "DISCONNECT", "Mailbox reconciliation")
        self.assertEqual(sequence, [("LIST", ""), ("EXAMINE", "All Mail"), ("FETCH", "145:400"),
                                    ("FETCH", "1:144"), ("DISCONNECT", "")])
        self.assertTrue(json.loads(self.provider.vault)["imap"])
        self.quit()
        ui.launch(**self.launch)
        self.until(lambda: self.provider.refreshes > 0, "Restored account")
        self.assertEqual(len(sequence), 5)
        self.assertEqual(len(scans), 1)
        self.quit()

    def test_quit_during_automatic_indexing_resumes_the_saved_range_and_grant(self):
        self.resume_fast_import()

    def test_legacy_reconnect_survives_a_keyring_that_cannot_replace_the_saved_login(self):
        self.resume_fast_import(read_only=True)

    def test_signing_out_partway_resumes_the_same_index_after_sign_in(self):
        self.resume_fast_import(sign_out=True)

    def resume_fast_import(self, *, read_only=False, sign_out=False):
        ui = self.ui
        page = self.home / "sign-in"
        ranges, renewals = [], []
        interrupted = threading.Event()
        self.addCleanup(interrupted.set)
        scope = "https://mail.google.com/"

        def install(google, restarting):
            google.expire_once = False
            original = google.response

            def large(kind, method, parsed, query, body, token, etag):
                if kind == 1:
                    form = parse_qs(body)
                    if "refresh_token" in form:
                        renewals.append(form["refresh_token"][0])
                        google.token = "refreshed-1"
                        # Google can omit both refresh_token and scope on renewal.
                        return 200, {"access_token": google.token, "expires_in": 3600}
                    status, reply = original(kind, method, parsed, query, body, token, etag)
                    if scope in reply["scope"].split():
                        reply["refresh_token"] = "fixture-upgraded"
                        # An unchanged grant can also omit scope at code exchange.
                        if not sign_out:
                            del reply["scope"]
                    return status, reply
                if kind == 11:
                    if method == "LIST":
                        assert base64.b64decode(token) == f"user={ACCOUNT}\x01auth=Bearer {google.token}\x01\x01".encode()
                        return 200, '* LIST (\\All) "/" "All Mail"\r\n'
                    if method == "EXAMINE":
                        return 200, "* 900 EXISTS\r\n* OK [UIDVALIDITY 98] valid\r\n"
                    if method == "FETCH":
                        ranges.append(body)
                        if len(ranges) == 1:
                            raw = "From: Sam <sam@example.test>\r\nSubject: Letter\r\n\r\n"
                            return 200, "".join(
                                f"* {i} FETCH (X-GM-MSGID {i} X-GM-THRID {i} X-GM-LABELS (\\Inbox) "
                                f'FLAGS () INTERNALDATE "01-Jan-2026 09:00:00 +0000" '
                                f"BODY[HEADER.FIELDS (FROM SUBJECT)] {{{len(raw)}}}\r\n{raw})\r\n"
                                for i in range(645, 901))
                        # Quit with a range in flight. Its completion must not advance the checkpoint.
                        if not restarting and not sign_out:
                            interrupted.wait(5)
                        return 503, ""
                    assert method == "DISCONNECT"
                    return 200, ""
                if parsed.path == GMAIL + "profile":
                    return 200, {"emailAddress": ACCOUNT, "historyId": google.history, "messagesTotal": 900}
                if parsed.path == GMAIL + "messages" and "q" not in query:
                    if "labelIds" in query:
                        return 200, {"messages": [{"id": "a123"}]}
                    return 503, {}
                return original(kind, method, parsed, query, body, token, etag)

            google.response = large

        install(self.provider, False)
        self.provider.legacy_grant = read_only
        self.connect(wait=False)
        if read_only:
            self.until(lambda: any(v[4] == 503 for v in self.calls("/messages")), "First page")
            saved = json.loads(self.provider.vault)
            self.assertFalse(saved["imap"])
            self.provider.locked = True
            time.sleep(0.3)
            self.reconnect_legacy_account()
        self.until(lambda: len(ranges) == 2, "Second IMAP range")
        if sign_out:
            self.wait_for("/v1/userinfo")
            self.sign_out()
            self.assertTrue(self.provider.offline_key)
            self.connect(wait=False)
            self.until(lambda: len(ranges) >= 3, "Restored saved headers")
            self.assertEqual(ranges[:3], ["645:900", "389:644", "389:644"])
            self.assertEqual(len([v for v in self.calls("/messages") if "labelIds" in v[2]]), 1)
            self.quit()
            return
        page.unlink()
        self.quit()
        interrupted.set()
        self.assertEqual(ranges, ["645:900", "389:644"])
        if read_only:
            self.assertEqual(json.loads(self.provider.vault), saved)
            update = (self.home / "renewal.bm").read_bytes()
            for secret in (b"fixture-upgraded", ACCOUNT.encode(), saved["storage"].encode()):
                self.assertNotIn(secret, update)
        else:
            self.assertFalse((self.home / "renewal.bm").exists())

        # Use a fresh connection so a late reply cannot reach the new process.
        next_google = FakeGoogle()
        self.addCleanup(next_google.close)
        next_google.vault = self.provider.vault
        self.provider = next_google
        install(self.provider, True)
        fd = self.provider.client.fileno()
        ui.env["PROVIDER_TEST_FD"] = str(fd)
        ui.launch(exe=self.exe, demo=False, pass_fds=(fd,))
        self.until(lambda: renewals, "Renewed Google session")
        self.assertEqual(renewals, ["fixture-upgraded"])
        self.until(lambda: len(ranges) >= 3, "Resumed fast import")
        self.assertEqual(ranges[2], "389:644")
        self.assertFalse(page.exists())
        self.quit()

    def sign_out(self, *, erase=False):
        self.ui.key("ctrl+comma")
        self.ui.click(977, 158)
        if erase:
            self.ui.click(434, 405)
        self.ui.click(700, 405)
        self.until(lambda: not self.provider.vault and not (self.home / "session").exists(), "Signed out")
        (self.home / "sign-in").unlink(missing_ok=True)
        time.sleep(0.25)

    def test_workspace_blood_preference_survives_restart_sign_out_and_return(self):
        ui = self.ui
        self.connect()
        ui.key("ctrl+comma")
        ui.click(265, 445)
        mode = self.home / "blood-mode"
        self.until(mode.exists, "Expected the device-wide opt-out")
        self.assertEqual(mode.read_text(), "off")
        self.quit()
        ui.launch(**self.launch)
        self.wait_for("/events", 2)
        view = Pixels(ui)
        self.addCleanup(view.close)
        self.until(lambda: view.at(2, 42) == 0x141414, "Expected plain chrome after relaunch")
        self.sign_out()
        self.assertTrue(mode.exists())
        time.sleep(.63)
        corner = view.at(18, 68)
        self.assertLess(abs((corner >> 16) - (corner & 255)), 12)
        self.connect()
        self.wait_for("/events", 3)
        ui.key("ctrl+comma")
        ui.click(265, 445)
        self.until(lambda: not mode.exists(), "Switching back on should restore the default")
        self.until(lambda: view.at(2, 42) >> 16 > 95, "Expected the rim to return")

    def test_returning_account_reuses_its_index_and_fetches_only_new_arrivals(self):
        self.connect()
        self.wait_for("/history")
        self.wait_for("/v1/userinfo")
        credential = json.loads(self.provider.vault)
        self.sign_out()
        self.assertEqual(len(self.provider.offline_key), 43)
        self.assertNotEqual(self.provider.offline_key, credential["storage"].encode())
        index = (self.home / "indexes.bm").read_bytes()
        for value in (ACCOUNT, self.provider.subject, credential["storage"], credential["refresh"]):
            self.assertNotIn(value.encode(), index)
        for file in ("preferences.bm", "mailbox.bm", "renewal.bm", "pending.bm", "draft.bm"):
            self.assertFalse((self.home / file).exists())
        self.quit()
        self.provider.history = "808"
        before = len(self.provider.calls)
        self.ui.launch(**self.launch)
        time.sleep(0.25)
        self.assertEqual(len(self.provider.calls), before)
        self.assertFalse(self.provider.vault)
        self.connect(wait=False)
        self.assertEqual(self.wait_for("/history", 2)[2]["startHistoryId"], "101")
        self.assertIn("new808?format=full", self.wait_for("/batch", 2)[3])
        self.assertFalse(any(c[1] == GMAIL + "messages" and "q" not in c[2] for c in self.provider.calls[before:]))
        self.assertEqual(json.loads(self.provider.vault)["storage"], credential["storage"])
        self.assertFalse(self.provider.offline_key)
        self.ui.key("Return")
        self.wait_for("threads/news")
        self.ui.key("ctrl+a", "ctrl+c")
        self.assertEqual(self.ui.clipboard(), BODY)
        self.quit()

    def test_accent_survives_a_restart_and_reindex(self):
        self.connect()
        self.wait_for("/history")
        ui = self.ui
        view = Pixels(ui)
        self.addCleanup(view.close)
        ui.key("ctrl+comma")
        ui.click(266, 445)  # Blood mode off makes the switch follow the chosen accent.
        time.sleep(.28)
        ui.click(833, 288)  # Violet
        self.assertEqual(view.at(986, 478), 0x7244E7)
        ui.click(983, 678)
        ui.click(700, 405)
        self.wait_for("/batch", 2)
        self.wait_for("/history", 2)
        self.assertEqual(view.at(986, 478), 0x7244E7)
        self.quit()
        ui.launch(**self.launch)
        self.wait_for("/profile", 3)
        ui.key("ctrl+comma")
        self.assertEqual(view.at(986, 478), 0x7244E7)
        self.quit()

    def test_reindex_is_explicit_and_checks_gmail_before_replacing_the_cache(self):
        self.connect()
        self.wait_for("/history")
        ui = self.ui
        vault = self.provider.vault
        files = lambda: {p.name for p in self.home.glob("mail-*.bm")}
        before = files()
        self.assertTrue(before)
        ui.key("ctrl+comma")
        ui.click(983, 678)  # General > Mail index
        ui.key("Escape")
        self.assertEqual(len(self.calls("/profile")), 1)
        response = self.provider.response

        def offline(kind, method, parsed, query, body, token, etag):
            if parsed.path == GMAIL + "profile":
                return 503, {}
            return response(kind, method, parsed, query, body, token, etag)

        self.provider.response = offline
        ui.click(983, 678)
        ui.click(700, 405)
        self.wait_for("/profile", 2)
        self.assertEqual(files(), before)
        self.assertEqual(len(self.calls("/batch")), 1)
        self.provider.response = response
        ui.click(983, 678)
        ui.click(700, 405)
        self.wait_for("/profile", 3)
        self.assertIn("a123?format=full", self.wait_for("/batch", 2)[3])
        self.wait_for("/history", 2)
        self.assertEqual(self.provider.vault, vault)
        self.assertTrue(files())
        self.assertFalse(any(c[0] != "GET" and c[1].startswith(GMAIL) for c in self.provider.calls))
        self.quit()

    def test_expired_history_after_sign_in_recovers_only_the_gap(self):
        self.connect()
        self.wait_for("/history")
        self.wait_for("/v1/userinfo")
        self.sign_out()
        self.provider.history = "808"
        response = self.provider.response

        def expired(kind, method, parsed, query, body, token, etag):
            if parsed.path == GMAIL + "history" and query["startHistoryId"] == "101":
                return 404, {"error": {"code": 404}}
            if parsed.path == GMAIL + "messages" and "q" not in query:
                return 200, {"messages": [{"id": "new808"}, {"id": "a123"}], "resultSizeEstimate": 2}
            return response(kind, method, parsed, query, body, token, etag)

        self.provider.response = expired
        self.connect(wait=False)
        self.wait_for("/history", 3)
        self.assertEqual([call[2]["startHistoryId"] for call in self.calls("/history")[1:3]], ["101", "808"])
        batch = self.wait_for("/batch", 2)[3]
        self.assertIn("new808?format=full", batch)
        self.assertNotIn("a123?", batch)
        self.quit()
        events = len(self.calls("/events"))
        self.ui.launch(**self.launch)
        self.wait_for("/profile", 4)
        self.wait_for("/events", events + 1)
        self.assertEqual(len(self.calls("/batch")), 2)
        self.quit()

    def test_different_google_subject_cannot_inherit_a_reassigned_address(self):
        self.connect()
        self.wait_for("/history")
        self.wait_for("/v1/userinfo")
        original = json.loads(self.provider.vault)
        self.sign_out()
        self.provider.subject = "google-user-222"
        self.connect(wait=False)
        self.wait_for("/batch", 2)
        self.wait_for("/history", 2)
        other = json.loads(self.provider.vault)
        self.assertNotEqual(original["storage"], other["storage"])
        self.assertNotEqual(original["bucket"], other["bucket"])
        self.assertTrue(list(self.home.glob("index-*/mail-*.bm")))
        self.sign_out()
        self.provider.subject = "google-user-001"
        self.connect(wait=False)
        self.wait_for("/events", 3)
        self.assertEqual(json.loads(self.provider.vault)["storage"], original["storage"])
        self.assertEqual(len(self.calls("/batch")), 2)
        self.sign_out()
        self.ui.click(570, 550)
        self.ui.click(700, 405)
        self.until(lambda: not self.provider.offline_key, "Removed saved accounts")
        self.assertFalse((self.home / "indexes.bm").exists())
        self.assertFalse(list(self.home.rglob("mail-*.bm")))
        self.quit()

    def test_inbox_opens_before_all_folders_resumes_and_pages_without_google(self):
        ui = self.ui
        attempts = []
        response = self.provider.response
        start = int(time.time() * 1000)

        def paged(kind, method, parsed, query, body, token, etag):
            if parsed.path == GMAIL + "profile":
                return 200, {"emailAddress": ACCOUNT, "historyId": self.provider.history, "messagesTotal": 38}
            if parsed.path == GMAIL + "messages" and query.get("labelIds") == "INBOX":
                assert query["maxResults"] == "35"
                return 200, {"messages": [{"id": f"m{i}"} for i in range(35)]}
            if parsed.path == GMAIL + "drafts" and method == "GET":
                return 200, {"drafts": [{"id": "draft123", "message": {"id": "d123"}}]}
            if parsed.path == GMAIL + "messages" and "q" not in query:
                assert query["maxResults"] == "500" and query["includeSpamTrash"] == "true"
                cursor = query.get("pageToken")
                attempts.append(cursor)
                if cursor is None:
                    return 200, {"messages": [{"id": f"m{i}"} for i in range(35)],
                                 "nextPageToken": "mail +/2=", "resultSizeEstimate": 38}
                assert cursor == "mail +/2="
                if len(attempts) == 2:
                    return 503, {}
                return 200, {"messages": [{"id": "m35"}, {"id": "d123"}, {"id": "s123"}]}
            if parsed.path == "/batch":
                replies = []
                for item in body.split("GET /gmail/v1/users/me/messages/")[1:]:
                    key, rest = item.split("?", 1)
                    assert rest.startswith("format=full ")
                    msg = self.provider.message(full=True, draft=key == "d123")
                    flags = ["DRAFT"] if key == "d123" else ["SENT"] if key == "s123" else ["INBOX"]
                    ms = start - (int(key[1:]) if key.startswith("m") else 0) * 60000
                    msg.update(id=key, threadId="t" + key, labelIds=flags, internalDate=str(ms))
                    msg["payload"]["body"]["data"] = encode("Cached text " + key)
                    replies.append("--fixture\r\nContent-Type: application/http\r\n\r\nHTTP/1.1 200 OK\r\n"
                                   f"Content-Type: application/json\r\n\r\n{json.dumps(msg)}\r\n")
                return 200, "".join(replies) + "--fixture--\r\n"
            if parsed.path.startswith(GMAIL + "threads/t"):
                return 200, {"id": parsed.path.rsplit("/", 1)[-1], "messages": []}
            return response(kind, method, parsed, query, body, token, etag)

        self.provider.response = paged
        self.connect(wait=False)
        self.until(lambda: len(attempts) == 2, "Interrupted second list page")
        ui.key("Return")
        self.wait_for("threads/tm0")
        ui.key("ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "Cached text m0")
        ui.key("Escape", "ctrl+2")
        self.wait_for("/events")
        self.assertEqual(len(attempts), 2)
        self.quit()
        self.assertTrue(list(self.home.glob("mail-*.bm")))
        ui.launch(**self.launch)
        self.wait_for("/history")
        self.assertEqual(attempts, [None, "mail +/2=", "mail +/2="])
        before = len(self.calls("/messages"))
        ui.key("ctrl+comma")
        ui.click(172, 268)
        ui.click(1003, 158)
        ui.click(703, 405)
        ui.click(977, 225)
        access = ui.clipboard()

        def relay(tool, **params):
            result = ui.relay(access, tool, params)
            self.assertFalse(result["isError"], result)
            return json.loads(result["content"][0]["text"])

        results = relay("mail_search", limit=25)
        self.assertEqual(len(results["items"]), 25)
        other = relay("mail_search", cursor=results["nextCursor"])
        self.assertEqual([x["id"] for x in other["items"]], [f"m{i}" for i in range(25, 35)])
        self.assertEqual(relay("mail_search", cursor=other["nextCursor"])["items"][0]["id"], "m35")
        self.assertEqual(relay("mail_get", id="m35")["textStatus"], "permission_required")
        self.assertFalse(relay("mail_search", query="in:sent")["items"])
        ui.click(1000, 418)
        ui.click(703, 405)
        self.assertEqual(relay("mail_search", query="in:sent")["items"][0]["id"], "s123")
        self.assertEqual(relay("mail_search", query="in:drafts")["items"][0]["id"], "d123")
        ui.key("Escape")
        for key, expected in (("bracketright", "m35"), ("bracketleft", "m0")):
            ui.key(key, "Return")
            self.wait_for("threads/t" + expected, 2 if expected == "m0" else 1)
            ui.key("ctrl+a", "ctrl+c")
            self.assertEqual(ui.clipboard(), "Cached text " + expected)
            ui.key("Escape")
        self.assertEqual(len(self.calls("/messages")), before)
        self.assertEqual(len(self.calls("/batch")), 2)
        for file in self.home.glob("mail-*.bm"):
            value = file.read_bytes()
            for word in (b"Cached text", encode("Cached text m35").encode(), b"Weekend pages", b"reader@example.test"):
                self.assertNotIn(word, value)
        self.quit()

    def test_large_mailbox_reads_uncached_page_ahead_of_the_offline_queue(self):
        ui = self.ui
        response = self.provider.response
        start = int(time.time() * 1000)
        batches = []

        def message(key, full):
            msg = self.provider.message(full=full)
            msg.update(id=key, threadId="t" + key, labelIds=["INBOX"],
                       internalDate=str(start - int(key[1:]) * 60000))
            if full:
                msg["payload"]["body"]["data"] = encode("Page text " + key)
            return msg

        def large(kind, method, parsed, query, body, token, etag):
            if parsed.path == GMAIL + "profile":
                return 200, {"emailAddress": ACCOUNT, "historyId": self.provider.history, "messagesTotal": 28000}
            if parsed.path == GMAIL + "messages" and "q" not in query:
                count = 35 if "labelIds" in query else 500
                return 200, {"messages": [{"id": f"m{i}", "threadId": f"tm{i}"} for i in range(count)]}
            if parsed.path == "/batch":
                replies = []
                items = body.split("GET /gmail/v1/users/me/messages/")[1:]
                first = not batches
                batches.append(len(items))
                for i, item in enumerate(items):
                    full = first and i < 5
                    key, rest = item.split("?", 1)
                    assert rest.startswith("format=full " if full else "format=metadata&")
                    replies.append("--fixture\r\nContent-Type: application/http\r\n\r\nHTTP/1.1 200 OK\r\n"
                                   f"Content-Type: application/json\r\n\r\n{json.dumps(message(key, full))}\r\n")
                return 200, "".join(replies) + "--fixture--\r\n"
            if parsed.path == GMAIL + "messages/m35":
                assert query["format"] == "full"
                return 200, message("m35", True)
            if parsed.path == GMAIL + "threads/tm35":
                return 200, {"id": "tm35", "messages": []}
            return response(kind, method, parsed, query, body, token, etag)

        self.provider.response = large
        self.connect(wait=False)
        self.until(lambda: len(batches) >= 3, "Recent mail followed by two header batches")
        self.assertEqual(batches[:3], [35, 50, 50])
        for attempt in (1, 2):
            ui.key("bracketright", "Return")
            self.wait_for("threads/tm35", attempt)
            ui.key("ctrl+a", "ctrl+c")
            self.assertEqual(ui.clipboard(), "Page text m35")
            self.assertEqual(len(self.calls("messages/m35")), 1)
            self.quit()
            if attempt == 1:
                ui.launch(**self.launch)

    @new_device
    def test_first_run_requires_a_personal_client_and_never_uses_build_or_environment_credentials(self):
        ui = self.ui
        self.quit()
        self.assertNotIn(CLIENT.encode(), self.exe.read_bytes())
        ui.env.update(BLOODMAIL_CLIENT_ID=CLIENT, BLOODMAIL_CLIENT_SECRET="irrelevant")
        self.assertFalse((Path(self.work.name) / ".env").exists())
        picker = Path(self.work.name) / "zenity"
        picker.write_text('#!/bin/sh\ntouch "$BLOODMAIL_HOME/unexpected-picker"\nexit 1\n')
        picker.chmod(0o700)
        ui.launch("--calendar", "--full-inbox", **self.launch)
        ui.key("n", "ctrl+2", "ctrl+k", "Escape")
        self.assertFalse((self.home / "sign-in").exists())
        self.assertFalse(self.provider.calls)
        ui.key("Return")
        time.sleep(.2)
        self.assertFalse((self.home / "sign-in").exists())
        ui.key("Escape")
        self.setup_desktop_client()
        self.connect()
        self.assertFalse((self.home / "unexpected-picker").exists())
        self.assertEqual(json.loads(self.provider.vault)["account"], ACCOUNT)
        self.assertTrue((self.home / "session").exists())
        self.quit()
        (self.home / "sign-in").unlink()
        ui.launch(**self.launch)
        self.wait_for("/events", 2)
        self.assertFalse((self.home / "sign-in").exists())
        self.assertEqual(self.provider.refreshes, 2)

    def test_permissions_links_open_public_pages_without_starting_oauth(self):
        ui = self.ui
        page = self.home / "sign-in"
        ui.key("Tab", "Tab", "Return")
        time.sleep(0.25)
        ui.key("Tab", "Tab", "Tab", "Return")  # Contacts, Continue, Privacy
        self.until(lambda: page.exists() and page.stat().st_size, "Expected privacy policy")
        self.assertEqual(page.read_text(), "https://bloodmail.dipxsy.app/privacy")
        page.unlink()
        ui.xdo("windowsize", ui.wid, 560, 420)
        time.sleep(0.25)
        ui.click(336, 401)
        self.until(lambda: page.exists() and page.stat().st_size, "Expected terms")
        self.assertEqual(page.read_text(), "https://bloodmail.dipxsy.app/terms")
        self.assertFalse(self.provider.calls)
        self.assertFalse(self.provider.vault)

    def test_browser_reopen_cancel_and_start_over(self):
        ui = self.ui
        page = self.home / "sign-in"
        self.assertFalse(page.exists())
        ui.key("Return")
        self.until(lambda: page.exists() and page.stat().st_size, "Expected first browser launch")
        first = page.read_text()
        page.unlink()
        ui.key("n", "ctrl+2", "Return")
        self.until(lambda: page.exists() and page.stat().st_size, "Expected browser to reopen")
        self.assertEqual(first, page.read_text())
        page.unlink()
        ui.key("Escape")
        time.sleep(0.35)
        self.assertFalse(self.provider.calls)
        self.assertFalse(self.provider.vault)
        self.connect()
        original = parse_qs(urlsplit(first).query)
        for key in ("state", "code_challenge"):
            self.assertNotEqual(original[key][0], self.provider.auth[key])

    def test_declining_google_returns_to_welcome_and_allows_retry(self):
        ui = self.ui
        page = self.home / "sign-in"
        ui.click(570, 461)
        self.until(lambda: page.exists() and page.stat().st_size, "Expected browser")
        params = parse_qs(urlsplit(page.read_text()).query)
        page.unlink()
        callback = urlsplit(params["redirect_uri"][0])
        conn = http.client.HTTPConnection("127.0.0.1", callback.port, timeout=4)
        conn.request("GET", "/?error=access_denied&state=" + params["state"][0])
        response = conn.getresponse()
        self.assertIn(b"Return to Bloodmail", response.read())
        conn.close()
        time.sleep(0.25)
        self.assertFalse(self.provider.vault)
        self.assertFalse(self.provider.calls)
        self.assertFalse((self.home / "session").exists())
        self.connect()
        self.assertNotEqual(self.provider.auth["state"], params["state"][0])

    def test_locked_account_never_opens_a_sample_workspace(self):
        ui = self.ui
        self.connect()
        self.quit()
        self.provider.locked = True
        saved = self.provider.vault
        page = self.home / "sign-in"
        page.unlink()
        ui.launch(**self.launch)
        ui.key("Escape", "n", "ctrl+2", "Return")
        time.sleep(0.18)
        view = Pixels(ui)
        self.addCleanup(view.close)
        self.assertEqual(view.at(448, 461), 0xF9F9FA)
        self.assertFalse(page.exists())
        self.assertEqual(self.provider.vault, saved)
        self.assertEqual(len(self.calls("/events")), 1)
        self.provider.locked = False
        ui.key("Return")
        self.wait_for("/events", 2)
        self.assertFalse(page.exists())
        self.assertEqual(json.loads(self.provider.vault)["account"], ACCOUNT)
        self.quit()

    def test_upcoming_reminder_snoozes_and_does_not_repeat_on_refresh(self):
        self.provider.due_reminder = True
        self.connect()
        ui = self.ui
        view = Pixels(ui)
        self.addCleanup(view.close)
        self.until(lambda: view.at(834, 80) == 0x76A6FF, "Calendar reminder on top of the inbox")
        ui.click(1065, 92)
        self.assertNotEqual(view.at(834, 80), 0x76A6FF)
        ui.key("ctrl+r")
        self.wait_for("/events", 2)
        self.assertNotEqual(view.at(834, 80), 0x76A6FF)
        self.assertIn("UNREAD", self.provider.labels)
        self.assertEqual(self.provider.events, [])

    def test_delivery_from_unopened_html_survives_restart_and_links_to_the_receipt(self):
        ui = self.ui
        original = self.provider.message
        expected = self.provider.calendar_day.strftime("%A, %b %d, %Y")
        html = ('<h2>Item Shipped</h2><table><tr><td>Order placed on</td><td>Dec 25, 2024</td></tr>'
                '<tr><td>Order ID</td><td>OD123456789012345678</td></tr>'
                f'<tr><td>Delivery by</td><td><strong>by {expected}</strong></td></tr></table>')

        def message(full=False, draft=False):
            m = original(full, draft)
            if draft:
                return m
            p = m["payload"]
            fields = {"From": "Flipkart.com <no-reply@rmt.flipkart.com>",
                      "Subject": "Cotton Blend Shirt from your order has been shipped",
                      "Authentication-Results": "mx.google.com; dmarc=pass header.from=flipkart.com"}
            p["headers"] = [h for h in p["headers"] if h["name"] not in fields]
            p["headers"].extend({"name": k, "value": v} for k, v in fields.items())
            m["snippet"] = "One item has shipped. Order ID OD123456789012345678."
            p["mimeType"] = "text/html"
            if full:
                p["body"] = {"size": len(html), "data": encode(html)}
            return m

        def delivery_visible():
            # The blue all-day bar, away from the caption and tracking card.
            color = view.at(957, 152)
            return (color & 255) > (color >> 16) + 18

        self.provider.message = message
        self.connect()
        view = Pixels(ui)
        self.addCleanup(view.close)
        ui.key("ctrl+2", "d", "Right")
        self.until(delivery_visible, "Expected tomorrow's unopened shipment")
        ui.click(512, 152)
        ui.key("t")
        ui.click(808, 281)  # Mark delivered, local to Bloodmail.
        self.until(lambda: not delivery_visible(), "Remove the obsolete forecast")
        self.assertIn("UNREAD", self.provider.labels)
        events = len(self.calls("/events"))
        self.quit()
        cache = (self.home / "mailbox.bm").read_bytes()
        for value in (b"Cotton Blend Shirt", b"OD123456789012345678"):
            self.assertNotIn(value, cache)
        ui.launch(**self.launch)
        self.wait_for("/events", events + 1)
        ui.click(76, 539)  # Deliveries
        ui.click(510, 182)  # Past orders
        ui.key("t")
        ui.click(836, 311)  # Undo the local correction.
        ui.click(840, 335)  # Show in Calendar
        self.until(delivery_visible, "Restore the delivery date from cached mail")
        self.assertIn("UNREAD", self.provider.labels)
        ui.click(512, 152)
        ui.key("t")
        ui.click(607, 383)  # View email
        self.wait_for("a123/modify")
        ui.key("ctrl+a", "ctrl+c")
        body = ui.clipboard()
        self.assertIn(expected, body)
        self.assertIn("OD123456789012345678", body)
        self.assertFalse(any(c[0] != "GET" and c[1].startswith("/calendar/") for c in self.provider.calls))
        self.quit()

    def open_tomorrows_mail_event(self):
        # The day inherits the previous scroll position if noon is visible.
        # Locate the green event stripe instead of assuming a fixed start hour.
        ui = self.ui
        view = Pixels(ui)
        self.addCleanup(view.close)
        ui.key("ctrl+2", "d", "Right")
        def marker():
            return next((y for y in range(182, 695, 8) if view.at(320, y) == 0x219669), None)
        self.until(marker, "Expected tomorrow’s Gmail event in the visible hours")
        y = marker()
        self.assertIn("UNREAD", self.provider.labels)
        ui.click(512, y)
        self.assertIn("UNREAD", self.provider.labels)
        ui.click(661, min(y - 10, 509) + 111)  # From Gmail, below the location.
        self.wait_for("a123/modify")
        self.assertNotIn("UNREAD", self.provider.labels)
        ui.key("ctrl+a", "ctrl+c")
        return ui.clipboard()

    def test_plain_text_confirmation_shows_without_an_ics_or_google_writes(self):
        self.provider.invitation = "plain"
        self.connect()
        self.assertFalse(self.calls("messages/a123"))
        self.assertIn("Appointment ID: JM-12345", self.open_tomorrows_mail_event())
        self.assertFalse(self.calls("/events/import"))
        self.assertFalse(self.calls("/primary/events"))
        self.assertEqual(self.provider.events, [])

    def test_unopened_invitation_syncs_to_calendar_and_links_back_to_mail(self):
        self.provider.invitation = "attached"
        self.connect()
        self.wait_for("/attachments/calendar-id")
        self.wait_for("/primary/events")
        self.assertIn("UNREAD", self.provider.labels)
        self.assertFalse(self.calls("/events/import"))
        self.assertIn(BODY, self.open_tomorrows_mail_event())
        self.assertFalse(self.calls("/events/import"))
        self.quit()
        cache = (self.home / "mailbox.bm").read_bytes()
        for value in (b"Studio tour", b"BEGIN:VEVENT", b"Print workshop"):
            self.assertNotIn(value, cache)

    def test_private_invitation_copies_require_opt_in_and_deduplicate_on_restart(self):
        self.provider.invitation = "inline"
        self.connect()
        self.wait_for("/primary/events")
        ui = self.ui
        ui.key("ctrl+comma")
        ui.click(900, 590, 5)
        ui.click(900, 590, 5)
        ui.click(900, 590, 5)
        ui.click(900, 590, 5)
        ui.click(990, 650)  # Save missing invitations to Google
        self.assertFalse(self.calls("/events/import"))
        ui.click(687, 408)
        self.wait_for("/events/import")
        self.assertEqual(len(self.provider.events), 1)
        self.assertIn("UNREAD", self.provider.labels)
        self.quit()
        ui.launch(**self.launch)
        self.wait_for("/reader%40example.test/events", 2)
        self.assertEqual(len(self.calls("/events/import")), 1)
        self.assertFalse(self.calls("/modify"))
        self.quit()

    def start_push(self):
        ui = self.ui
        self.quit()
        sub = FakeSubscription(self.provider)
        self.addCleanup(sub.close)
        fd = sub.client.fileno()
        self.launch["pass_fds"] += (fd,)
        ui.env.update(PUSH_TEST_FD=str(fd), BLOODMAIL_PUBSUB_TOPIC=TOPIC,
                      BLOODMAIL_PUBSUB_SUBSCRIPTION=SUBSCRIPTION)
        ui.launch(**self.launch)
        self.connect()
        self.assertIn(PUBSUB, self.provider.auth["scope"].split())
        self.wait_for("/watch")
        self.assertTrue(sub.waiting.wait(timeout=2))
        return sub

    def background_window(self):
        ui = self.ui
        other = subprocess.Popen(["xmessage", "-title", "Background test", "Other app"], env=ui.env)
        self.addCleanup(other.wait, timeout=3)
        self.addCleanup(other.terminate)
        wid = ui.xdo("search", "--sync", "--onlyvisible", "--name", "^Background test$").strip().splitlines()[0]
        ui.xdo("windowfocus", "--sync", wid)

    @unittest.skipUnless(shutil.which("xmessage"), "Needs a second X client")
    def test_private_mail_alert_and_withdrawal_when_notifications_are_disabled(self):
        from notifications import isolated_notifications, receive

        ui = self.ui
        bus = self.enterContext(isolated_notifications(ui.env))
        sub = self.start_push()
        ui.key("ctrl+comma")
        ui.click(201, 348)
        ui.click(997, 225)  # Hide sender, subject and snippet.
        self.background_window()
        self.provider.history = "808"
        sub.deliver.set()
        self.assertTrue(sub.acked.wait(timeout=2), sub.failure)
        event = receive(bus)
        self.assertEqual(event[3:5], ["New mail", "Open your new message"])
        self.assertNotIn("Jamie", json.dumps(event))
        ui.xdo("windowfocus", "--sync", ui.wid)
        ui.click(997, 158)  # Turn off New mail. No outstanding alert should remain.
        self.assertEqual(receive(bus), ["closed", 1])
        print(json.dumps([1, "default"]), file=bus.stdin, flush=True)
        time.sleep(.1)
        self.assertFalse(self.calls("messages/new808/modify"))
        self.quit()

    @unittest.skipUnless(shutil.which("xmessage"), "Needs a second X client")
    def test_desktop_arrival_has_a_safe_preview_and_click_opens_the_right_email(self):
        from notifications import isolated_notifications, receive

        ui = self.ui
        bus = self.enterContext(isolated_notifications(ui.env))
        sub = self.start_push()
        original = self.provider.message

        def incoming(*args, **kwargs):
            m = original(*args, **kwargs)
            m.update(snippet="Please review <img src='no'> & sign.", labelIds=["INBOX", "UNREAD", "IMPORTANT"])
            return m
        self.provider.message = incoming
        ui.key("ctrl+2")
        self.background_window()
        self.provider.history = "808"
        sub.deliver.set()
        self.assertTrue(sub.acked.wait(timeout=2), sub.failure)
        event = receive(bus)
        self.assertEqual(event[:5], ["Bloodmail", 0, "mail-unread", "Jamie",
                                     "Live arrival\nPlease review &lt;img src='no'&gt; &amp; sign."])
        self.assertEqual(event[5], ["default", "Open", "open", "Open"])
        self.assertEqual(event[6]["urgency"], 2)
        self.assertEqual(event[6]["category"], "email.arrived")
        self.assertNotIn("new808", json.dumps(event))
        self.assertNotIn("example.test", json.dumps(event))
        self.assertFalse(self.calls("messages/new808/modify"))
        print(json.dumps([999, "default"]), file=bus.stdin, flush=True)
        time.sleep(0.1)
        self.assertFalse(self.calls("threads/news"))
        print(json.dumps([1, "open"]), file=bus.stdin, flush=True)
        self.wait_for("threads/news")
        self.wait_for("messages/new808/modify")
        ui.xdo("windowfocus", ui.wid)  # Xvfb has no window manager.
        ui.key("ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), BODY)
        self.quit()

    def test_automatic_inbox_listener_opens_live_mail_and_stops_when_disabled(self):
        ui = self.ui
        self.quit()
        client, server = socket.socketpair()
        self.addCleanup(client.close)
        self.addCleanup(server.close)
        server.settimeout(3)
        self.launch["pass_fds"] += (client.fileno(),)
        ui.env["IDLE_TEST_FD"] = str(client.fileno())
        ui.launch(**self.launch)
        self.connect()
        self.assertNotIn(PUBSUB, self.provider.auth["scope"].split())
        self.assertEqual(server.recv(1), b"+")
        count = len(self.calls("/history"))
        server.sendall(b"*")
        self.wait_for("/history", count + 1)
        self.assertFalse(self.calls("messages/new808/modify"))
        self.provider.history = "808"
        before = len(self.calls("/batch"))
        server.sendall(b"*")
        self.wait_for("/batch", before + 1)
        self.assertFalse(self.calls("messages/new808/modify"))
        time.sleep(.3)
        ui.key("ctrl+shift+o")
        self.wait_for("threads/news")
        self.wait_for("messages/new808/modify")
        ui.key("ctrl+comma")
        ui.click(201, 348)
        ui.click(997, 158)
        self.assertEqual(server.recv(1), b"-")
        self.assertFalse(self.calls("/watch"))
        self.quit()

    def test_new_mail_banner_opens_the_arriving_message_and_keeps_my_draft(self):
        ui = self.ui
        sub = self.start_push()
        ui.key("n")
        ui.xdo("type", "--delay", 4, "friend@example.test")
        self.provider.history = "808"
        before = len(self.calls("/batch"))
        sub.deliver.set()
        self.assertTrue(sub.acked.wait(timeout=2), sub.failure)
        self.wait_for("/batch", before + 1)
        time.sleep(0.25)
        self.assertFalse(self.calls("messages/new808/modify"))
        ui.click(925, 98)
        self.wait_for("threads/news")
        self.wait_for("messages/new808/modify")
        ui.key("ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), BODY)
        self.assertFalse(self.calls("messages/new808"))
        ui.key("ctrl+Tab")
        ui.key("ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "friend@example.test")
        self.quit()

    def test_opt_in_push_does_not_block_opens_and_uses_history_to_show_new_mail(self):
        ui = self.ui
        sub = self.start_push()
        ui.key("Return")
        self.wait_for("threads/f123")
        self.assertFalse(self.calls("messages/a123"))
        self.assertFalse(sub.deliver.is_set())
        ui.key("Escape")
        self.provider.history = "808"
        before = len(self.calls("/batch"))
        sub.deliver.set()
        self.assertTrue(sub.acked.wait(timeout=2), sub.failure)
        self.assertEqual(self.wait_for("/history", 2)[2]["startHistoryId"], "101")
        self.assertIn("new808?format=full", self.wait_for("/batch", before + 1)[3])
        self.assertIsNone(sub.failure)
        ui.key("Return")
        self.wait_for("threads/news")
        ui.key("ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), BODY)
        self.assertFalse(self.calls("messages/new808"))
        self.assertEqual(len(self.calls("/watch")), 1)
        self.assertEqual(len(self.calls("/history")), 2)
        self.quit()
        self.assertEqual(json.loads(self.provider.vault)["live_topic"], TOPIC)
        ui.launch(**self.launch)
        self.wait_for("/watch", 2)
        self.wait_for("/events", 2)
        ui.key("Return")
        self.wait_for("threads/news", 2)
        ui.key("ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), BODY)
        self.assertFalse(self.calls("messages/new808"))
        ui.key("Escape", "ctrl+comma")
        ui.click(977, 158)
        ui.click(700, 405)
        self.until(lambda: not self.provider.vault, "Cleared Gmail grant on sign-out")
        self.wait_for("/stop")
        self.assertEqual(len(self.calls("/stop")), 1)
        self.quit()

    def test_idle_cursor_check_does_not_paint_and_foreground_catches_changes(self):
        self.connect()
        self.assertNotIn(PUBSUB, self.provider.auth["scope"].split())
        ui = self.ui
        pixels = Pixels(ui)
        self.addCleanup(pixels.close)
        if not pixels.watch_paints():
            self.skipTest("XDamage support required")
        # Let both the connection notice and the encrypted header save finish.
        time.sleep(5)
        pixels.paints()
        self.assertEqual(self.wait_for("/history", 2)[2]["startHistoryId"], "101")
        self.assertEqual(pixels.paints(), 0)
        ui.xdo("windowfocus", pixels.root())
        self.provider.history = "103"
        self.provider.labels.add("STARRED")
        before = len(self.calls("/batch"))
        time.sleep(5.1)
        self.assertEqual(len(self.calls("/history")), 2)
        pixels.paints()
        start = time.monotonic()
        ui.xdo("windowfocus", ui.wid)
        self.until(lambda: len(self.calls("/batch")) > before, "foreground catch-up")
        self.assertLess(time.monotonic() - start, 2)
        self.until(lambda: pixels.paints() > 0, "redraw new mail")
        self.assertEqual(self.calls("/history")[-1][2]["startHistoryId"], "101")
        self.assertEqual(len(self.calls("/events")), 1)
        self.assertEqual(len(self.calls("/history")), 3)

    def quit(self):
        self.ui.key("ctrl+q")
        self.assertEqual(self.ui.app.wait(timeout=4), 0)

    def test_agents_use_stdin_and_a_single_mcp_tool_labels_new_mail_and_reader(self):
        ui = self.ui
        home = Path(self.work.name)
        programs = ("claude", "codex", "pi", "grok", "legacy", "model", "wait")
        fixture = home / "inference-fixture"
        subprocess.run(["clang", "-O1", "-o", fixture, ROOT / "tests/inference.c"], check=True)
        for name in programs:
            path = home / name
            shutil.copyfile(fixture, path)
            path.chmod(0o700)
            self.addCleanup(path.unlink, missing_ok=True)
        self.connect()
        ui.key("ctrl+comma")
        ui.click(172, 307)
        settings = self.home / "intelligence.bm"

        def current():
            return settings.read_bytes() if settings.is_file() else b""

        def prompts(name):
            path = home / (name + ".input")
            return path.read_text() if path.is_file() else ""

        def choose(x, name):
            previous = current()
            ui.click(x, 598)
            if name in ("model", "legacy", "wait"):
                ui.key("ctrl+a")
                ui.xdo("type", "--delay", "1", str(home / name))
            ui.key("Return")
            if name == "wait":
                self.until(lambda: (home / "wait.input").exists(), "Test program never started")
                ui.key("Escape")
                self.assertEqual(current(), previous)
                return
            self.until(lambda: current() != previous, name + " trial failed")
            self.assertEqual(prompts(name).count("Design review"), 1)
            self.assertNotIn(ACCOUNT, prompts(name))
            self.assertNotIn("Live arrival", prompts(name))
            self.assertNotIn(bytes(home / name), current())

        choose(390, "claude")
        choose(520, "codex")
        choose(725, "pi")
        choose(615, "grok")
        choose(815, "wait")
        choose(815, "legacy")
        choose(815, "model")
        self.provider.history = "808"
        ui.key("Escape", "ctrl+r")
        self.until(lambda: "Live arrival" in prompts("model"), "MCP missed new mail")
        ui.key("Return")
        self.until(lambda: prompts("model").count("Live arrival") == 2, "MCP missed opened mail")
        calls = [json.loads(line) for line in prompts("model").splitlines()]
        self.assertEqual(len(calls), 3)
        for request in calls:
            self.assertEqual(request["method"], "tools/call")
            self.assertEqual(request["params"]["name"], "classify_mail")
            self.assertNotIn(ACCOUNT, str(request))
        self.assertIn(BODY, calls[-1]["params"]["arguments"]["prompt"])
        self.assertNotIn(BODY, calls[-2]["params"]["arguments"]["prompt"])
        self.assertNotIn("Live arrival", prompts("legacy"))
        self.assertFalse(any(self.calls(path) for path in ("/v1/messages", "/v1/responses", "/v1beta/interactions")))
        self.quit()
        self.assertTrue((self.home / "highlights.bm").exists())
        self.assertNotIn(b"Review the sample pages tomorrow.", (self.home / "highlights.bm").read_bytes())

    def test_private_provider_setup_arrival_reader_and_cached_annotations(self):
        ui = self.ui
        requests = []
        original = self.provider.response
        key = "test-provider-key-123"
        summary = "Check the sample pages tomorrow."

        def respond(kind, method, parsed, query, body, token, etag):
            if kind not in (23, 24, 26):
                self.assertNotEqual(token, key)
                return original(kind, method, parsed, query, body, token, etag)
            payload = json.loads(body)
            self.assertEqual((method, token, etag), ("POST", key, ""))
            self.assertNotIn(ACCOUNT, body)
            self.assertNotIn(key, body)
            answer = json.dumps({"category": "reply", "summary": summary})
            if kind == 26:
                self.assertEqual(parsed.geturl(), "https://generativelanguage.googleapis.com/v1beta/interactions")
                self.assertFalse(payload["store"])
                self.assertEqual(payload["response_format"]["mime_type"], "application/json")
                self.assertEqual(payload["model"], "gemini-4-neon")
                requests.append(json.loads(payload["input"]))
                return 200, {"status": "completed", "steps": [
                    {"type": "model_output", "content": [{"type": "text", "text": answer}]}]}
            if kind == 23:
                self.assertEqual(payload["model"], "gpt-6.2-sol")
                self.assertEqual(payload["reasoning"]["effort"], "low")
                self.assertEqual(parsed.geturl(), "https://api.openai.com/v1/responses")
                self.assertFalse(payload["store"])
                self.assertTrue(payload["text"]["format"]["strict"])
                requests.append(json.loads(payload["input"]))
                return 200, {"output": [{"type": "message", "content": [{"type": "output_text", "text": answer}]}]}
            self.assertEqual(parsed.geturl(), "https://api.anthropic.com/v1/messages")
            self.assertEqual(payload["output_config"]["format"]["type"], "json_schema")
            requests.append(json.loads(payload["messages"][0]["content"]))
            if len(requests) == 1:
                return 401, {}
            return 200, {"content": [{"type": "text", "text": answer}]}

        self.provider.response = respond
        self.connect()
        ui.key("ctrl+comma")
        ui.click(172, 307)
        ui.click(971, 470)
        ui.xdo("type", key)
        ui.key("Return")
        self.wait_for("/v1/messages")
        self.assertFalse((self.home / "intelligence.bm").exists())
        ui.key("Escape")
        ui.click(971, 342)
        ui.xdo("type", key)
        view = Pixels(ui)
        self.addCleanup(view.close)
        def field():
            return [view.at(x, 301) for x in range(390, 477, 2)]
        mask = field()
        ui.click(743, 301)
        self.assertNotEqual(mask, field())
        ui.key("Tab")
        self.assertEqual(mask, field())
        ui.key("Down", "Down", "Down", "Return", "Return")
        self.wait_for("/v1/responses")
        self.until(lambda: (self.home / "intelligence.bm").exists(), "No encrypted model config")
        self.assertEqual([r["subject"] for r in requests], ["Design review", "Design review"])
        self.assertNotIn(key.encode(), self.provider.vault)
        self.provider.history = "808"
        ui.key("Escape", "ctrl+r")
        self.wait_for("/v1/responses", 2)
        self.assertEqual(requests[-1], {"sender": "Jamie", "subject": "Live arrival", "message": "The new sample pages..."})
        ui.key("Return")
        self.wait_for("/v1/responses", 3)
        self.assertEqual(requests[-1]["message"], BODY)
        self.quit()
        self.assertTrue((self.home / "highlights.bm").exists())
        for file in self.home.glob("*.bm"):
            self.assertNotIn(key.encode(), file.read_bytes())
            self.assertNotIn(summary.encode(), file.read_bytes())
        count = len(self.calls("/events"))
        ui.launch(**self.launch)
        self.wait_for("/events", count + 1)
        ui.key("Return", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), BODY)
        time.sleep(0.3)
        ui.click(960, 227)
        self.assertEqual(ui.clipboard(), summary)
        ui.click(990, 227)
        ui.key("ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), BODY)
        self.assertEqual(len(requests), 4, "Reopening an unchanged message must reuse its highlight")
        ui.key("ctrl+comma")
        ui.click(172, 307)
        ui.click(971, 470)
        ui.xdo("type", key)
        ui.key("Return")
        self.wait_for("/v1/messages", 2)
        self.until(lambda: not (self.home / "highlights.bm").exists(), "Prior model cache was retained")
        ui.click(971, 470)
        ui.click(414, 460)
        ui.click(677, 408)
        ui.click(971, 406)
        ui.xdo("type", key)
        ui.click(719, 351)
        ui.click(669, 423)
        ui.key("Return")
        self.wait_for("/v1beta/interactions")
        self.assertEqual(requests[-1]["subject"], "Design review")
        # Returning to the reader should use the new source for its summary.
        ui.key("Escape")
        self.wait_for("/v1beta/interactions", 2)
        self.assertEqual(requests[-1]["subject"], "Live arrival")
        self.assertEqual(requests[-1]["message"], BODY)
        self.quit()

    def test_incoming_filter_waits_for_evidence_and_supports_undo(self):
        ui = self.ui
        response = self.provider.response
        subjects = []

        def classify(kind, method, parsed, query, body, token, etag):
            if kind == 23:
                subjects.append(json.loads(json.loads(body)["input"])["subject"])
                result = json.dumps({"category": "spam", "summary": "An unsolicited gambling offer."})
                return 200, {"output": [{"type": "message", "content": [{"type": "output_text", "text": result}]}]}
            if parsed.path == GMAIL + "messages/new808/modify":
                return 200, {"labelIds": json.loads(body)["addLabelIds"] + ["UNREAD"]}
            status, data = response(kind, method, parsed, query, body, token, etag)
            if parsed.path == "/batch" and isinstance(data, str):
                data = data.replace("Live arrival", "A new casino bonus")
            return status, data

        self.provider.response = classify
        self.connect()
        ui.key("ctrl+comma")
        ui.click(172, 307)
        ui.click(970, 342)
        ui.xdo("type", "fixture-key-12345")
        ui.key("Return")
        self.wait_for("/v1/responses")
        self.until(lambda: (self.home / "intelligence.bm").exists(), "Provider setup failed")
        for _ in range(3):
            ui.click(870, 580, button=5)
        ui.click(1003, 634)
        ui.click(685, 407)
        ui.key("Escape")
        self.assertFalse(self.calls("/modify"))
        self.provider.history = "808"
        ui.key("ctrl+r")
        target = "messages/new808/modify"
        self.assertEqual(json.loads(self.wait_for(target)[3]), {"addLabelIds": ["SPAM"], "removeLabelIds": ["INBOX"]})
        self.assertEqual(subjects, ["Design review", "A new casino bonus"])
        ui.key("ctrl+z")
        self.assertEqual(json.loads(self.wait_for(target, 2)[3]), {"addLabelIds": ["INBOX"], "removeLabelIds": ["SPAM"]})
        self.quit()

    def test_label_history_is_opt_in_and_resumes_without_rebilling(self):
        ui = self.ui
        requests = []
        response = self.provider.response

        def model(kind, method, parsed, query, body, token, etag):
            if kind != 23:
                return response(kind, method, parsed, query, body, token, etag)
            requests.append(json.loads(json.loads(body)["input"]))
            answer = json.dumps({"category": "reply", "summary": "Check the print proofs."})
            return 200, {"output": [{"type": "message", "content": [{"type": "output_text", "text": answer}]}]}

        self.provider.response = model
        self.connect()
        ui.key("ctrl+comma")
        ui.click(172, 307)
        ui.click(971, 342)
        ui.xdo("type", "fixture-key-12345")
        ui.key("Return")
        self.wait_for("/v1/responses")
        self.until(lambda: (self.home / "intelligence.bm").exists(), "No encrypted model config")
        ui.click(962, 158)
        ui.key("Escape")
        self.assertEqual([r["subject"] for r in requests], ["Design review"])
        ui.click(962, 158)
        ui.click(690, 430)
        self.wait_for("/v1/responses", 2)
        self.assertEqual(requests[-1], {"sender": "Jamie", "subject": SUBJECT, "message": "The new sample pages..."})
        self.quit()
        count = len(self.calls("/events"))
        ui.launch(**self.launch)
        self.wait_for("/events", count + 1)
        ui.key("ctrl+comma")
        ui.click(172, 307)
        self.assertEqual(len(requests), 2)
        self.quit()

    def test_signin_open_reply_draft_and_resume(self):
        ui = self.ui
        self.connect()
        self.assertEqual(self.provider.refreshes, 1)
        self.assertEqual([x[-1] for x in self.calls("/calendarList")], [401, 200])
        self.assertEqual(len(self.calls("/batch")), 1)
        self.assertFalse(self.calls("messages/a123"))
        ui.key("Return")
        self.wait_for("messages/a123/modify")
        self.assertFalse(self.calls("messages/a123"))
        self.assertNotIn("UNREAD", self.provider.labels)
        ui.key("ctrl+a", "ctrl+c")
        self.assertIn(BODY, ui.clipboard())
        ui.key("r")
        ui.xdo("type", "Ready on my side.")
        ui.key("ctrl+s")
        draft = json.loads(self.wait_for("/drafts")[3])["message"]
        self.assertEqual(draft["threadId"], "f123")
        mime = email.message_from_bytes(base64.urlsafe_b64decode(draft["raw"] + "==="), policy=default)
        self.assertEqual(str(mime["To"]), "jamie@example.test")
        self.assertEqual(str(mime["In-Reply-To"]), "<pages.1@example.test>")
        self.assertIn("Ready on my side.", mime.get_body().get_content())
        self.wait_for("messages/d123")
        self.quit()
        cache = (self.home / "mailbox.bm").read_bytes()
        self.assertGreater(len(cache), 128)
        for word in (BODY, SUBJECT, ACCOUNT, "fixture-persist", "Ready on my side."):
            self.assertNotIn(word.encode(), cache)
        self.assertEqual(json.loads(self.provider.vault)["account"], ACCOUNT)
        self.provider.history = "105"
        self.provider.labels.add("STARRED")
        ui.launch(**self.launch)
        self.assertEqual(self.wait_for("/history", 2)[2]["startHistoryId"], "101")
        self.wait_for("/events", 2)
        self.assertEqual(self.provider.refreshes, 2)
        self.assertFalse(self.calls("messages/a123"))
        self.quit()

    def test_label_color_detail_then_create_apply_and_undo(self):
        ui = self.ui
        self.provider.labels.add("Label_2")
        self.provider.user_labels["Label_2"]["color"] = {"backgroundColor": "#16a766", "textColor": "#ffffff"}
        self.connect()
        self.assertFalse(self.calls("labels/Label_2"))
        ui.key("Return")
        self.wait_for("threads/f123")
        self.wait_for("labels/Label_2")
        ui.click(370, 79)
        ui.xdo("type", "Planning")
        ui.key("Return", "ctrl+3", "Return")
        create = self.wait_for("/labels", 2)
        self.assertEqual(create[0], "POST")
        self.assertEqual(json.loads(create[3]), {"name": "Planning", "color": {
            "backgroundColor": "#e4d7f5", "textColor": "#41236d"}})
        self.wait_for("messages/a123/modify", 2)
        self.assertEqual(self.provider.labels, {"INBOX", "Label_2", "Label_3"})
        ui.key("ctrl+z")
        self.wait_for("messages/a123/modify", 3)
        self.assertEqual(self.provider.labels, {"INBOX", "Label_2"})
        self.quit()

    def test_contact_index_survives_quit_and_remains_searchable_after_mail_finishes(self):
        ui = self.ui
        response = self.provider.response
        requests = []
        resume = False

        def person(name, email):
            return {"names": [{"displayName": name}], "emailAddresses": [{"value": email}]}

        def contacts(kind, method, parsed, query, body, token, etag):
            if parsed.path == "/v1/people/me/connections":
                self.assertEqual(query["pageSize"], "1000")
                self.assertIn("totalItems", query["fields"])
                page = query.get("pageToken")
                requests.append(page)
                if page is None:
                    return 200, {"connections": [person(f"Contact {i}", f"person{i}@example.test")
                                                for i in range(1000)],
                                 "nextPageToken": "directory+cursor=", "totalItems": 1001}
                self.assertEqual(page, "directory+cursor=")
                if not resume:
                    return 503, {}
                return 200, {"connections": [person("Orion Lake", "newperson@example.test")],
                             "totalItems": 1001}
            if parsed.path == "/v1/otherContacts":
                return 200, {"otherContacts": [person("Aster Moon", "moon@example.test")], "totalSize": 1}
            return response(kind, method, parsed, query, body, token, etag)

        self.provider.response = contacts
        self.connect()
        self.until(lambda: len(requests) >= 2, "Expected contacts to paginate alongside the mail index")
        files = lambda: sorted(self.home.glob("contacts-*.bm"))
        self.until(lambda: len(files()) == 2, "Both sources should have one checkpoint")
        self.quit()
        for file in files():
            data = file.read_bytes()
            self.assertEqual(file.stat().st_mode & 0o777, 0o600)
            for private in (b"directory+cursor", b"Contact 999", b"moon@example", b"person999@"):
                self.assertNotIn(private, data)
        resume = True
        ui.launch(**self.launch)
        self.until(lambda: len(files()) == 3, "Expected the interrupted page to resume")
        self.assertEqual(requests.count(None), 1)
        self.assertEqual(len(self.calls("/v1/otherContacts")), 1)
        self.quit()
        before = list(requests)
        ui.launch(**self.launch)
        self.wait_for("/events", 3)
        ui.key("ctrl+n")
        ui.xdo("type", "orion")
        ui.key("Down", "Return", "shift+Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "newperson@example.test")
        ui.xdo("type", "Contact")
        ui.key("Up", "Return", "shift+Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "person999@example.test")
        self.assertEqual(requests, before, "A fresh directory must open without another full download")
        self.assertEqual(len(self.calls("/v1/otherContacts")), 1)

    @unittest.skipUnless(sys.platform == "linux" and shutil.which("xdotool"), "Needs a private Linux desktop")
    def test_interaction_sounds_mute_persists_and_suppresses_navigation(self):
        from sounds import file_speaker, find_library
        if not find_library("asound"):
            self.skipTest("Requires ALSA")
        ui = self.ui
        self.quit()
        raw = file_speaker(ui.env, self.home)
        ui.launch(**self.launch)
        self.connect()
        ui.key("ctrl+comma")
        ui.xdo("mousemove", "--window", ui.wid, 650, 337)
        for _ in range(14):
            ui.xdo("mousedown", 5, "mouseup", 5)
        self.until(raw.exists, "Expected the settings interaction")
        time.sleep(.25)
        raw.unlink()
        switch = self.home / "interaction-sounds"
        ui.click(1000, 507)
        self.until(switch.exists, "Expected device-wide sounds to be muted")
        self.assertEqual(switch.read_bytes(), b"off")
        ui.key("Escape", "ctrl+2", "ctrl+1")
        time.sleep(.2)
        self.assertFalse(raw.exists())
        self.quit()
        ui.launch(**self.launch)
        self.wait_for("/events", 2)
        ui.key("ctrl+comma")
        ui.xdo("mousemove", "--window", ui.wid, 650, 337)
        for _ in range(14):
            ui.xdo("mousedown", 5, "mouseup", 5)
        time.sleep(.2)
        self.assertFalse(raw.exists())
        ui.click(1000, 507)
        self.until(raw.exists, "Expected sound immediately after unmuting")
        self.assertFalse(switch.exists() and switch.read_bytes())

    def test_other_contacts_retry_resumes_the_missing_source_and_makes_addresses_searchable(self):
        ui = self.ui
        response = self.provider.response
        requests = []
        retry = False

        def contacts(kind, method, parsed, query, body, token, etag):
            if parsed.path == "/v1/people/me/connections":
                self.assertIn("totalItems", query["fields"])
                offset = 1000 if query.get("pageToken") else 0
                rows = [{"emailAddresses": [{"value": f"saved{n}@studio.test"}]} if n < 26 else {}
                        for n in range(offset, min(offset + 1000, 1325))]
                return 200, {"connections": rows, "totalItems": 1325,
                             "nextPageToken": "" if offset else "saved-cursor"}
            if parsed.path == "/v1/otherContacts":
                requests.append(query)
                if "totalItems" in query["fields"] or not retry:
                    return 400, {"error": {"status": "INVALID_ARGUMENT"}}
                self.assertIn("totalSize", query["fields"])
                if not query.get("pageToken"):
                    return 200, {"totalSize": 2, "otherContacts": [{"emailAddresses": [
                        {"value": "SAVED0@studio.test"}]}], "nextPageToken": "other+cursor="}
                self.assertEqual(query["pageToken"], "other+cursor=")
                return 200, {"totalSize": 2, "otherContacts": [{"names": [{"displayName": "Orion Lake"}],
                                                               "emailAddresses": [{"value": "orion@studio.test"}]}]}
            return response(kind, method, parsed, query, body, token, etag)

        self.provider.response = contacts
        self.connect()
        files = lambda: list(self.home.glob("contacts-*.bm"))
        self.until(lambda: len(files()) == 2 and requests, "expected 1,325 records and a rejected Other Contacts page")
        self.assertNotIn("totalItems", requests[0]["fields"])
        self.assertIn("totalSize", requests[0]["fields"])
        time.sleep(.25)
        ui.click(106, 600)
        retry = True
        ui.key("Return")
        self.until(lambda: len(files()) == 4, "retry should complete both missing Other Contacts pages")
        self.assertEqual(len(self.calls("/v1/people/me/connections")), 2)
        self.assertEqual(len(requests), 3)
        self.quit()
        ui.launch(**self.launch)
        self.wait_for("/events", 2)
        ui.key("ctrl+n")
        ui.xdo("type", "orion")
        ui.key("Down", "Return", "shift+Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "orion@studio.test")
        self.assertEqual(len(requests), 3)
        self.assertEqual(len(self.calls("/v1/people/me/connections")), 2)

    def test_contact_page_retry_updates_an_open_composer_without_a_keystroke(self):
        ui = self.ui
        response = self.provider.response
        attempts = 0

        def contacts(kind, method, parsed, query, body, token, etag):
            nonlocal attempts
            if parsed.path == "/v1/people/me/connections":
                attempts += 1
                if attempts == 1:
                    return 429, {}
                return 200, {"connections": [{"names": [{"displayName": "Inez Cole"}],
                                                "emailAddresses": [{"value": "hiddenname@example.test"}]}]}
            return response(kind, method, parsed, query, body, token, etag)

        self.provider.response = contacts
        self.connect()
        ui.key("ctrl+n")
        ui.xdo("type", "inez")
        self.until(lambda: attempts >= 2, "Expected automatic retry")
        self.until(lambda: (self.home / "contacts-00000.bm").exists(), "Expected the retried contact to be indexed")
        time.sleep(.16)
        ui.key("Down", "Return", "shift+Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "hiddenname@example.test")

    def test_profile_and_contact_photos_restore_encrypted_and_remove_data_erases_mail(self):
        ui = self.ui
        self.provider.photos = True
        self.connect()
        for scope in ("profile", "email", "openid", "https://www.googleapis.com/auth/contacts.readonly",
                      "https://www.googleapis.com/auth/contacts.other.readonly"):
            self.assertIn(scope, self.provider.auth["scope"].split())
        self.wait_for("/self=s64-c")
        self.wait_for("/contact=s64-c")
        self.wait_for("/v1/otherContacts")
        self.assertEqual(len(self.calls("/v1/people/me/connections")), 2)
        pixels = Pixels(ui)
        self.addCleanup(pixels.close)
        self.until(lambda: pixels.at(34, 676) == 0xED6247, "Expected real account avatar")
        contact = pixels.at(272, 120)
        self.assertAlmostEqual((contact >> 8) & 255, 0xAB, delta=3, msg=hex(contact))
        self.assertAlmostEqual(contact & 255, 0x52, delta=3)
        self.quit()
        index = (self.home / "portraits.bm").read_bytes()
        self.assertNotIn(b"Jamie", index)
        self.assertNotIn(b"Alex Rivera", index)
        self.assertNotIn(ACCOUNT.encode(), index)
        files = list(self.home.glob("portrait-*.bm"))
        self.assertEqual(len(files), 2)
        for file in files:
            self.assertEqual(file.stat().st_mode & 0o777, 0o600)
            self.assertNotIn(bytes.fromhex("4762edff") * 8, file.read_bytes())
        self.provider.photo_offline = True
        ui.launch(**self.launch)
        self.wait_for("/events", 2)
        restored = Pixels(ui)
        self.addCleanup(restored.close)
        self.assertEqual(restored.at(34, 676), 0xED6247)
        self.assertEqual(restored.at(272, 120), contact)
        self.assertEqual(len(self.calls("/self=s64-c")), 1)
        self.assertEqual(len(self.calls("/contact=s64-c")), 1)
        self.sign_out(erase=True)
        self.until(lambda: not list(self.home.glob("portrait*.bm")), "Expected all cached avatars to be removed")
        self.assertFalse(list(self.home.glob("contacts-*.bm")))
        self.until(lambda: not list(self.home.glob("mail-*.bm")), "Expected sign-out to clear the mailbox")
        self.quit()

    def test_reader_actions_share_the_blue_finish_in_both_appearances(self):
        self.connect()
        ui = self.ui
        pixels = Pixels(ui)
        self.addCleanup(pixels.close)
        ui.key("ctrl+comma")
        ui.click(799, 289)  # Blue
        ui.key("Escape", "Return")
        self.wait_for("threads/f123")
        for light in (False, True):
            if light:
                ui.click(1015, 25)
            time.sleep(.2)
            for x in (365, 459, 902):  # Reply, Forward, Open in Gmail
                assert_blue_button(self, pixels, x, 347, 32)

    def test_unsubscribe_button_posts_once_to_the_signed_list_without_credentials(self):
        message, response = self.provider.message, self.provider.response
        path = "/unsubscribe/test-list"

        def newsletter(*args, **kwargs):
            m = message(*args, **kwargs)
            headers = m["payload"]["headers"]
            headers[0]["value"] = "Studio Weekly <letters@studio.example>"
            headers[2]["value"] = "Your weekly newsletter"
            m["snippet"] = "The latest issue of our weekly newsletter."
            for name, value in {
                "List-ID": "Studio Weekly <weekly.studio.example>",
                "List-Unsubscribe": f"<https://studio.example{path}>",
                "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
                "Authentication-Results": "mx.google.com; dkim=pass header.i=@studio.example "
                                          "header.s=post header.b=QbcdefgH; dmarc=pass header.from=studio.example",
                "DKIM-Signature": "v=1; d=studio.example; s=post; "
                                  "h=from:list-unsubscribe:list-unsubscribe-post; b=QbcdefgH12"
            }.items():
                headers.append({"name": name, "value": value})
            return m

        def leave(kind, method, parsed, query, body, token, etag):
            if kind == 4:
                self.assertEqual((method, parsed.geturl()), ("POST", f"https://studio.example{path}"))
                self.assertEqual(body, "List-Unsubscribe=One-Click")
                self.assertFalse(token or etag)
                return 200, {}
            return response(kind, method, parsed, query, body, token, etag)

        ui = self.ui
        self.provider.message, self.provider.response = newsletter, leave
        self.connect()
        ui.click(90, 573)  # Subscriptions
        ui.click(1041, 81)  # Mailing lists
        time.sleep(0.30)
        ui.xdo("mousemove", "--window", ui.wid, 605, 184)  # Reveal Studio Weekly's actions.
        time.sleep(.15)
        ui.click(447, 174)  # Mute Studio Weekly locally.
        time.sleep(.35)  # Two distinct clicks, outside the double-click interval.
        ui.click(447, 174)  # Unmute in place.
        # Clearing selection from the keyboard hides the row action while
        # leaving the pointer over its former position. That hit must now select.
        ui.xdo("mousemove", "--window", ui.wid, 1045, 184)
        ui.key("ctrl+a", "ctrl+a")
        ui.xdo("click", 1)
        ui.click(271, 184)  # Deselect the list.
        ui.click(1045, 184, button=3)
        self.assertFalse(self.calls(path))
        ui.click(1045, 184)
        self.wait_for(path)
        ui.click(1045, 184)
        time.sleep(0.15)
        self.assertEqual(len(self.calls(path)), 1)

    def company_sender(self, *, offline=False):
        message, response = self.provider.message, self.provider.response

        def company_message(*args, **kwargs):
            m = message(*args, **kwargs)
            headers = m["payload"]["headers"]
            headers[0]["value"] = "Example Studio <hello@examplestudio.org>"
            headers.append({"name": "Authentication-Results",
                            "value": "mx.google.com; dmarc=pass header.from=examplestudio.org"})
            return m

        def directory(kind, method, parsed, query, body, token, etag):
            if offline and kind == 17 and parsed.hostname == "gravatar.com":
                return 503, ""
            if kind == 18:
                from io import BytesIO
                from PIL import Image
                self.assertEqual((method, parsed.hostname, parsed.path), ("GET", "a.favicon.im", "/examplestudio.org"))
                self.assertEqual(query, {"larger": "true", "throw-error-on-404": "true"})
                self.assertFalse(token or body or etag)
                data = BytesIO()
                Image.new("RGB", (64, 64), (0xEF, 0x4A, 0x18)).save(data, "PNG")
                return 200, data.getvalue()
            return response(kind, method, parsed, query, body, token, etag)

        self.provider.message, self.provider.response = company_message, directory
        return hashlib.sha256(b"hello@examplestudio.org").hexdigest()

    def test_archived_sender_photo_is_filled_on_relaunch_without_opening_mail(self):
        # The only message is archived. The first run fails to reach the
        # directory, leaving a complete mail index with no thumbnail.
        self.provider.labels = {"UNREAD"}
        message, response = self.provider.message, self.provider.response
        digest = self.company_sender(offline=True)
        self.connect()
        self.wait_for("/avatar/" + digest)
        self.assertFalse(list(self.home.glob("portrait-*.bm")))
        self.quit()
        batches = len(self.calls("/batch"))
        self.provider.message, self.provider.response = message, response
        self.company_sender()
        ui = self.ui
        ui.launch(**self.launch)
        self.wait_for("/avatar/" + digest, 2)
        self.wait_for("/examplestudio.org")
        self.until(lambda: list(self.home.glob("portrait-*.bm")), "Expected the archived sender's logo")
        self.quit()
        ui.launch(**self.launch)
        self.wait_for("/events", 3)
        self.assertEqual(len(self.calls("/v1/otherContacts")), 1)
        ui.click(90, 352)  # Archive
        pixels = Pixels(ui)
        self.addCleanup(pixels.close)
        self.until(lambda: pixels.at(272, 120) == 0xEF4A18, "Expected the saved image in Archive")
        self.assertEqual(len(self.calls("/batch")), batches)
        self.assertEqual(len(self.calls("/avatar/" + digest)), 2)
        self.assertEqual(len(self.calls("/examplestudio.org")), 1)

    def test_default_gravatar_miss_falls_back_to_company_domain_and_respects_opt_out(self):
        ui = self.ui
        digest = self.company_sender()
        self.connect()
        self.wait_for("/avatar/" + digest)
        self.wait_for("/examplestudio.org")
        pixels = Pixels(ui)
        self.addCleanup(pixels.close)
        self.until(lambda: pixels.at(272, 120) == 0xEF4A18, "Expected the directory icon")
        self.assertEqual(len(list(self.home.glob("portrait-*.bm"))), 1)
        ui.key("ctrl+comma")
        ui.click(180, 188)
        ui.click(984, 549)
        self.until(lambda: not list(self.home.glob("portrait-*.bm")), "Removed cached company mark")
        ui.click(984, 484)
        ui.key("Escape")
        self.quit()
        profiles = len(self.calls("/profile"))
        ui.launch(**self.launch)
        self.wait_for("/profile", profiles + 1)
        self.wait_for("/v1/userinfo", 2)
        time.sleep(0.35)
        self.assertEqual(len(self.calls("/examplestudio.org")), 1)
        self.assertEqual(len(self.calls("/avatar/" + digest)), 1)
        self.assertFalse(list(self.home.glob("portrait-*.bm")))

    def test_contact_access_is_optional_and_photo_privacy_changes_remove_the_right_files(self):
        ui = self.ui
        self.provider.photos = True
        self.connect()
        self.wait_for("/contact=s64-c")
        self.wait_for("/self=s64-c")
        portraits = lambda: list(self.home.glob("portrait-*.bm"))
        self.until(lambda: len(portraits()) == 2, "Two personal thumbnails")
        ui.key("ctrl+comma")
        ui.click(180, 188)
        # A hole in the contact page sequence must not strand private files.
        (self.home / "contacts-00018.bm").write_bytes(b"orphaned-fixture")
        ui.click(984, 419)
        self.until(lambda: len(portraits()) == 1, "Only the account photo should remain")
        self.assertFalse(list(self.home.glob("contacts-*.bm")))
        pixels = Pixels(ui)
        self.addCleanup(pixels.close)
        ui.key("Escape")
        self.until(lambda: pixels.at(34, 676) == 0xED6247, "Account photo survives contact opt-out")
        ui.key("ctrl+comma")
        ui.click(180, 188)
        ui.click(984, 288)
        self.until(lambda: not list(self.home.glob("portrait*.bm")), "Clearing the cache should clear photos")
        self.until(lambda: not list(self.home.glob("mail-*.bm")), "Clearing cache should erase local mail")
        self.quit()
        self.assertFalse(list(self.home.glob("portrait*.bm")))

    def test_signed_in_photo_without_address_book_access(self):
        ui = self.ui
        self.provider.photos = True
        ui.click(570, 516)  # Privacy & permissions
        ui.click(753, 367)  # Contact photos
        ui.key("Escape", "Return")
        page = self.home / "sign-in"
        self.until(lambda: page.exists() and page.stat().st_size, "Expected sign-in")
        scope = parse_qs(urlsplit(page.read_text()).query)["scope"][0].split()
        self.assertIn("profile", scope)
        self.assertNotIn("https://www.googleapis.com/auth/gmail.modify", scope)
        self.assertIn("https://mail.google.com/", scope)
        self.assertFalse(any("contacts" in value for value in scope))
        ui.key("Escape")
        self.quit()

    def test_editor_requests_meet_only_after_confirming_guests(self):
        ui = self.ui
        self.connect()
        ui.key("ctrl+2", "n")
        ui.xdo("type", "Editorial meeting")
        ui.click(900, 414)  # Add Google Meet
        ui.click(903, 329)  # Add participants
        ui.xdo("type", "guest@example.test")
        ui.key("ctrl+Return")
        time.sleep(0.2)
        self.assertFalse(self.provider.events)
        ui.click(691, 406)
        self.until(lambda: self.provider.events, "Confirmed event")
        method, _, query, body, _ = next(c for c in self.calls("/events") if c[0] == "POST")
        self.assertEqual(query["conferenceDataVersion"], "1")
        self.assertEqual(query["sendUpdates"], "all")
        data = json.loads(body)
        self.assertEqual(data["attendees"], [{"email": "guest@example.test"}])
        request = data["conferenceData"]["createRequest"]
        self.assertEqual(request["conferenceSolutionKey"]["type"], "hangoutsMeet")
        self.assertEqual(len(request["requestId"]), 43)

    def test_calendar_drag_and_undo_patch_time_only_with_the_current_etag(self):
        ui = self.ui
        response = self.provider.response
        patches = []
        today = dt.datetime.now(dt.timezone.utc)
        minute = max(0, min(900, today.hour * 60 + today.minute - 180)) + 120
        start = today.replace(hour=minute // 60, minute=minute % 60, second=0, microsecond=0)
        event = {"id": "testdrag", "summary": "Team planning", "etag": '"v1"',
                 "start": {"dateTime": start.isoformat()}, "organizer": {"self": True},
                 "end": {"dateTime": (start + dt.timedelta(hours=1)).isoformat()},
                 "attendees": [{"email": "friend@example.test"}]}

        def calendar(kind, method, parsed, query, body, token, etag):
            if parsed.path.endswith("/events/testdrag"):
                patch = json.loads(body)
                assert method == "PATCH" and set(patch) == {"start", "end"}
                assert etag == event["etag"] and query == {"sendUpdates": "none"}
                event.update(patch, etag=f'"v{len(patches)+2}"')
                patches.append(patch)
                return 200, event
            if parsed.path.endswith("/events") and method == "GET":
                return 200, {"items": [event]}
            return response(kind, method, parsed, query, body, token, etag)

        self.provider.response = calendar
        self.connect()
        ui.key("ctrl+2", "d")
        ui.drag(455, 312, 455, 370)
        self.until(lambda: len(patches) == 1, "The drop should save without opening the editor")
        ui.key("ctrl+z")
        self.until(lambda: len(patches) == 2, "Undo should use the version returned by the first patch")
        self.assertEqual(patches[0]["start"]["dateTime"], (start + dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:00"))
        self.assertEqual(patches[1]["start"]["dateTime"], start.strftime("%Y-%m-%dT%H:%M:00"))

    def test_mcp_delivery_requires_composer_send_and_reports_cancellation_and_gmail_ack(self):
        ui = self.ui
        response = self.provider.response
        delivered = []

        def capture(kind, method, parsed, query, body, token, etag):
            if parsed.path == GMAIL + "messages/send":
                self.assertEqual((method, token), ("POST", self.provider.token))
                mime = base64.urlsafe_b64decode(json.loads(body)["raw"] + "===")
                delivered.append(email.message_from_bytes(mime, policy=default))
                return 200, {"id": "out456", "threadId": "thread1"}
            if parsed.path == GMAIL + "messages/out456":
                msg = self.provider.message()
                msg.update(id="out456", threadId="thread1", labelIds=["SENT"])
                return 200, msg
            return response(kind, method, parsed, query, body, token, etag)

        self.provider.response = capture
        self.connect()
        ui.key("ctrl+comma")
        ui.click(172, 268)
        ui.click(1003, 158)
        ui.click(703, 405)
        ui.click(977, 225)
        access = ui.clipboard()

        def request(name, key, **data):
            answer = ui.relay(access, name, {"request_id": key, **data})
            self.assertFalse(answer["isError"], answer)
            return json.loads(answer["content"][0]["text"])["status"]

        mail = {"to": "review@example.test", "subject": "Sketches", "body": "See you on Friday."}
        self.assertEqual(request("mail_send", "cancel-1", **mail), "pending")
        self.assertEqual(request("mail_send", "cancel-1", **mail), "pending")
        self.assertFalse((self.home / "pending.bm").exists())
        ui.click(981, 354)
        ui.click(1064, 181)
        self.assertEqual(request("mail_send_status", "cancel-1"), "reviewing")
        self.assertFalse((self.home / "pending.bm").exists())
        ui.key("ctrl+Return")
        self.assertEqual(request("mail_send_status", "cancel-1"), "queued")
        ui.key("ctrl+z")
        self.assertEqual(request("mail_send", "cancel-1", **mail), "cancelled")
        self.assertFalse(delivered)
        ui.key("Escape")
        ui.click(700, 405)
        self.assertEqual(request("mail_send", "send-2", **mail), "pending")
        ui.key("ctrl+comma")
        ui.click(172, 268)
        ui.click(981, 354)
        ui.click(1064, 181)
        self.assertEqual(request("mail_send_status", "send-2"), "reviewing")
        ui.key("ctrl+a")
        ui.xdo("type", "Reviewed and edited.")
        ui.key("ctrl+Return")
        self.assertEqual(request("mail_send", "send-2", **mail), "queued")
        time.sleep(3)
        self.assertFalse(delivered)
        self.wait_for("messages/out456")
        self.assertEqual(request("mail_send_status", "send-2"), "sent")
        self.assertEqual(request("mail_send", "send-2", **mail), "sent")
        self.assertEqual(len(delivered), 1)
        self.assertEqual(str(delivered[0]["To"]), mail["to"])
        self.assertEqual(str(delivered[0]["Subject"]), mail["subject"])
        self.assertIn("Reviewed and edited.", delivered[0].get_body().get_content())

    def test_private_receipts_compose_send_and_automatic_status(self):
        ui = self.ui
        secret = os.urandom(32)
        key = base64.urlsafe_b64encode(secret).decode().rstrip("=")
        sender = base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip("=")
        host = "bloodmail-receipts.d4deepanshu723.workers.dev"
        sent, images, checks = [], [], []
        response = self.provider.response

        def sign(data):
            return base64.urlsafe_b64encode(hmac.digest(secret, data.encode(), "sha256")).decode().rstrip("=")

        ticket = str(int(time.time()) + 30) + "." + sign("synthetic wait")

        def capture(kind, method, parsed, query, body, token, etag):
            if kind == 10:
                self.assertEqual((method, parsed.hostname, token, etag), ("POST", host, "", ""))
                self.assertFalse(query)
                job = json.loads(body)
                if parsed.path == "/v2/connect":
                    self.assertEqual(set(job), {"nonce"})
                    self.assertRegex(job["nonce"], r"^[A-Za-z0-9_-]{43}$")
                    return 200, {"key": key, "sender": sender, "proof": sign("connect/" + job["nonce"] + "/" + sender)}
                self.assertEqual(parsed.path, "/v2/check")
                self.assertEqual(set(job), {"query", "sender", "mac"})
                self.assertEqual(job["sender"], sender)
                check = job["query"]
                self.assertEqual(job["mac"], sign(check))
                self.assertNotIn(key, body)
                self.assertNotIn("@", body)
                parts = check.split("/")
                if len(checks) == 1:
                    self.assertEqual((parts[0], parts[4]), ("watch", ticket))
                else:
                    self.assertEqual((parts[0], len(parts)), ("check", 4))
                self.assertIn(parts[3], images)
                checks.append(time.monotonic())
                # A verified negative result and a transient outage both
                # have to rearm the native timer without user input.
                if len(checks) == 2:
                    return 503, {}
                times = "0" if len(checks) == 1 else str(int(time.time()))
                reply = {"times": times, "proof": sign("result/" + check + "/" + times)}
                if times == "0":
                    reply["ticket"] = ticket
                return 200, reply
            if parsed.path == GMAIL + "messages/send":
                raw = base64.urlsafe_b64decode(json.loads(body)["raw"] + "===")
                mime = email.message_from_bytes(raw, policy=default)
                for name in ("Disposition-Notification-To", "Return-Receipt-To", "X-Confirm-Reading-To"):
                    self.assertIsNone(mime[name])
                self.assertEqual(str(mime["To"]), "rowan@paper.test")
                self.assertTrue(mime["Message-ID"])
                self.assertEqual(mime.get_content_type(), "multipart/alternative")
                self.assertNotIn("https:", mime.get_body(("plain",)).get_content())
                html = mime.get_body(("html",)).get_content()
                self.assertEqual(mime.get_body(("plain",)).get_content().strip(), "Friday?")
                self.assertEqual(html.count("<img "), 1)
                self.assertEqual(html.split('pre-wrap">', 1)[1].split("<img ", 1)[0], "Friday?")
                self.assertTrue(html.endswith('width="1" height="1" alt=""></div></body></html>'))
                self.assertNotIn("Loading images", html)
                self.assertNotIn(key, html)
                image = html.split('<img src="', 1)[1].split('"', 1)[0]
                self.assertTrue(image.startswith("https://" + host + "/o2/"))
                sec, handle, uid, mac, suffix = image.split("/")[-1].split(".")
                self.assertEqual(handle, sender)
                self.assertEqual(mac, sign("open/" + sec + "/" + uid))
                self.assertEqual(suffix, "gif")
                images.append(uid)
                sent.append(mime)
                return 200, {"id": "sent456", "threadId": "sentThread"}
            if parsed.path == GMAIL + "threads/sentThread":
                return 200, {"id": "sentThread", "messages": []}
            if parsed.path == GMAIL + "messages/sent456":
                msg = self.provider.message(True)
                msg.update(id="sent456", threadId="sentThread", labelIds=["SENT"],
                           snippet="Friday?", internalDate=str(int(time.time()) * 1000))
                msg["payload"]["headers"] = [{"name": h, "value": str(sent[0][h])}
                                            for h in ("To", "From", "Subject", "Message-ID")]
                return 200, msg
            return response(kind, method, parsed, query, body, token, etag)

        self.provider.response = capture
        self.connect()
        ui.key("n")
        ui.xdo("type", "rowan@paper.test")
        ui.key("Tab")
        ui.xdo("type", "Design review")
        ui.key("Tab")
        ui.xdo("type", "Friday?")
        self.assertFalse(self.calls("/v2/connect"))
        time.sleep(.24)  # Let the writing surface finish expanding.
        ui.click(558, 551)
        self.wait_for("/v2/connect")
        self.until((self.home / "relay.bm").exists, "Signed connection proof")
        self.assertNotIn(key.encode(), (self.home / "relay.bm").read_bytes())
        ui.key("ctrl+Return", "ctrl+z")
        self.assertEqual(len(sent), 0)
        ui.key("ctrl+Return")
        time.sleep(3)
        self.wait_for("/messages/sent456")
        self.assertEqual(len(sent), 1)
        self.wait_for("/v2/check")  # Still in Inbox. No clicks or refresh.
        self.wait_for("/v2/check", 2)
        self.assertGreaterEqual(checks[1] - checks[0], 1.5)
        ui.click(95, 310)
        ui.click(980, 120)  # Expand the Sent timeline while the retry is pending.
        self.wait_for("/threads/sentThread")
        view = Pixels(ui)
        self.addCleanup(view.close)
        self.wait_for("/v2/check", 3)  # Retries in place with the reader open.
        self.assertGreaterEqual(checks[2] - checks[1], 1.5)
        self.until(lambda: view.at(371, 287) == 0xC3ACEA, "Open icon should appear without a refresh")
        self.quit()
        cache = (self.home / "receipts.bm").read_bytes()
        for value in (b"rowan@paper.test", images[0].encode(), b"sent456", ticket.encode()):
            self.assertNotIn(value, cache)
        ui.launch(**self.launch)
        self.wait_for("/profile", 2)
        ui.click(95, 310)
        time.sleep(.35)
        self.assertEqual(len(self.calls("/v2/check")), 3, "Observed opens should stop polling")
        self.assertEqual(len(self.calls("/v2/connect")), 1, "Relaunch should use the existing key")
        self.assertEqual(len(sent), 1)
        ui.key("ctrl+comma")
        ui.click(180, 188)
        time.sleep(.28)
        view = Pixels(ui)
        self.addCleanup(view.close)
        track = view.at(988, 224)
        self.assertGreater((track >> 16) - (track & 255), 68, "Settings should reflect the composer after relaunch")
        ui.click(982, 224)
        self.until(lambda: not (self.home / "relay.bm").exists(), "Switching off should remove the private key")
        time.sleep(.22)
        self.assertEqual(view.at(988, 224), 0xF9F9F9)
        self.quit()

    def test_tracking_switch_cancel_retry_and_quick_reversal(self):
        ui = self.ui
        response = self.provider.response
        began, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        attempts = []

        def capture(kind, method, parsed, query, body, token, etag):
            if kind != 10:
                return response(kind, method, parsed, query, body, token, etag)
            self.assertEqual((parsed.path, token, etag), ("/v2/connect", "", ""))
            nonce = json.loads(body)["nonce"]
            self.assertNotIn(nonce, attempts)
            attempts.append(nonce)
            if len(attempts) == 1:
                began.set()
                self.assertTrue(release.wait(5))
            elif len(attempts) == 2:
                return 429, {}
            elif len(attempts) == 3:
                return 200, {"proof": "wrong"}
            secret = os.urandom(32)
            sender = base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip("=")
            proof = hmac.digest(secret, f"connect/{nonce}/{sender}".encode(), "sha256")
            return 200, {"sender": sender, "key": base64.urlsafe_b64encode(secret).decode().rstrip("="),
                         "proof": base64.urlsafe_b64encode(proof).decode().rstrip("=")}

        self.provider.response = capture
        self.connect()
        ui.key("ctrl+comma")
        ui.click(180, 188)
        ui.click(982, 224)
        self.assertTrue(began.wait(3))
        ui.click(982, 224)  # cancel an in-flight setup
        ui.click(982, 224)  # re-enable before the transport has drained
        release.set()
        self.wait_for("/v2/connect", 2)
        time.sleep(.25)
        keyfile = self.home / "relay.bm"
        self.assertFalse(keyfile.exists(), "Canceled activation must never save a key")
        ui.click(982, 224)
        self.wait_for("/v2/connect", 3)
        time.sleep(.22)
        self.assertFalse(keyfile.exists(), "Invalid setup proof must leave the switch off")
        ui.click(982, 224)
        self.wait_for("/v2/connect", 4)
        self.until(keyfile.exists, "Retry should connect after temporary errors")
        ui.click(982, 224)
        self.until(lambda: not keyfile.exists(), "Switching off should remove the private key")
        self.quit()
        ui.launch(**self.launch)
        self.wait_for("/profile", 2)
        ui.key("ctrl+comma")
        ui.click(180, 188)
        time.sleep(.22)
        view = Pixels(ui)
        self.addCleanup(view.close)
        self.assertEqual(view.at(988, 224), 0xF9F9F9)
        self.assertEqual(len(attempts), 4, "A disabled account must not reconnect on launch")

    def test_calendar_write_undo_send_and_local_logout(self):
        ui = self.ui
        self.connect()
        ui.key("ctrl+2", "n")
        ui.xdo("type", "Progress review")
        ui.key("ctrl+Return")
        self.wait_for("/events", 3)
        self.assertEqual(self.provider.events[0]["summary"], "Progress review")
        self.assertEqual(self.calls("/events")[1][0], "POST")
        ui.key("ctrl+1", "n")
        ui.xdo("type", "friend@example.test")
        ui.key("Tab")
        ui.xdo("type", "Confidential")
        ui.key("Tab")
        ui.xdo("type", "Review before sending.")
        ui.key("ctrl+Return")
        pending = self.home / "pending.bm"
        self.until(pending.exists, "The undo window should be durable")
        self.assertNotIn(b"Confidential", pending.read_bytes())
        ui.key("ctrl+z", "ctrl+a", "ctrl+c")
        self.assertIn("Review before sending.", ui.clipboard())
        self.assertFalse(pending.exists())
        self.assertFalse(self.calls("/send"))
        self.quit()
        recovery = self.home / "draft.bm"
        self.assertNotIn(b"Review before sending.", recovery.read_bytes())
        ui.launch(**self.launch)
        self.wait_for("/events", 4)
        ui.key("ctrl+a", "ctrl+c")
        self.assertIn("Review before sending.", ui.clipboard())
        ui.key("Escape")
        ui.click(700, 405)
        ui.key("ctrl+comma")
        ui.click(977, 158)
        ui.click(700, 405)
        self.until(lambda: not self.provider.vault, "Expected the test keyring to be cleared")
        view = Pixels(ui)
        self.addCleanup(view.close)
        ui.key("n", "ctrl+2", "Escape")
        self.until(lambda: view.at(448, 461) == 0xFFFFFF, "Sign-out should return home")
        self.assertEqual(view.at(300, 103), view.at(840, 103))
        self.until(lambda: view.at(20, 91) >> 16 > 45, "Welcome artwork returned after sign-out")
        self.quit()
        for filename in ("draft.bm", "session", "mailbox.bm", "preferences.bm", "pending.bm"):
            self.assertFalse((self.home / filename).exists(), filename)

    def file_drag(self, *files, x=814, y=384, mode="drop", handoff=None):
        peer = Path(self.work.name) / "drop-peer"
        if not peer.exists():
            subprocess.run(["clang", "-O2", "-o", peer, ROOT / "tests/drop.c", "-lX11"], check=True)
        args = [peer, self.ui.wid, str(x), str(y), mode,
                *(f.as_uri() if isinstance(f, Path) else f for f in files)]
        with subprocess.Popen(args, env=self.ui.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              text=True) as src:
            if handoff:
                self.assertEqual(src.stdout.readline().strip(), "inside")
                src.stdin.write("\n")
                src.stdin.flush()
                self.assertEqual(src.stdout.readline().strip(), "waiting")
                handoff()
            result, _ = src.communicate("x" if mode == "leave" else "\n", timeout=5)
            self.assertEqual(src.returncode, 0)
        return result.strip().splitlines()[-1]

    def test_drop_on_new_mail_before_typing_preserves_original_files_and_preview(self):
        self.connect()
        ui = self.ui
        first = self.home / "Résumé 10% + #1.txt"
        first.write_text("Snapshot for the editor")
        image = ROOT / "assets/bloodmail.png"
        self.assertEqual(self.file_drag(first), "outside")
        ui.key("n")
        self.assertEqual(self.file_drag(first, mode="text"), "outside")
        self.assertEqual(self.file_drag(first, mode="leave"), "inside")
        self.assertEqual(self.file_drag(first, image, mode="many"), "copied")
        self.until(lambda: len(list(self.home.glob("part-*.bm"))) == 2, "staged file drop")
        first.unlink()
        time.sleep(.24)
        ui.click(320, 520)
        self.assertEqual(self.file_drag(image), "outside")  # Preview covers the draft.
        ui.key("Escape")
        ui.xdo("type", "editor@example.test")
        ui.key("Tab", "Tab")
        ui.xdo("type", "Here are the proofs.")
        time.sleep(.25)
        ui.click(847, 129)  # Expand the single live draft with both staged files.
        ui.key("ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "Here are the proofs.")
        self.assertFalse(self.calls("/drafts") or self.calls("/send"))
        ui.key("ctrl+s")
        self.wait_for("/drafts")
        message = self.provider.uploads[0][1]
        self.assertEqual(message.get_body().get_content(), "Here are the proofs.")
        a, b = message.iter_attachments()
        self.assertEqual(a.get_filename(), first.name)
        self.assertEqual(a.get_payload(decode=True), b"Snapshot for the editor")
        self.assertEqual(b.get_payload(decode=True), image.read_bytes())
        self.assertNotIn(str(self.home), message.as_string())
        self.assertFalse(self.calls("/send"))

    def test_drop_on_reply_ignores_the_reference_and_rolls_back_invalid_batches(self):
        self.connect()
        ui = self.ui
        proof = self.home / "kept.txt"
        proof.write_text("Only this file")
        ui.key("Return", "r")
        ui.xdo("type", "Please review.")
        ui.key("ctrl+shift+Return")
        time.sleep(.25)
        self.assertEqual(self.file_drag(proof, x=450), "outside")
        self.assertEqual(self.file_drag(proof, x=890), "copied")
        self.until(lambda: len(list(self.home.glob("part-*.bm"))) == 1, "reply file")
        for bad in ("file://other-host/private", "https://example.test/remote", "file:///tmp/%00bad"):
            self.assertEqual(self.file_drag(proof, bad), "rejected")
        self.assertEqual(self.file_drag(*([proof] * 9)), "rejected")
        self.assertEqual(self.file_drag(proof, self.home), "copied")  # Directory fails staging.
        large = self.home / "total.bin"
        with large.open("wb") as file:
            file.truncate(25 * 1024 * 1024)
        self.assertEqual(self.file_drag(large), "copied")
        ui.key("ctrl+s")
        self.wait_for("/drafts")
        message = self.provider.uploads[0][1]
        self.assertTrue(message["Subject"].startswith("Re:"))
        self.assertIn("Please review.", message.get_body().get_content())
        part, = message.iter_attachments()
        self.assertEqual(part.get_payload(decode=True), proof.read_bytes())
        self.assertFalse(self.calls("/send"))

    def test_drop_on_forward_rejects_late_delivery_from_another_editor(self):
        self.connect()
        ui = self.ui
        proof = self.home / "forward.txt"
        proof.write_text("Proof attached")
        ui.key("n")
        self.assertEqual(self.file_drag(proof, mode="hold", handoff=lambda: ui.key("ctrl+n")), "rejected")
        self.assertFalse(list(self.home.glob("part-*.bm")))
        ui.key("ctrl+1", "f")
        ui.xdo("type", "friend@example.test")
        self.assertEqual(self.file_drag(proof), "copied")
        self.until(lambda: len(list(self.home.glob("part-*.bm"))) == 1, "forwarded file")
        ui.key("ctrl+s")
        self.wait_for("/drafts")
        message = self.provider.uploads[0][1]
        self.assertTrue(message["Subject"].startswith("Fwd:"))
        self.assertIn("Forwarded message", message.get_body().get_content())
        part, = message.iter_attachments()
        self.assertEqual(part.get_payload(decode=True), proof.read_bytes())
        self.assertFalse(self.calls("/send"))

    def choose_attachment(self, data):
        picker = Path(self.work.name) / "zenity"
        picker.write_text('#!/bin/sh\nprintf "%s" "$BLOODMAIL_HOME/proof.bin"\n')
        picker.chmod(0o700)
        selected = self.home / "proof.bin"
        selected.write_bytes(data)
        time.sleep(.24)
        self.ui.click(447, 551)  # Add files, next to the split send control.
        return selected

    def save_attachment(self):
        picker = Path(self.work.name) / "zenity"
        picker.write_text('#!/bin/sh\nprintf "%s" "$BLOODMAIL_HOME/download.bin"\n')
        picker.chmod(0o700)
        destination = self.home / "download.bin"
        destination.write_bytes(b"previous contents")
        self.ui.click(425, 290)  # First attachment chip, below the category and sender.
        self.until(lambda: destination.stat().st_size == len(self.provider.download), "Saved attachment")
        self.assertEqual(destination.read_bytes(), self.provider.download)
        self.assertEqual(destination.stat().st_mode & 0o777, 0o600)
        self.assertFalse(list(self.home.glob(".bloodmail-*")))

    def test_linked_navigation_is_local_and_only_the_profile_image_loads(self):
        from io import BytesIO
        from PIL import Image

        ui = self.ui
        view = Pixels(ui)
        self.addCleanup(view.close)
        message = self.provider.message
        respond = self.provider.response
        requests = []
        markup = ('<a href="https://www.linkedin.com/messaging/"><img src="https://media.example.test/icon" '
                  'alt="Messaging icon"></a><a href="https://www.linkedin.com/in/sam/">'
                  '<img src="https://media.example.test/profile" alt="Sam Porter"><b>Sam Porter</b></a>'
                  '<div>Designer</div><div>London</div><img src="https://tracker.example.test/pixel" width="1" height="1">')

        def invitation(full=False, draft=False):
            item = message(full, draft)
            if draft:
                return item
            headers = item["payload"]["headers"]
            headers[0]["value"] = "Sam Porter <invitations@linkedin.com>"
            headers[2]["value"] = "I want to connect"
            headers.append({"name": "Authentication-Results", "value": "mx.google.com; dmarc=pass header.from=linkedin.com"})
            if full:
                item["payload"] = {"mimeType": "text/html", "headers": headers,
                                   "body": {"size": len(markup), "data": encode(markup)}}
            return item

        def picture(kind, method, parsed, query, data, token, etag):
            if kind == 19:
                self.assertFalse(token or data or etag)
                requests.append(parsed.path)
                buf = BytesIO()
                Image.new("RGB", (160, 112), "#D17736").save(buf, "PNG")
                return 200, buf.getvalue()
            return respond(kind, method, parsed, query, data, token, etag)

        self.provider.message = invitation
        self.provider.response = picture
        self.connect()
        ui.key("Return")
        self.wait_for("threads/f123")
        # With default remote images and open Highlights, only the portrait
        # should reach the image transport. Navigation and pixels stay local.
        self.until(lambda: view.at(375, 435) == 0xD17736, "Allowed profile picture")
        self.assertNotEqual(view.at(356, 415), 0xD17736, "Portrait corners should be transparent")
        self.assertEqual(requests, ["/profile"])
        self.quit()

    def test_receipt_recolors_neutral_panels_in_place_and_preserves_sender_swatches(self):
        source = self.provider.message
        html = ("""<html><body bgcolor="#ffffff" style="color:#171717; margin:0;padding:16px"><div style="background:white; border:1px solid #dddddd;border-radius:20px;max-width:640px;margin:auto;padding:20px">
                <table style="width:100%"><tr><td style="font-size:18px;font-weight:bold">Dodo Payments</td><td align="right" style="color:#565656">Lens</td></tr></table>
                <h1 style="font-size:21px;margin:26px 0 16px 0">Cha-ching! A payment came in</h1>
                <p>Someone paid USD 0.</p>
                <div style="background:#f9f9f9;padding:5px;border-radius:18px;border:1px solid #e6e6e6">
                <div style="background:#fff;border-radius:16px;padding:17px">
                <table width="100%" cellpadding="2"><tr><td style="color:#121212;font-size:23px;font-weight:bold">$0.00</td>
                <td style="color:#087d38;background-color:#eaf7ed;border:1px solid #b8e4c2;border-radius:7px;text-align:right;font-size:13px;font-weight:600;padding:3px 8px">Paid</td></tr></table>
                <p style="color:#555; font-size:14px">Payment from a customer</p>
                <hr><table width="100%" cellpadding="6">
                <tr><td style="color:#555">Date</td><td align="right">29 Dec 2026</td></tr>
                <tr><td style="color:#555">Description</td><td align="right">Studio subscription</td></tr>
                <tr><td style="color:#555">Payment</td><td align="right"><a href="https://example.test/receipt">Open receipt</a></td></tr>
                </table>
                <div style="background:#ffe5ef;color:#892950;padding:12px;border-radius:10px">A pink section from the sender.</div>
                </div></div></div></body></html>""")

        def receipt(full=False, draft=False):
            m = source(full, draft)
            headers = m["payload"]["headers"]
            headers[0]["value"] = "Dodo Payments <noreply@dodopayments.com>"
            headers[2]["value"] = "A payment came in"
            headers.append({"name": "Authentication-Results",
                            "value": "mx.google.com; dmarc=pass header.from=dodopayments.com"})
            m["snippet"] = "New payment"
            if full:
                m["payload"] = {"headers": headers, "mimeType": "text/html",
                                "body": {"size": len(html.encode()), "data": encode(html)}}
            return m

        self.provider.message = receipt
        self.connect()
        ui = self.ui
        view = Pixels(ui)
        self.addCleanup(view.close)
        ui.key("Return")
        self.until(lambda: view.at(784, 490) == 0xEAF7ED, "Expected the original paid badge")
        for paper in (0x1A1A1A, 0xFFFFFF, 0x1A1A1A):
            self.until(lambda: view.at(654, 392) == paper, "Expected the outer panel to follow appearance")
            self.assertEqual(view.at(630, 490), paper)
            self.assertEqual(view.at(784, 490), 0xEAF7ED)
            self.assertEqual(view.at(794, 665), 0xFFE5EF)
            ui.click(1015, 25)

    def test_inline_gmail_photo_and_remote_image_preference(self):
        from io import BytesIO
        from PIL import Image

        def image(rgb):
            buf = BytesIO()
            Image.new("RGB", (360, 92), rgb).save(buf, "PNG")
            return buf.getvalue()

        embedded = image("#D17736")
        external = image("#2266CC")
        body = ('<p>Here are the <strong>new proofs</strong>.</p><img src="cid:test" alt="Proof">'
                '<p>Check the <a href="https://studio.example.test/book">print schedule</a>.</p>'
                '<img width="1" height="1" src="https://tracker.example.test/pixel">'
                '<img src="https://media.example.test/preview" alt="Remote proof"><p>Jamie</p>')
        get_message = self.provider.message
        respond = self.provider.response

        def message(full=False, draft=False):
            msg = get_message(full, draft)
            if full and not draft:
                msg["payload"] = {"mimeType": "multipart/related", "headers": msg["payload"]["headers"],
                    "parts": [{"mimeType": "text/html", "body": {"size": len(body), "data": encode(body)}},
                              {"mimeType": "image/png", "headers": [{"name": "Content-ID", "value": "<test>"}],
                               "body": {"size": len(embedded), "attachmentId": "inline1"}}]}
            return msg

        def reply(kind, method, parsed, query, data, token, etag):
            if parsed.path.endswith("/attachments/inline1"):
                assert method == "GET" and kind == 0 and token == self.provider.token
                assert parsed.hostname == "gmail.googleapis.com"
                return 200, {"size": len(embedded), "data": base64.urlsafe_b64encode(embedded).decode()}
            if kind == 19:
                assert parsed.hostname == "media.example.test" and parsed.path == "/preview"
                assert method == "GET" and not token and not data and not etag
                return 200, external
            return respond(kind, method, parsed, query, data, token, etag)

        self.provider.message = message
        self.provider.response = reply
        self.connect()
        ui = self.ui
        view = Pixels(ui)
        self.addCleanup(view.close)
        ui.key("Return")
        self.wait_for("/attachments/inline1")
        self.wait_for("/preview")
        self.until(lambda: view.at(430, 470) == 0x2266CC, "Remote proof loads on open")
        self.assertFalse(self.calls("/pixel"))
        ui.key("Escape", "ctrl+comma")
        ui.click(180, 188)
        ui.click(984, 158)  # Stop automatic loading.
        ui.key("Escape", "Return")
        self.until(lambda: view.at(430, 365) == 0xD17736, "Embedded image should be in the text flow")
        self.assertEqual(len(self.calls("/preview")), 1)
        self.assertFalse(self.calls("/pixel"))
        ui.key("ctrl+a", "ctrl+c")
        self.assertIn("Check the print schedule.", ui.clipboard())
        ui.click(955, 293)
        ui.key("Escape")
        self.assertEqual(len(self.calls("/preview")), 1)
        ui.click(955, 293)
        ui.click(685, 402)
        self.wait_for("/preview", 2)
        self.until(lambda: view.at(430, 470) == 0x2266CC, "Explicitly allowed remote image")
        ui.key("Escape", "Return")
        self.until(lambda: view.at(430, 365) == 0xD17736, "Reopened message")
        self.assertEqual(len(self.calls("/attachments/inline1")), 1)
        self.assertEqual(len(self.calls("/preview")), 2)
        self.assertFalse(self.calls("/pixel"))
        self.assertNotEqual(view.at(430, 470), 0x2266CC)

    def test_attachment_save_retries_after_expiry_without_sending_the_local_path(self):
        self.provider.download = bytes(range(256)) * (25 * 4096)  # 25 MiB, streamed through an expired grant.
        self.provider.expire_download = True
        self.connect()
        self.ui.key("Return")
        self.wait_for("messages/a123/modify")
        self.assertFalse(self.calls("messages/a123"))
        self.assertFalse(self.calls("/attachments/att"))
        self.save_attachment()
        self.assertEqual([x[-1] for x in self.calls("/attachments/att")], [401, 200])
        self.assertEqual(self.provider.refreshes, 2)

    def test_full_size_gmail_upload_uses_a_small_encrypted_draft(self):
        self.connect()
        ui = self.ui
        ui.key("n")
        ui.xdo("type", "reader@example.test")
        ui.key("Tab", "Tab")
        ui.xdo("type", "Attached as requested.")
        proof = self.home / "large.bin"
        with proof.open("wb") as file:
            file.truncate(25 * 1024 * 1024)
            file.seek(-4, 2)
            file.write(b"tail")
        self.assertEqual(self.file_drag(proof), "copied")
        self.until(lambda: any(p.stat().st_size >= proof.stat().st_size for p in self.home.glob("part-*.bm")),
                   "encrypted full-size file")
        ui.key("ctrl+s")
        self.wait_for("/drafts")
        message = self.provider.uploads[0][1]
        part, = message.iter_attachments()
        self.assertEqual(part.get_payload(decode=True), proof.read_bytes())
        self.assertFalse(self.calls("/send"))

    def test_session_only_attachment_upload_uses_the_snapshot_without_persistent_files(self):
        self.provider.locked = True
        self.connect()
        ui = self.ui
        ui.key("n")
        ui.xdo("type", "reader@example.test")
        ui.key("Tab", "Tab")
        ui.xdo("type", "Session proofs")
        data = bytes(range(256)) * 8194
        selected = self.choose_attachment(data)
        selected.write_bytes(b"edited later")
        ui.key("ctrl+Return", "ctrl+z", "ctrl+s")
        self.wait_for("/drafts")
        self.wait_for("messages/d123")
        part, = self.provider.uploads[0][1].iter_attachments()
        self.assertEqual(part.get_payload(decode=True), data)
        self.assertFalse(self.provider.vault)
        self.assertFalse(self.calls("/send"))
        self.assertFalse(list(self.home.glob("*.bm")))
        self.assertFalse((self.home / "session").exists())

    def test_encrypted_attachment_survives_restart_undo_and_streams_original_bytes(self):
        self.connect()
        ui = self.ui
        ui.key("n")
        ui.xdo("type", "editor@example.test")
        ui.key("Tab", "Tab")
        ui.xdo("type", "Here are the proofs.")
        data = bytes(range(256)) * 3072 + b"finish!"
        selected = self.choose_attachment(data)
        self.until(lambda: len(list(self.home.glob("part-*.bm"))) == 1, "encrypted attachment")
        part = next(self.home.glob("part-*.bm"))
        self.assertEqual(part.stat().st_mode & 0o777, 0o600)
        self.assertNotIn(data[:128], part.read_bytes())
        selected.write_bytes(b"edited later")
        self.quit()
        self.assertLess((self.home / "draft.bm").stat().st_size, 4096)
        ui.launch(**self.launch)
        self.wait_for("/events", 2)
        ui.key("ctrl+Return")
        pending = self.home / "pending.bm"
        self.until(pending.exists, "durable outbox")
        self.assertLess(pending.stat().st_size, 4096)
        self.assertTrue(part.exists())
        ui.key("ctrl+z")
        self.until(lambda: not pending.exists(), "undo")
        ui.key("ctrl+s")
        self.wait_for("/drafts")
        self.wait_for("messages/d123")
        mime = self.provider.uploads[0][1]
        self.assertEqual(mime.get_body().get_content(), "Here are the proofs.")
        file, = mime.iter_attachments()
        self.assertEqual(file.get_filename(), "proof.bin")
        self.assertEqual(file.get_payload(decode=True), data)
        self.assertNotIn(part.stem[5:], self.calls("/drafts")[0][3])
        self.assertFalse(part.exists())
        self.assertFalse(self.calls("/send"))

    def test_bulk_archive_undo_and_rejected_write(self):
        ui = self.ui
        self.connect()
        ui.key("ctrl+a", "e")
        self.wait_for("/messages/batchModify")
        self.assertNotIn("INBOX", self.provider.labels)
        ui.key("ctrl+z")
        self.wait_for("/messages/batchModify", 2)
        self.assertIn("INBOX", self.provider.labels)
        self.provider.reject_bulk = True
        ui.key("x", "u")
        self.wait_for("/messages/batchModify", 3)
        self.assertIn("UNREAD", self.provider.labels)
        # Reopening must still submit a mark-read request for the rejected item.
        ui.key("Return")
        self.wait_for("/messages/a123/modify")
        self.assertNotIn("UNREAD", self.provider.labels)
        self.quit()

    def test_multiple_background_drafts_recover_after_quit_from_calendar(self):
        ui = self.ui
        self.connect()
        for i in [1, 2]:
            ui.key("ctrl+n")
            ui.xdo("type", f"person{i}@example.test")
            ui.key("Tab")
            ui.xdo("type", f"Draft number {i}")
            ui.key("Tab")
            ui.xdo("type", f"Unsent private content {i}")
        ui.key("ctrl+2")
        self.quit()
        recovery = (self.home / "draft.bm").read_bytes()
        self.assertNotIn(b"Unsent private content", recovery)
        self.assertNotIn(b"person1@", recovery)
        ui.launch(**self.launch)
        self.wait_for("/events", 2)
        ui.key("ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "Unsent private content 1")
        ui.key("ctrl+Tab", "ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "Unsent private content 2")
        ui.key("Escape")
        ui.click(700, 405)
        self.quit()
        ui.launch(**self.launch)
        self.wait_for("/events", 3)
        ui.key("ctrl+a", "ctrl+c")
        self.assertEqual(ui.clipboard(), "Unsent private content 1")
        self.assertFalse(self.calls("/send"))
        self.assertFalse(self.calls("/drafts"))
        self.quit()

    def test_callback_must_match_the_active_window(self):
        self.connect(wrong_state=True)
        time.sleep(0.2)
        self.assertFalse(self.provider.calls)
        self.assertFalse(self.provider.vault)
        self.quit()
        self.assertFalse((self.home / "session").exists())


if __name__ == "__main__":
    unittest.main()
