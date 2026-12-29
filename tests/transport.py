"""Exercise the actual native transport. No login, third-party POST, or mailbox access."""
import base64
import hashlib
import ctypes as c
import os
from pathlib import Path
import socket
import ssl
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class Native(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        path = Path(cls.tmp.name, "io.so")
        subprocess.run(["clang", "-shared", "-fPIC", "-std=c23", "-D_GNU_SOURCE",
                        "-pthread", "-o", str(path), "native/network.c", "native/https.c", "native/photo.c", "-Inative", "tests/stream.c",
                        "native/system.c", "native/agents.c", "native/private.c", "native/attachments.c", "native/download.c", "-lsodium", "-ldl"], check=True, cwd=ROOT)
        cls.io = c.CDLL(str(path))
        cls.io.bm_submit.argtypes = [c.c_int] + [c.c_char_p, c.c_size_t] * 5
        cls.io.bm_collect.argtypes = [c.c_void_p, c.c_size_t]
        cls.io.bm_collect.restype = c.c_size_t
        cls.io.bm_size.restype = c.c_size_t

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_bulk_connection_rejects_another_endpoint_writes_bad_ranges_and_header_injection(self):
        target = b"imaps://imap.gmail.com:993"
        session = b"x" * 43
        for verb, body in [(b"STORE", b"1 +FLAGS (\\Seen)"), (b"FETCH", b"1:501"),
                           (b"FETCH", b"0:200"), (b"FETCH", b"20:1"), (b"FETCH", b"1:*"),
                           (b"FETCH", b"1:2:3"), (b"FETCH", b"1:11\r\nLOGOUT"),
                           (b"EXAMINE", b"folder\n"), (b"EXAMINE", b"\x00")]:
            self.assertEqual(self.submit(11, verb, target, body, b"", session), 0)
        self.assertEqual(self.submit(11, b"LIST", b"imaps://example.com:993", b"", b"YWJj", session), 0)
        self.assertEqual(self.submit(11, b"LIST", target, b"", b"YWJj\r\n", session), 0)
        self.assertEqual(self.submit(11, b"LIST", target, b"", b"YWJj", b""), 0)
        self.assertEqual(self.submit(11, b"IDLE", target, b"folder", b"YWJj", session), 0)
        self.assertEqual(self.submit(11, b"IDLE", target, b"", b"YWJj\r\n", session), 0)
        self.assertEqual(self.submit(11, b"IDLE", target, b"", b"", session), 0)

    def test_tls_bulk_connection_reads_fragmented_literals_without_following_mail_as_commands(self):
        # A private copy points at the fixture. The app has no endpoint or
        # certificate override, including in its development builds.
        with tempfile.TemporaryDirectory() as work, socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            listener.settimeout(6)
            port = listener.getsockname()[1]
            tmp = Path(work)
            key, cert = tmp / "key.pem", tmp / "cert.pem"
            subprocess.run(["openssl", "req", "-newkey", "rsa:2048", "-nodes", "-x509", "-days", "1",
                            "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
                            "-keyout", key, "-out", cert], check=True, stderr=subprocess.PIPE)
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(cert, key)
            (tmp / "https.c").write_bytes((ROOT / "native/https.c").read_bytes())
            code = (ROOT / "native/gmail_imap.h").read_text()
            code = code.replace("https://imap.gmail.com:993/", f"https://localhost:{port}/")
            code = code.replace("IMAP_OPT(CURLOPT_PROXY", f'IMAP_OPT(CURLOPT_CAINFO, "{cert}");\n    IMAP_OPT(CURLOPT_PROXY')
            (tmp / "gmail_imap.h").write_text(code)
            subprocess.run(["clang", "-shared", "-fPIC", "-std=c23", "-D_GNU_SOURCE", "-pthread",
                            "-o", str(tmp / "tls.so"), "native/network.c", tmp / "https.c", "native/photo.c",
                            "-Inative", "native/system.c", "native/agents.c", "native/private.c",
                            "native/attachments.c", "native/download.c", "-lsodium", "-ldl"], check=True, cwd=ROOT)
            lib = c.CDLL(str(tmp / "tls.so"))
            lib.bm_submit.argtypes = self.io.bm_submit.argtypes
            lib.bm_imap_collect.argtypes = self.io.bm_collect.argtypes
            lib.bm_imap_collect.restype = lib.bm_imap_size.restype = c.c_size_t
            session = b"h" * 43
            target = b"imaps://imap.gmail.com:993"
            auth = base64.b64encode(b"user=fixture@example.test\x01auth=Bearer example\x01\x01")
            listing = b'* LIST (\\All) "/" "Mail"\r\n'
            snapshot = b'* 500 EXISTS\r\n* OK [UIDVALIDITY 12] Ready\r\n'
            header = b"Subject: attachment\r\nB4 OK fake\r\n" + b" X" * 12800 + b"\r\n\r\n"
            item = b"* 4 FETCH (BODY[HEADER.FIELDS (SUBJECT)] {%d}\r\n" % len(header) + header + b")\r\n"

            def submit(verb, data=b"", token=b"", owner=session):
                args = (verb, target, data, token, owner)
                self.assertEqual(lib.bm_submit(11, *(x for s in args for x in (s, len(s)))), 1)

            def collect():
                deadline = time.monotonic() + 6
                while not lib.bm_imap_status() and time.monotonic() < deadline:
                    time.sleep(0.002)
                status = lib.bm_imap_status()
                self.assertNotEqual(status, 0)
                data = c.create_string_buffer(lib.bm_imap_size() + 1)
                count = lib.bm_imap_collect(data, len(data))
                return status, data.raw[:count]

            def serve():
                with listener.accept()[0] as raw:
                    raw.settimeout(5)
                    with tls.wrap_socket(raw, server_side=True) as conn, conn.makefile("rb") as lines:
                        conn.sendall(b"* OK fixture\r\n")
                        self.assertEqual(lines.readline(), b"B1 AUTHENTICATE XOAUTH2 " + auth + b"\r\n")
                        conn.sendall(b"B1 OK ready\r\n")
                        self.assertEqual(lines.readline(), b'B2 LIST "" "*"\r\n')
                        conn.sendall(listing + b"B2 OK listed\r\n")
                        self.assertEqual(lines.readline(), b'B3 EXAMINE "A\\\"B\\\\C"\r\n')
                        conn.sendall(snapshot + b"B3 OK [READ-ONLY] ready\r\n")
                        command = lines.readline()
                        self.assertTrue(command.startswith(b"B4 FETCH 1:500 (X-GM-MSGID "))
                        self.assertIn(b"BODY.PEEK[HEADER.FIELDS (", command)
                        for part in (item[:22], item[22:44], item[44:48], item[48:139], item[139:], b"B4 OK done\r\n"):
                            conn.sendall(part)
                        self.assertEqual(lines.readline(), command)
                        conn.sendall(item[:500])  # interrupt a literal before its closing tag

            with ThreadPoolExecutor(max_workers=1) as pool:
                server = pool.submit(serve)
                submit(b"LIST", token=auth)
                self.assertEqual(collect(), (200, listing))
                submit(b"EXAMINE", b'A"B\\C')
                self.assertEqual(collect(), (200, snapshot))
                submit(b"FETCH", b"1:500")
                self.assertEqual(collect(), (200, item))
                submit(b"FETCH", b"1:500")
                self.assertEqual(collect(), (-1, b""))
                server.result()
                submit(b"FETCH", b"1:500")
                self.assertEqual(collect(), (-1, b""))

                def wait_hint():
                    deadline = time.monotonic() + 2
                    while not lib.bm_imap_hint():
                        self.assertLess(time.monotonic(), deadline, "Expected an Inbox hint")
                        time.sleep(.002)
                    self.assertEqual(lib.bm_imap_hint(), 0)
                    self.assertEqual(lib.bm_imap_status(), 0)
                    self.assertEqual(lib.bm_imap_size(), 0)

                for supported in (False, True):
                    submit(b"IDLE", token=auth)
                    with listener.accept()[0] as raw:
                        raw.settimeout(4)
                        with tls.wrap_socket(raw, server_side=True) as conn, conn.makefile("rb") as lines:
                            conn.sendall(b"* OK fixture\r\n")
                            self.assertEqual(lines.readline(), b"B1 AUTHENTICATE XOAUTH2 " + auth + b"\r\n")
                            conn.sendall(b"B1 OK ready\r\n")
                            self.assertEqual(lines.readline(), b"B5 CAPABILITY\r\n")
                            feature = b"IDLE" if supported else b"NO-IDLE"
                            conn.sendall(b"* CAPABILITY IMAP4rev1 " + feature + b"\r\nB5 OK ready\r\n")
                            if not supported:
                                self.assertEqual(collect(), (400, b""))
                                self.assertEqual(lib.bm_imap_hint(), 0)
                                continue
                            self.assertEqual(lines.readline(), b"B6 EXAMINE INBOX\r\n")
                            conn.sendall(snapshot + b"B6 OK [READ-ONLY] ready\r\n")
                            self.assertEqual(lines.readline(), b"B7 IDLE\r\n")
                            self.assertEqual(lib.bm_imap_hint(), 0)
                            conn.sendall(b"+ idling\r\n")
                            wait_hint()  # initial gap reconciliation
                            conn.sendall(b"* 1 FETCH (BODY[] {12}\r\n* 7 EXISTS\r\n)\r\n* OK Still here\r\n")
                            time.sleep(.08)
                            self.assertEqual(lib.bm_imap_hint(), 0)
                            conn.sendall(b"* 501 EX")
                            conn.sendall(b"ISTS\r\n")
                            wait_hint()
                            conn.sendall(b"* 2 EXPUNGE\r\n")
                            wait_hint()
                            before = time.monotonic()
                            lib.bm_imap_cancel()
                            self.assertEqual(collect(), (-2, b""))
                            self.assertLess(time.monotonic() - before, 1)
                            self.assertEqual(lib.bm_imap_hint(), 0)

                def wrong_certificate():
                    with listener.accept()[0] as raw:
                        raw.settimeout(5)
                        with self.assertRaises((ssl.SSLError, ConnectionError)):
                            tls.wrap_socket(raw, server_side=True).close()

                subprocess.run(["openssl", "req", "-newkey", "rsa:2048", "-nodes", "-x509", "-days", "1",
                                "-subj", "/CN=other.test", "-keyout", tmp / "other.key", "-out", tmp / "other.pem"],
                               check=True, stderr=subprocess.PIPE)
                tls.load_cert_chain(tmp / "other.pem", tmp / "other.key")
                server = pool.submit(wrong_certificate)
                submit(b"LIST", token=auth)
                self.assertEqual(collect(), (-1, b""))
                server.result()

    def test_invite_zone_conversion_without_changing_the_process_zone(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        convert = self.io.bm_zone_time
        convert.argtypes = [c.c_char_p, c.c_size_t, c.c_int64]
        convert.restype = c.c_int64
        before = os.environ.get("TZ")
        for zone in ("America/New_York", "Europe/Amsterdam", "Australia/Lord_Howe", "Asia/Kathmandu", "UTC"):
            for day in ("2027-01-15T12:15", "2027-07-26T14:00", "2027-03-14T02:25", "2027-11-07T01:05"):
                dt = datetime.fromisoformat(day)
                wall = int(dt.replace(tzinfo=ZoneInfo("UTC")).timestamp() / 60)
                expected = int(dt.replace(tzinfo=ZoneInfo(zone), fold=0).timestamp() / 60)
                self.assertEqual(convert(zone.encode(), len(zone), wall), expected, (day, zone))
        for bad in (b"../UTC", b"/etc/localtime", b"Europe/Amsterdam\x00Bad", b"Imaginary/City", b"x"*128):
            self.assertEqual(convert(bad, len(bad), wall), -(1 << 63))
        self.assertEqual(os.environ.get("TZ"), before)

    def test_response_blocks_release_at_arbitrary_receive_and_read_boundaries(self):
        drain = self.io.read_reply
        drain.argtypes = [c.c_char_p, c.c_size_t, c.c_size_t, c.c_size_t, c.c_void_p, c.c_size_t]
        data = bytes(range(256)) * 1629 + b"\x00tail"
        out = c.create_string_buffer(len(data))
        for send, read in [(1, 983), (8192, 1), (4064, 65504), (65536, 65536), (4095, 600000)]:
            with self.subTest(send=send, read=read):
                self.assertEqual(drain(data, len(data), send, read, out, len(data)), 1)
                self.assertEqual(out.raw, data)

    def test_streamed_attachments_are_bounded_authenticated_and_byte_exact(self):
        io = self.io
        io.bm_stage_file.argtypes = [c.c_char_p, c.c_size_t, c.c_char_p, c.c_size_t]
        io.bm_stage_file.restype = c.c_int64
        io.read_fixture.argtypes = [c.c_char_p, c.c_size_t, c.c_size_t, c.c_void_p, c.c_size_t]
        io.read_fixture.restype = c.c_int64
        key = os.urandom(32)
        name = b"Z" * 43
        out = c.create_string_buffer(60000)

        def stream(marker, step=797):
            n = io.read_fixture(marker, len(marker), step, out, len(out))
            return out.raw[:n] if n >= 0 else None

        def reference(n, part=name):
            return b"\x00" + part + b":" + str(n).encode() + b"\x00"

        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, BLOODMAIL_HOME=home):
            src = Path(home, "chosen.bin")
            staged = Path(home, "part-" + name.decode() + ".bm")

            def stage(path=src, part=name):
                return io.bm_stage_file(bytes(path), len(bytes(path)), part, len(part))

            self.assertTrue(io.bm_unlock(key, len(key)))
            self.addCleanup(io.bm_unlock, b"", 0)
            src.write_bytes(b"ok")
            self.assertLess(stage(part=b"/" + name[1:]), 0)
            link = Path(home, "link")
            link.symlink_to(src)
            self.assertLess(stage(link), 0)
            for n in (1, 2, 3, 56, 57, 58, 7295, 7296, 7297, 15001):
                data = os.urandom(n)
                src.write_bytes(data)
                self.assertEqual(stage(), n)
                self.assertLess(stage(), 0, "Never overwrite another attachment")
                self.assertEqual(staged.stat().st_mode & 0o777, 0o600)
                lines = base64.encodebytes(data).replace(b"\n", b"\r\n")
                for step in (1, 71, 997, 65536):
                    self.assertEqual(stream(b"x" + reference(n) + b"y", step), b"x" + lines + b"y")
                self.assertEqual(stream(reference(n) * 2), lines * 2)
                self.assertIsNone(stream(reference(n + 1)))
                sealed = staged.read_bytes()
                for bad in (sealed[:20], sealed[:-1], sealed + b"x",
                            sealed[:-1] + bytes([sealed[-1] ^ 1])):
                    staged.write_bytes(bad)
                    self.assertIsNone(stream(reference(n)))
                staged.write_bytes(sealed)
                self.assertTrue(io.bm_unlock(os.urandom(32), 32))
                self.assertIsNone(stream(reference(n)))
                self.assertTrue(io.bm_unlock(key, len(key)))
                self.assertEqual(io.bm_attachment_remove(name, len(name)), 1)
                self.assertFalse(staged.exists())
            with src.open("wb") as file:
                file.truncate(25 * 1024 * 1024 + 1)
            self.assertLess(stage(), 0)
            self.assertFalse(staged.exists())
            self.assertFalse(self.submit(6, b"POST", b"https://example.com/", reference(1), b"token", b""))

    def test_temporary_file_is_anonymous_reusable_and_can_be_promoted_on_unlock(self):
        io = self.io
        io.bm_stage_temporary.argtypes = [c.c_char_p, c.c_size_t, c.c_char_p, c.c_size_t]
        io.bm_stage_temporary.restype = c.c_int64
        io.read_fixture.argtypes = [c.c_char_p, c.c_size_t, c.c_size_t, c.c_void_p, c.c_size_t]
        io.read_fixture.restype = c.c_int64
        key = os.urandom(32)
        name = b"Y" * 43
        data = os.urandom(22759)
        marker = b"\x00" + name + b":" + str(len(data)).encode() + b"\x00"
        out = c.create_string_buffer(60000)
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, BLOODMAIL_HOME=home):
            file = Path(home, "chosen.bin")
            staged = Path(home, "part-" + name.decode() + ".bm")
            self.assertTrue(io.bm_unlock(key, len(key)))
            self.addCleanup(io.bm_unlock, b"", 0)
            for keep in (False, True):
                file.write_bytes(data)
                self.assertEqual(io.bm_stage_temporary(bytes(file), len(bytes(file)), name, len(name)), len(data))
                file.unlink()
                self.assertEqual(list(Path(home).iterdir()), [])
                for step in (256, 1, 8192):
                    if keep and step == 1:
                        self.assertEqual(io.bm_keep_files(), 1)
                        self.assertTrue(staged.exists())
                        self.assertNotIn(data[:24], staged.read_bytes())
                    n = io.read_fixture(marker, len(marker), step, out, len(out))
                    self.assertGreater(n, 0)
                    self.assertEqual(base64.b64decode(out.raw[:n]), data)
                self.assertEqual(io.bm_retire_file(name, len(name)), 1)
                self.assertLess(io.read_fixture(marker, len(marker), 701, out, len(out)), 0)
                self.assertEqual(list(Path(home).iterdir()), [])

    def test_download_is_atomic_and_respects_headers_failures_and_cancel(self):
        save = self.io.save_fixture
        save.argtypes = [c.c_char_p, c.c_size_t, c.c_char_p, c.c_size_t, c.c_size_t, c.c_int, c.c_int]
        with tempfile.TemporaryDirectory() as home:
            dest = Path(home, "café.bin")

            def write(data, step=171, status=200, cancelled=0):
                return save(bytes(dest), len(bytes(dest)), data, len(data), step, status, cancelled)

            data = bytes(range(256)) * 129 + b"a"
            encoded = base64.urlsafe_b64encode(data)
            size = str(len(data)).encode()
            response = b'{"size":' + size + b',"data":"' + encoded + b'"}'
            reversed_keys = b' { "data": "' + encoded.rstrip(b"=") + b'",\r\n "size": ' + size + b' } '
            for body in (response, reversed_keys):
                for step in (1, 2, 3, 73, 8192, 99999):
                    self.assertEqual(write(body, step), 200)
                    self.assertEqual(dest.read_bytes(), data)
                    self.assertEqual(dest.stat().st_mode & 0o777, 0o600)
            for n in (1, 2, 3, 4, 5, 8190, 8191, 8192, 8193, 16383, 16384, 16385):
                raw = data[:n]
                payload = base64.urlsafe_b64encode(raw)
                for text in (payload, payload.rstrip(b"=")):
                    body = b'{"data":"' + text + b'","size":' + str(n).encode() + b'}'
                    self.assertEqual(write(body, 3071), 200)
                    self.assertEqual(dest.read_bytes(), raw)
            self.assertEqual(write(b'{"data":"","size":0}'), 200)
            self.assertEqual(dest.read_bytes(), b"")
            dest.write_bytes(b"untouched")
            # Malformed complete groups must fall back to the same strict
            # parser as split groups, even after the first output flush.
            for pos, byte in enumerate((b"+", b"/", b"\xff", b" ")):
                at = 12000 + pos
                bad = encoded[:at] + byte + encoded[at+1:]
                for step in (3, 65536):
                    self.assertEqual(write(response.replace(encoded, bad), step), -5)
                    self.assertEqual(dest.read_bytes(), b"untouched")
            for bad in [response[:-10], response[:-1], response + b"x",
                        response.replace(size, b"0", 1), b'{"size":1,"data":"a"}',
                        b'{"size":1,"data":"YQ="}', b'{"size":1,"data":"YQ==="}',
                        b'{"size":1,"data":"YQ==","size":1}', b'{"size":01,"data":"YQ=="}',
                        b'{"size":26214401,"data":"YQ"}', b'{"data":"YQ=="}']:
                self.assertEqual(write(bad), -5)
                self.assertEqual(dest.read_bytes(), b"untouched")
            self.assertEqual(write(b'{"error":"forbidden"}', status=401), 401)
            self.assertEqual(write(response, status=500), 500)
            self.assertLess(write(response, cancelled=1), 0)
            self.assertEqual(dest.read_bytes(), b"untouched")
            self.assertEqual(list(Path(home).iterdir()), [dest])
            self.assertFalse(self.submit(7, b"GET", b"https://example.com/file", bytes(dest), b"token", b""))

    def test_agent_connection_is_private_revocable_and_bounded(self):
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {"BLOODMAIL_HOME": home}):
            io = self.io
            io.bm_agent_call.argtypes = [c.c_char_p, c.c_size_t, c.c_void_p, c.c_size_t]
            io.bm_agent_call.restype = io.bm_agent_take.restype = c.c_size_t
            io.bm_agent_take.argtypes = [c.c_void_p, c.c_size_t]
            io.bm_agent_answer.argtypes = [c.c_char_p, c.c_size_t]
            endpoint = Path(home, "agent.sock")
            out = c.create_string_buffer(1024)
            buf = c.create_string_buffer(1024)
            self.assertEqual(io.bm_agent_call(b"ping", 4, out, len(out)), 0)
            self.assertEqual(io.bm_agent_enable(1), 1)
            self.assertEqual(endpoint.stat().st_mode & 0o777, 0o600)
            self.addCleanup(io.bm_agent_enable, 0)
            with socket.socket(socket.AF_UNIX) as bad:
                bad.connect(str(endpoint))
                bad.sendall((67585).to_bytes(4, os.sys.byteorder))
                bad.settimeout(1)
                self.assertEqual(bad.recv(1), b"")
            with ThreadPoolExecutor(1) as pool:
                for i in range(3):
                    future = pool.submit(io.bm_agent_call, b"ping", 4, out, len(out))
                    deadline = time.monotonic() + 1
                    while not io.bm_agent_take(buf, len(buf)) and time.monotonic() < deadline:
                        time.sleep(0.005)
                    self.assertEqual(buf.value, b"ping")
                    self.assertEqual(io.bm_agent_take(buf, len(buf)), 0)
                    if i < 2:
                        io.bm_agent_answer(b"pong", 4)
                        self.assertEqual(future.result(timeout=1), 4)
                        self.assertEqual(out.value, b"pong")
                    else:
                        io.bm_agent_enable(0)
                        self.assertEqual(future.result(timeout=1), 0)
            self.assertFalse(endpoint.exists())
            self.assertEqual(io.bm_agent_enable(1), 1)
            with socket.socket(socket.AF_UNIX) as stalled:
                stalled.connect(str(endpoint))
                stalled.sendall(b"x")
                start = time.monotonic()
                io.bm_agent_enable(0)
                self.assertLess(time.monotonic() - start, 1)
            self.assertEqual(io.bm_agent_call(b"ping", 4, out, len(out)), 0)
            os.chmod(home, 0o755)
            self.assertEqual(io.bm_agent_enable(1), 0)

    def submit(self, kind, *args):
        return self.io.bm_submit(kind, *(x for s in args for x in (s, len(s))))

    def collect(self):
        deadline = time.monotonic() + 8
        while not self.io.bm_status() and time.monotonic() < deadline:
            time.sleep(0.005)
        code = self.io.bm_status()
        self.assertNotEqual(code, 0)
        data = c.create_string_buffer(self.io.bm_size() + 1)
        n = self.io.bm_collect(data, len(data))
        return code, data.raw[:n]

    def test_photo_decoding_limits_crop_alpha_and_channel_order(self):
        from io import BytesIO
        from PIL import Image
        decode = self.io.bm_decode_photo
        decode.argtypes = [c.c_char_p, c.c_size_t, c.c_bool, c.c_void_p]
        decode.restype = c.c_bool
        output = c.create_string_buffer(64 * 64 * 4)
        for fmt in ["JPEG", "PNG"]:
            buf = BytesIO()
            Image.new("RGB", (95, 63), (201, 60, 12)).save(buf, fmt)
            raw = buf.getvalue()
            self.assertTrue(decode(raw, len(raw), False, output))
            self.assertEqual(output.raw[:4], bytes(4))
            center = 4 * (32 * 64 + 32)
            for value, expected in zip(output.raw[center:center + 4], (12, 60, 201, 255)):
                self.assertAlmostEqual(value, expected, delta=3)
            self.assertFalse(decode(raw, len(raw) // 2, False, output))
            buf = BytesIO()
            Image.new("RGB", (513, 25)).save(buf, fmt)
            self.assertFalse(decode(buf.getvalue(), buf.tell(), False, output))
        buf = BytesIO()
        Image.new("RGBA", (16, 16), (240, 40, 100, 128)).save(buf, "PNG")
        self.assertTrue(decode(buf.getvalue(), buf.tell(), True, output))
        self.assertEqual(output.raw[center:center + 4], bytes((50, 20, 120, 128)))
        self.assertFalse(decode(b"x" * 140000, 140000, False, output))

    def test_reader_images_decode_off_thread_without_credentials_or_browser_content(self):
        from io import BytesIO
        from PIL import Image
        finish = self.io.finish_fixture_image
        finish.argtypes = [c.c_void_p, c.c_size_t]
        finish.restype = c.c_uint64
        pixel = c.create_string_buffer(4)

        def result():
            deadline = time.monotonic() + 4
            while not self.io.bm_media_status() and time.monotonic() < deadline:
                time.sleep(0.002)
            self.assertNotEqual(self.io.bm_media_status(), 0)
            dimensions = finish(pixel, 4)
            self.assertFalse(self.io.bm_media_status())
            return dimensions >> 32, dimensions & 0xFFFFFFFF

        for fmt in ["PNG", "JPEG"]:
            for size in [(800, 360), (2160, 1440), (1, 120)]:
                buf = BytesIO()
                Image.new("RGB", size, (201, 60, 12)).save(buf, fmt)
                self.assertTrue(self.submit(20, b"DECODE", b"", buf.getvalue(), b"", b""))
                w, h = result()
                if size[0] == 1:
                    self.assertEqual((w, h), (0, 0))
                    continue
                self.assertEqual((w, h), (1080, 720) if size[0] > 1080 else size)
                for value, expected in zip(pixel.raw, (12, 60, 201, 255)):
                    self.assertAlmostEqual(value, expected, delta=3)
        url = b"https://mail.example.test/logo.png"
        for path in [b"file:///tmp/logo.png", b"http://mail.example.test/a", b"https://a.test:8080/a",
                     b"https://a.test@127.0.0.1/a", b"https://a.test/a\nSensitive", b"https://localhost/a"]:
            self.assertFalse(self.submit(19, b"GET", path, b"", b"", b""))
        self.assertFalse(self.submit(19, b"GET", url, b"", b"oauth", b""))
        self.assertFalse(self.submit(19, b"POST", url, b"body", b"", b""))
        self.assertFalse(self.submit(20, b"DECODE", url, b"x" * 24, b"", b""))
        self.assertFalse(self.submit(20, b"DECODE", b"", b"x" * 2097153, b"", b""))
        self.assertTrue(self.submit(20, b"DECODE", b"", b"<svg>Never render this</svg>", b"", b""))
        self.assertEqual(result(), (0, 0))

    def test_encrypted_previews_are_local_authenticated_and_bounded(self):
        from io import BytesIO
        from PIL import Image
        io = self.io
        io.finish_fixture_preview.restype = c.c_uint64
        io.bm_stage_file.argtypes = [c.c_char_p, c.c_size_t, c.c_char_p, c.c_size_t]
        io.bm_stage_file.restype = c.c_int64

        def wait():
            until = time.monotonic() + 4
            while not io.bm_preview_status() and time.monotonic() < until:
                time.sleep(0.002)
            self.assertNotEqual(io.bm_preview_status(), 0)

        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, BLOODMAIL_HOME=home):
            self.assertTrue(io.bm_unlock(os.urandom(32), 32))
            self.addCleanup(io.bm_unlock, b"", 0)
            image = BytesIO()
            Image.new("RGB", (1920, 960), (40, 90, 150)).save(image, "PNG")
            name = b"N" * 43
            src = Path(home, "test.png")
            src.write_bytes(image.getvalue())
            size = io.bm_stage_file(bytes(src), len(bytes(src)), name, len(name))
            self.assertEqual(size, len(image.getvalue()))
            src.unlink()
            ref = b"\0" + name + b":" + str(size).encode() + b"\0"
            self.assertFalse(self.submit(21, b"THUMB", b"https://example.test", ref, b"", b""))
            self.assertFalse(self.submit(22, b"VIEW", b"", image.getvalue(), b"auth", b""))
            self.assertFalse(self.submit(21, b"VIEW", b"", b"/tmp/file", b"", b""))
            for method, edge in ((b"THUMB", 128), (b"VIEW", 1080)):
                self.assertTrue(self.submit(21, method, b"", ref, b"", b""))
                wait()
                self.assertEqual(io.finish_fixture_preview(), (edge << 32) | (edge // 2))
            staged = Path(home, "part-" + name.decode() + ".bm")
            staged.write_bytes(staged.read_bytes()[:-1])
            self.assertTrue(self.submit(21, b"THUMB", b"", ref, b"", b""))
            wait()
            self.assertEqual(io.finish_fixture_preview(), 0)
            text = c.create_string_buffer(8192)
            self.assertTrue(self.submit(22, b"TEXT", b"", b"Hi!" * 6000, b"", b""))
            wait()
            self.assertEqual(io.bm_preview_text(text, len(text)), 8192)
            self.assertTrue(text.raw.startswith(b"Hi!Hi!"))

    def test_model_helper_receives_only_stdin_and_cannot_hold_up_mail(self):
        run = self.io.run_model_fixture
        run.argtypes = [c.c_char_p, c.c_char_p, c.c_int, c.c_void_p, c.c_size_t]
        out = c.create_string_buffer(17000)
        data = b"example body \n" * 1000
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
                "BLOODMAIL_MCP_KEY": "private", "GOOGLE_CLIENT_SECRET": "hidden", "OPENAI_API_KEY": "secret"}):
            helper = Path(folder) / "model bridge"
            helper.write_text('#!/bin/sh\n[ -z "$BLOODMAIL_MCP_KEY$GOOGLE_CLIENT_SECRET$OPENAI_API_KEY" ] || exit 3\n'
                              '[ "$#" = 0 ] || exit 2\ncat\n')
            helper.chmod(0o700)
            path = os.fsencode(helper)
            n = run(path, data, 2000, out, len(out))
            self.assertEqual(n, len(data))
            self.assertEqual(out.raw[:n], data)
            self.assertLess(run(b"model bridge", data, 700, out, len(out)), 0)
            helper.write_text('#!/bin/sh\ncat >/dev/null\nexec sleep 15\n')
            start = time.monotonic()
            self.assertLess(run(path, data, 100, out, len(out)), 0)
            self.assertLess(time.monotonic() - start, 2)
            helper.write_text('#!/bin/sh\ncat >/dev/null\nhead -c 140000 /dev/zero\n')
            self.assertLess(run(path, data, 2000, out, len(out)), 0)

    def test_client_registration_only_allows_named_programs_and_nonsecret_arguments(self):
        tag = b"abcdefghijABCDEFGHIJ01"
        for name in (b"./codex", b"/bin/echo", b"codex --help", b"unknown", b"pi\n"):
            self.assertFalse(self.submit(27, b"REGISTER", name, tag, b"", b""))
        self.assertFalse(self.submit(27, b"REGISTER", b"pi", b"~" * 22, b"", b""))
        self.assertFalse(self.submit(27, b"REGISTER", b"pi", tag, b"key", b""))
        self.assertFalse(self.submit(27, b"SH", b"pi", tag, b"", b""))
        clang = shutil.which("clang")
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, HOME=home, PATH=home,
                OPENAI_API_KEY="fixture", BLOODMAIL_MCP_KEY="fixture", BLOODMAIL_CLIENT_SECRET="fixture"):
            fixture = Path(home, "cli")
            subprocess.run([clang, "-o", fixture, ROOT / "tests/client.c"], check=True,
                           env={**os.environ, "PATH": "/usr/bin:/bin"})
            for name in ("claude", "codex", "pi", "grok", "prime-agent"):
                app = Path(home, name)
                app.symlink_to(fixture)
                for verb, cmd in ((b"REGISTER", "add"), (b"REMOVE", "remove")):
                    self.assertTrue(self.submit(27, verb, name.encode(), tag, b"", b""))
                    for _ in range(100):
                        if self.io.bm_registration_status():
                            break
                        time.sleep(.02)
                    self.assertEqual(self.io.bm_registration_status(), 200)
                    output = c.create_string_buffer(4096)
                    self.io.bm_registration_collect(output, len(output))
                    self.assertEqual(output.value, bytes(app))
                    args = Path(home, "registration").read_text().splitlines()
                    expected = [str(app), "mcp", cmd]
                    if name == "claude":
                        expected += ["--scope", "user"]
                        if cmd == "add":
                            expected += ["--transport", "stdio"]
                    expected += ["bloodmail-abcdefgh"]
                    if cmd == "add":
                        expected += ["--", os.readlink("/proc/self/exe"), "--mcp", "--registration=" + tag.decode()]
                    self.assertEqual(args, expected)

    def test_model_requests_stay_on_the_selected_provider_and_never_redirect(self):
        providers = {23: b"https://api.openai.com/v1/responses", 24: b"https://api.anthropic.com/v1/messages",
                     26: b"https://generativelanguage.googleapis.com/v1beta/interactions"}
        for channel, url in providers.items():
            for wrong in (*(v for v in providers.values() if v != url), url + b"?x", url + b"/", url.replace(b"https", b"http"),
                          b"https://gmail.googleapis.com/gmail/v1/users/me/messages"):
                self.assertFalse(self.submit(channel, b"POST", wrong, b"{}", b"example-api-key", b""))
            self.assertFalse(self.submit(channel, b"GET", url, b"{}", b"example-api-key", b""))
            self.assertFalse(self.submit(channel, b"POST", url, b"{}", b"key\r\nX: value", b""))
            self.assertFalse(self.submit(channel, b"POST", url, b"{}", b"", b""))
            self.assertFalse(self.submit(channel, b"POST", url, b"a" * 16385, b"example-api-key", b""))

    def test_photos_never_receive_google_tokens_or_follow_arbitrary_image_origins(self):
        person = b"https://lh3.googleusercontent.com/person=s64-c"
        directory = b"https://openidconnect.googleapis.com/v1/userinfo"
        icon = b"https://a.favicon.im/company.org?larger=true&throw-error-on-404=true"
        for path in (icon.replace(b".im/", b".im.example/"), icon.replace(b"company", b"one/two"),
                     icon.replace(b"company", b"me@company"), icon + b"&redirect=true"):
            self.assertFalse(self.submit(18, b"GET", path, b"", b"", b""))
        for path in (person, b"https://gravatar.com/avatar/abc", b"https://img.logo.dev/host", icon):
            self.assertFalse(self.submit(17, b"GET", path, b"", b"oauth", b""))
            self.assertFalse(self.submit(18, b"GET", path, b"", b"oauth", b""))
            self.assertFalse(self.submit(16, b"GET", path, b"", b"oauth", b""))
        for path in (b"https://example.org/a.png", directory, b"https://lh3.googleusercontent.com.evil/a",
                     b"https://lh3.googleusercontent.com@evil/a", b"file:///tmp/x",
                     b"https://people.googleapis.com/v1/people/me/connections.evil", b"https://lh3.local/a"):
            self.assertFalse(self.submit(17, b"GET", path, b"", b"", b""))
        self.assertFalse(self.submit(16, b"GET", directory, b"", b"", b""))
        self.assertFalse(self.submit(16, b"POST", directory, b"", b"token", b""))
        self.assertFalse(self.submit(17, b"GET", person, b"body", b"", b""))
        self.assertFalse(self.submit(17, b"GET", person, b"", b"", b"etag"))

    def test_push_refuses_other_origins_and_operations_without_using_the_network(self):
        endpoint = b"https://pubsub.googleapis.com/v1/projects/mail/subscriptions/desk"
        for path in [b"https://example.org/", endpoint + b":pull?x", endpoint + b":acknowledge",
                     endpoint.replace(b"/desk", b"/../desk") + b":pull",
                     endpoint.replace(b".com/v1", b".com.attacker.test/v1") + b":pull",
                     endpoint.replace(b"/desk", b"/%2Fdesk") + b":pull"]:
            self.assertFalse(self.submit(8, b"POST", path, b"{}", b"token", b""))
        self.assertFalse(self.submit(9, b"POST", endpoint + b":pull", b"{}", b"token", b""))
        self.assertFalse(self.submit(8, b"GET", endpoint + b":pull", b"{}", b"token", b""))
        self.assertFalse(self.submit(8, b"POST", endpoint + b":pull", b"{}", b"", b""))
        for token in [b"bad\nheader", b"bad\\nheader", b"bad header", b"bad\x00header"]:
            self.assertFalse(self.submit(8, b"POST", endpoint + b":pull", b"{}", token, b""))

    def test_loopback_callback(self):
        port = self.io.bm_listen()
        self.assertGreater(port, 0)
        self.assertTrue(self.submit(5, b"GET", b"", b"", b"", b""))
        with socket.create_connection(("127.0.0.1", port), timeout=1) as client:
            client.sendall(b"GET /?code=example&state=state HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
            with client.makefile("rb") as stream:
                reply = stream.read()
            headers, body = reply.split(b"\r\n\r\n", 1)
            self.assertIn(b"no-store", headers)
            self.assertIn(b"no-referrer", headers)
            self.assertIn(b"default-src 'none'", headers)
            self.assertIn(b"Return to Bloodmail", body)
            self.assertIn(b"data:image/png;base64,", body)
            self.assertNotIn(b"example", reply)
            self.assertNotIn(b"state=state", reply)
            self.assertNotIn(b"https://", body)
            script = body.split(b"<script>")[1].split(b"</script>")[0]
            self.assertIn(b"history.replaceState", script)
            digest = base64.b64encode(hashlib.sha256(script).digest())
            self.assertIn(b"script-src 'sha256-" + digest + b"'", headers)
        self.assertEqual(self.collect(), (200, b"/?code=example&state=state"))
        self.assertEqual(self.io.bm_status(), 0)
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", port), timeout=1)

    def test_cancellation(self):
        self.assertGreater(self.io.bm_listen(), 0)
        self.assertTrue(self.submit(5, b"GET", b"", b"", b"", b""))
        self.io.bm_cancel()
        self.assertEqual(self.collect(), (-2, b""))

    def test_receipt_relay_is_an_independent_credential_free_channel(self):
        path = b"https://receipt.example.test/v1/check"
        for invalid in [b"http://receipt.example.test/v1/check", path + b"?forward=1", path + b"/extra",
                        b"https://bad@receipt.test/v1/check", b"https://receipt.test:443/v1/check",
                        b"https://receipt.test/v2/connect", b"https://receipt.test/v2/check",
                        b"https://bloodmail-receipts.d4deepanshu723.workers.dev/v2/connect?forward=1"]:
            self.assertFalse(self.submit(10, b"POST", invalid, b"{}", b"", b""))
        for values in [(b"GET", b"{}", b"", b""), (b"POST", b"{}", b"token", b""),
                       (b"POST", b"{}", b"", b"etag"), (b"POST", b"." * 2049, b"", b"")]:
            self.assertFalse(self.submit(10, values[0], path, *values[1:]))
        self.assertTrue(self.submit(10, b"POST", b"https://127.0.0.1/v1/check", b"{}", b"", b""))
        limit = time.monotonic() + 3
        while not self.io.bm_receipt_status() and time.monotonic() < limit:
            time.sleep(.005)
        self.assertEqual(self.io.bm_receipt_status(), -1)
        self.assertEqual(self.io.bm_status(), 0)
        self.assertEqual(self.io.bm_receipt_collect(None, 0), 0)

    def test_unsubscribe_refuses_local_socket(self):
        with socket.socket() as test:
            test.bind(("127.0.0.1", 0))
            test.listen(1)
            port = test.getsockname()[1]
            self.assertTrue(self.submit(4, b"POST", f"https://127.0.0.1:{port}/".encode(),
                                        b"List-Unsubscribe=One-Click", b"", b""))
            self.assertEqual(self.collect(), (-1, b""))
            test.settimeout(0.1)
            with self.assertRaises(TimeoutError):
                test.accept()

    def test_fixed_slots_atomic_owner_only(self):
        prev = os.environ.get("BLOODMAIL_HOME")
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["BLOODMAIL_HOME"] = tmp
            try:
                self.assertEqual(self.io.bm_save(-1, b"x", 1), 0)
                for data in [b"{}", b'{"revision": 2}']:
                    self.assertEqual(self.io.bm_save(0, data, len(data)), 1)
                    dest = Path(tmp, "preferences.bm")
                    self.assertEqual(dest.stat().st_mode & 0o777, 0o600)
                    self.assertEqual(dest.read_bytes(), data)
                    self.assertEqual(len(os.listdir(tmp)), 1)
                self.assertEqual(self.io.bm_save(0, b"", 0), 1)
                self.assertFalse(dest.exists())
            finally:
                if prev is None:
                    del os.environ["BLOODMAIL_HOME"]
                else:
                    os.environ["BLOODMAIL_HOME"] = prev

    def test_private_cache_is_authenticated_and_bound_to_account_and_slot(self):
        private = self.io.bm_private_read
        private.argtypes = [c.c_int, c.c_void_p, c.c_size_t]
        private.restype = c.c_int64
        key = os.urandom(32)
        body = b'{"test":"Hi from a synthetic mailbox"}'
        output = c.create_string_buffer(256)
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, BLOODMAIL_HOME=tmp):
            cache = Path(tmp, "mailbox.bm")
            self.assertTrue(self.io.bm_unlock(key, len(key)))
            self.assertTrue(self.io.bm_private_save(2, body, len(body)))
            first = cache.read_bytes()
            self.assertNotIn(body, first)
            self.assertTrue(self.io.bm_private_save(2, body, len(body)))
            self.assertNotEqual(first, cache.read_bytes())
            self.assertEqual(private(2, output, len(output)), len(body))
            self.assertEqual(output.value, body)
            Path(tmp, "draft.bm").write_bytes(first)
            self.assertLess(private(6, output, len(output)), 0)
            self.assertTrue(self.io.bm_private_save(11, body, len(body)))
            Path(tmp, "portrait-0256.bm").write_bytes(Path(tmp, "portrait-0000.bm").read_bytes())
            self.assertLess(private(267, output, len(output)), 0)
            self.assertEqual(private(11, output, len(output)), len(body))
            self.assertEqual(private(1035, output, len(output)), -1)
            for slot, filename in [(2050, "receipts.bm"), (2051, "relay.bm"), (2052, "renewal.bm"), (2053, "indexes.bm")]:
                self.assertTrue(self.io.bm_private_save(slot, body, len(body)))
                self.assertNotIn(body, Path(tmp, filename).read_bytes())
                self.assertEqual(private(slot, output, len(output)), len(body))
                self.assertTrue(self.io.bm_private_save(slot, None, 0))
                self.assertFalse(Path(tmp, filename).exists())
            # Slots differing only above 16 bits must still be bound separately.
            self.assertTrue(self.io.bm_private_save(65536, body, len(body)))
            first_block = Path(tmp, "mail-0000065536.bm")
            self.assertNotIn(body, first_block.read_bytes())
            self.assertEqual(private(65536, output, len(output)), len(body))
            Path(tmp, "mail-0000131072.bm").write_bytes(first_block.read_bytes())
            self.assertLess(private(131072, output, len(output)), 0)
            directory = b"abc123_-" + b"z" * 14
            self.assertFalse(self.io.bm_mailbox(b"../" + b"z" * 19, 22))
            self.assertTrue(self.io.bm_mailbox(directory, len(directory)))
            self.assertTrue(self.io.bm_private_save(65536, body, len(body)))
            self.assertEqual(private(65536, output, len(output)), len(body))
            self.assertTrue(self.io.bm_clear_mail())
            self.assertFalse(list(Path(tmp).glob("index-*/mail-*.bm")))
            self.assertTrue(self.io.bm_mailbox(b"", 0))
            self.assertEqual(private(65536, output, len(output)), len(body))
            unrelated = Path(tmp, "mail-personal.bm")
            unrelated.touch()
            Path(tmp, "mail-0000065537.bm.new.oal25z").touch()
            self.assertTrue(self.io.bm_clear_mail())
            self.assertEqual(list(Path(tmp).glob("mail-*")), [unrelated])
            self.assertEqual(private(2, output, len(output)), len(body))
            self.assertTrue(self.io.bm_unlock(os.urandom(32), 32))
            self.assertLess(private(2, output, len(output)), 0)
            self.assertTrue(self.io.bm_unlock(key, len(key)))
            cache.write_bytes(first[:-1] + bytes([first[-1] ^ 1]))
            self.assertLess(private(2, output, len(output)), 0)
            self.assertTrue(self.io.bm_unlock(b"", 0))
            self.assertFalse(self.io.bm_private_save(2, body, len(body)))
            self.assertFalse(self.io.bm_private_save(4, body, len(body)))


if __name__ == "__main__":
    unittest.main()
