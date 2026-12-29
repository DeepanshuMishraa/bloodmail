"""Run the production release HTTP transport against an isolated TLS fixture."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import ssl
import subprocess as sp
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ReleaseHTTPTests(unittest.TestCase):
    def test_https_redirects_streaming_and_no_credentials(self):
        requests = []
        prefix = "/repo/releases/"

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                requests.append((self.path, self.headers))
                body = b"html"
                route = self.path.removeprefix(prefix)
                if route in ("start", "loop", "outside"):
                    self.send_response(302)
                    destination = {"start": prefix + "asset", "loop": prefix + "loop",
                                   "outside": "/other-repo/asset"}[route]
                    self.send_header("Location", destination)
                    self.send_header("Set-Cookie", "fixture=discard")
                elif route == "asset":
                    self.send_response(200)
                    body = bytes(range(256)) * 257
                else:
                    self.send_response(404)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        with tempfile.TemporaryDirectory() as work, ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            temp = Path(work)
            key, cert = temp / "server.key", temp / "server.pem"
            sp.run(["openssl", "req", "-newkey", "rsa:2048", "-nodes", "-x509", "-days", "1",
                    "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
                    "-keyout", key, "-out", cert], check=True, stderr=sp.DEVNULL)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert, key)
            server.socket = context.wrap_socket(server.socket, server_side=True)
            test_url = f"https://localhost:{server.server_port}{prefix}"
            # Substitute only the test repository root and CA file in a
            # temporary build. The shipped code has no host or cert override.
            root = (ROOT / "native/release.h").read_text()
            root = root.replace("https://github.com/DeepanshuMishraa/bloodmail/releases/", test_url)
            (temp / "release.h").write_text(root)
            transport = (ROOT / "native/release_http.h").read_text()
            transport = transport.replace("SET_RELEASE(CURLOPT_NOSIGNAL,1L);",
                                          f'SET_RELEASE(CURLOPT_NOSIGNAL,1L); SET_RELEASE(CURLOPT_CAINFO, "{cert}");')
            (temp / "release_http.h").write_text(transport)
            (temp / "https.c").write_bytes((ROOT / "native/https.c").read_bytes())
            (temp / "check.c").write_text("""
#include "https.c"
#include <assert.h>

static bool receive(void *context, Bytes bytes, size_t count) {
    size_t *at=context;
    for (size_t i=0; i<count; ++i) if (bytes[i]!=(uint8_t)(*at+i)) return false;
    *at+=count;
    return true;
}
int main(void) {
    atomic_bool stop=false;
    size_t n=0;
    assert(bm_release_get(BM_RELEASE_ROOT "start",&stop,receive,&n)==200 && n==257*256);
    n=0;
    assert(bm_release_get(BM_RELEASE_ROOT "missing",&stop,receive,&n)==404 && !n);
    assert(bm_release_get(BM_RELEASE_ROOT "outside",&stop,receive,&n)==-1 && !n);
    assert(bm_release_get(BM_RELEASE_ROOT "loop",&stop,receive,&n)==-1 && !n);
    atomic_store(&stop,true);
    assert(bm_release_get(BM_RELEASE_ROOT "start",&stop,receive,&n)==-1 && !n);
    return 0;
}
""")
            sp.run(["clang", "-O1", "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections", "-std=c23",
                    "-D_GNU_SOURCE", "-I", ROOT / "native", "check.c", "-pthread", "-ldl", "-o", "check"],
                   cwd=temp, check=True)
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                sp.run([temp / "check"], timeout=10, cwd=temp, env=dict(os.environ, NO_PROXY="*", no_proxy="*"),
                       check=True)
            finally:
                server.shutdown()
                thread.join(timeout=3)
            self.assertEqual([url for url, _ in requests],
                             [prefix + path for path in ["start", "asset", "missing", "outside", *(["loop"] * 5)]])
            for _, headers in requests:
                self.assertEqual(headers["User-Agent"], "Bloodmail Updater")
                for name in ("Authorization", "Cookie", "Referer"):
                    self.assertNotIn(name, headers)


if __name__ == "__main__":
    unittest.main()
