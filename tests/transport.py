"""Exercise the actual native transport. No login, third-party POST, or mailbox access."""
import ctypes as c
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class Native(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        path = Path(cls.tmp.name, "io.so")
        subprocess.run(["clang", "-shared", "-fPIC", "-std=c23", "-D_GNU_SOURCE",
                        "-pthread", "-o", str(path), "native/network.c", "native/https.c",
                        "native/system.c", "native/private.c", "-lsodium", "-ldl"], check=True, cwd=ROOT)
        cls.io = c.CDLL(str(path))
        cls.io.bm_submit.argtypes = [c.c_int] + [c.c_char_p, c.c_size_t] * 5
        cls.io.bm_collect.argtypes = [c.c_void_p, c.c_size_t]
        cls.io.bm_collect.restype = c.c_size_t
        cls.io.bm_size.restype = c.c_size_t

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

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

    def test_loopback_callback(self):
        port = self.io.bm_listen()
        self.assertGreater(port, 0)
        self.assertTrue(self.submit(5, b"GET", b"", b"", b"", b""))
        with socket.create_connection(("127.0.0.1", port), timeout=1) as client:
            client.sendall(b"GET /?code=example&state=state HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
            reply = client.recv(1024)
            self.assertIn(b"no-store", reply)
            self.assertNotIn(b"example", reply)
        self.assertEqual(self.collect(), (200, b"/?code=example&state=state"))
        self.assertEqual(self.io.bm_status(), 0)
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", port), timeout=1)

    def test_cancellation(self):
        self.assertGreater(self.io.bm_listen(), 0)
        self.assertTrue(self.submit(5, b"GET", b"", b"", b"", b""))
        self.io.bm_cancel()
        self.assertEqual(self.collect(), (-2, b""))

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
