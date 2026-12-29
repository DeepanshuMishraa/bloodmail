"""Exercise Secret Service on a disposable bus with an empty temporary home."""
from contextlib import contextmanager, ExitStack
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ("dbus-daemon", "gdbus", "gnome-keyring-daemon")


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


@contextmanager
def isolated_keyring():
    missing = [t for t in TOOLS if not shutil.which(t)]
    if missing:
        raise RuntimeError("Missing disposable test dependencies: " + ", ".join(missing))
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="bm-kr-") as directory, ExitStack() as processes:
        root = Path(directory)
        env = dict(HOME=root / "home", XDG_RUNTIME_DIR=root, XDG_DATA_HOME=root / "data",
                   XDG_CONFIG_HOME=root / "config", XDG_CACHE_HOME=root / "cache",
                   GNOME_KEYRING_CONTROL=root / "keyring")
        for path in env.values():
            path.mkdir(mode=0o700, exist_ok=True)
        env = {k: str(v) for k, v in env.items()}
        proc_env = {k: os.environ[k] for k in ("PATH", "LD_LIBRARY_PATH", "LANG") if k in os.environ}
        proc_env.update(env)
        address = f"unix:path={directory}/bus"
        bus = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address=1",
                                "--address=" + address], stdout=subprocess.PIPE, env=proc_env, text=True)
        processes.callback(stop, bus)
        with bus.stdout:
            actual = bus.stdout.readline().strip()
        if actual.split(",")[0] != address:
            raise RuntimeError("Private D-Bus did not start")
        proc_env["DBUS_SESSION_BUS_ADDRESS"] = env["DBUS_SESSION_BUS_ADDRESS"] = actual
        daemon = subprocess.Popen(["gnome-keyring-daemon", "--foreground", "--unlock", "--components=secrets",
                                   "--control-directory=" + env["GNOME_KEYRING_CONTROL"]],
                                  env=proc_env, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
        processes.callback(stop, daemon)
        with daemon.stdin:
            daemon.stdin.write(os.urandom(24).hex().encode())
        subprocess.run(["gdbus", "wait", "--session", "--timeout=6", "org.freedesktop.secrets"],
                       check=True, env=proc_env, timeout=8)
        if daemon.poll() is not None or not (root / "bus").is_socket():
            raise RuntimeError("Private keyring daemon is unavailable")
        yield env


@unittest.skipUnless(all(shutil.which(x) for x in TOOLS) and Path("/usr/bin/secret-tool").is_file(),
                     "Private GNOME keyring test requires gnome-keyring, D-Bus and libsecret-tools")
class KeyringTests(unittest.TestCase):
    def test_existing_credentials_remain_readable_in_both_directions(self):
        with isolated_keyring() as env, tempfile.TemporaryDirectory() as work:
            exe = Path(work) / "keyring-test"
            subprocess.run(["clang", "-std=c23", "-D_GNU_SOURCE", "-Inative", "-x", "c", "-", "-ldl",
                            "-o", str(exe)], input="""
                #include "vault.c"
                #include <assert.h>
                int main(void) {
                    uint8_t bytes[8192], check[8192];
                    memset(bytes, 'a', sizeof bytes);
                    assert(bm_vault(1, bytes, 5000, NULL, 0) == 1);
                    assert(library_vault(0, NULL, 0, check, sizeof check) == 5000);
                    assert(!memcmp(bytes, check, 5000));
                    memset(bytes, 'b', sizeof bytes);
                    assert(library_vault(1, bytes, sizeof bytes, NULL, 0) == 1);
                    assert(bm_vault(0, NULL, 0, check, 4000) < 0);
                    assert(bm_vault(0, NULL, 0, check, sizeof check) == sizeof bytes);
                    assert(!memcmp(bytes, check, sizeof bytes));
                    assert(bm_vault(4, bytes, 43, NULL, 0) == 1);
                    assert(bm_vault(7, bytes, 731, NULL, 0) == 1);
                    assert(library_vault(6, NULL, 0, check, sizeof check) == 731);
                    assert(bm_vault(2, NULL, 0, NULL, 0) == 1);
                    assert(library_vault(0, NULL, 0, check, sizeof check) == 0);
                    assert(library_vault(3, NULL, 0, check, sizeof check) == 43);
                    assert(bm_vault(3, NULL, 0, check, sizeof check) == 43);
                    assert(bm_vault(6, NULL, 0, check, sizeof check) == 731);
                    assert(library_vault(7, bytes, 821, NULL, 0) == 1);
                    assert(bm_vault(6, NULL, 0, check, sizeof check) == 821);
                    assert(bm_vault(8, NULL, 0, NULL, 0) == 1);
                    assert(library_vault(6, NULL, 0, check, sizeof check) == 0);
                    assert(bm_vault(3, NULL, 0, check, sizeof check) == 43);
                    assert(bm_vault(9, NULL, 0, check, sizeof check) == -1);
                    assert(library_vault(5, NULL, 0, NULL, 0) == 1);
                    assert(library_vault(3, NULL, 0, check, sizeof check) == 0);
                    return 0;
                }
            """, cwd=ROOT, text=True, check=True)
            subprocess.run([exe], check=True, env={**os.environ, **env}, timeout=15)


if __name__ == "__main__":
    unittest.main()
