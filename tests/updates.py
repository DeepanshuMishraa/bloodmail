"""Exercise the actual installer, isolated from the repository signing key and from GitHub.

On Linux, set BLOODMAIL_TEST_WINE to wine64 to additionally exercise the
Windows executable swap, verification and restart with the same cases.
"""
from pathlib import Path
import os
import shutil
import stat
import subprocess as sp
import sys
import tempfile
import time
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import release


def test_key(public):
    private = sp.check_output(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:3072"],
                              stderr=sp.DEVNULL)
    public.write_bytes(sp.check_output(["openssl", "rsa", "-RSAPublicKey_out", "-outform", "DER"],
                                       input=private, stderr=sp.DEVNULL))
    return private


def sample_archive(directory, target, binary, private, public, tag="v0.1.1"):
    archive = directory / release.archive_name(target)
    with zipfile.ZipFile(archive, "w") as z:
        for index, name in enumerate(release.FILES[target]):
            member = zipfile.ZipInfo(release.inside(target, name))
            member.create_system = 3
            member.external_attr = (stat.S_IFREG | (0o755 if index == 0 else 0o644)) << 16
            z.writestr(member, binary if index == 0 else b"fixture\n")
    release.sign(target, directory, tag, private, public)


def stage_fixture(work):
    """Use a short-lived signing key and a new process that records a successful launch."""
    transport = work / "native/https.c"
    transport.write_text("#define BM_RELEASE_FIXTURE 1\n" + transport.read_text() +
                         "\n" + (ROOT / "tests/release_fixture.c").read_text())
    public = work / "assets/release-public.der"
    key = test_key(public)
    target = "linux-x86_64"
    probe = work / "new-build"
    sp.run(["cc", "-x", "c", "-", "-o", probe], input=b"""
#include <stdlib.h>
#include <stdio.h>
int main(void) {
    char path[4096];
    snprintf(path,sizeof path,"%s/launched",getenv("BLOODMAIL_TEST_RELEASE"));
    FILE *f=fopen(path,"w");
    if (!f) return 1;
    fputs("0.1.1",f);
    return fclose(f)!=0;
}
""", check=True)
    sample_archive(work, target, probe.read_bytes() + bytes(3 * 1024 * 1024), key, public)


def flipped(data):
    return data[:-1] + bytes([data[-1] ^ 1])


class VersionTests(unittest.TestCase):
    def test_require_exact_stable_tags(self):
        version = release.project_version()
        self.assertEqual(release.check_tag("v" + version, version), "v" + version)
        self.assertEqual(release.check_tag(version, version), version)
        for tag in ["v", "main", "v1", "nightly", "0.01.0", "v0.0.0-rc", "refs/tags/" + version,
                    version + "\n", version + ".1", version + " ", "../bin", "V" + version, "v9999999.1.1"]:
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                release.check_tag(tag, version)

    def test_require_matching_desktop_and_bundle(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            for name in ["src/updates.blood", "package.blood", "packaging/Info.plist"]:
                path = root / name
                path.parent.mkdir(exist_ok=True)
                shutil.copyfile(ROOT / name, path)
            version = release.project_version(root)
            for name in ["src/updates.blood", "package.blood", "packaging/Info.plist"]:
                path = root / name
                original = path.read_text()
                path.write_text(original.replace(version, "987.654.321"))
                with self.assertRaises(ValueError):
                    release.project_version(root)
                path.write_text(original)


    def test_numeric_latest_never_moves_back_for_maintenance_or_duplicate_tags(self):
        self.assertTrue(release.mark_latest("1.10.0", ["v1.9.9", "2.0.0-rc.1", "nightly"]))
        self.assertFalse(release.mark_latest("1.9.0", ["1.11.0", "v2.0.0"]))
        with self.assertRaises(ValueError):
            release.mark_latest("2.0.0", ["v2.0.0"])

    def test_three_packages_are_verified_before_signing_and_keys_never_ship(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            version = release.project_version()
            public = root / "test.der"
            key = test_key(public)
            for target, name in release.TARGETS.items():
                with self.subTest(target=target):
                    app = root / "dist" / name
                    for part in release.FILES[target]:
                        path = app / part if part else app
                        path.parent.mkdir(parents=True, exist_ok=True)
                        if part.endswith("Info.plist"):
                            shutil.copyfile(ROOT / "packaging/Info.plist", path)
                        else:
                            path.write_bytes(b"synthetic release test")
                    release.package(target, root, version, root=root)
                    archive = root / release.archive_name(target)
                    before = archive.read_bytes()
                    release.package(target, root, version, root=root)
                    self.assertEqual(archive.read_bytes(), before)
                    release.sign(target, root, "v" + version, key, public)
                    packet = (root / release.channel_name(target)).read_bytes()
                    self.assertEqual(len(packet), 512)
                    self.assertEqual(packet[:128], release.descriptor(target, archive, "v" + version))
                    self.assertNotIn(b"PRIVATE KEY", before + packet)
                    with self.assertRaises(sp.CalledProcessError):
                        release.sign(target, root, "v" + version, key)
            app = root / "dist/Bloodmail.app"
            (app / "secret.json").write_text("private")
            with self.assertRaises(ValueError):
                release.package("macos-arm64", root, version, root=root)
            (app / "secret.json").unlink()
            (app / "Contents/Info.plist").write_bytes((ROOT / "packaging/Info.plist").read_bytes()
                                                       .replace(version.encode(), b"99.99.99"))
            with self.assertRaises(ValueError):
                release.package("macos-arm64", root, version, root=root)


class InstallerTests(unittest.TestCase):
    windows = False

    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.work = work = Path(temp.name).resolve()
        cls.target = "windows-x86_64" if cls.windows else "linux-x86_64"
        (work / "native").mkdir()
        (work / "assets").mkdir()
        for filename in ["bridge.h", "network.h", "update.c", "release.h", *[f.name for f in (ROOT / "native").glob("release_*.h")]]:
            shutil.copyfile(ROOT / "native" / filename, work / "native" / filename)
        cls.public = work / "assets/release-public.der"
        cls.private = test_key(cls.public)
        for binary in ["original", "upgrade"]:
            cc = [shutil.which("clang-19") or "clang", "-std=c23", "-Inative", "-D_GNU_SOURCE",
                  "-O1", "-fdata-sections", "-ffunction-sections"]
            if binary == "upgrade":
                cc += ["-DUPGRADED"]
            src = [ROOT / "tests/update_driver.c", ROOT / "native/system.c"]
            if cls.windows:
                sp.run(cc + ["--target=x86_64-w64-windows-gnu", "-DUNICODE", "-D_UNICODE", "-c", *src],
                       cwd=work, check=True)
                sp.run(["x86_64-w64-mingw32-gcc", "update_driver.o", "system.o", "-Wl,--gc-sections",
                        "-lbcrypt", "-lcrypt32", "-ladvapi32", "-lws2_32", "-o", binary], cwd=work, check=True)
                (work / (binary + ".exe")).rename(work / binary)
            else:
                extra = ["-fsanitize=address,undefined", "-fno-omit-frame-pointer"] if os.getenv("BM_SANITIZE") else []
                sp.run(cc + extra + [*src, "-Wl,--gc-sections", "-lmbedcrypto", "-lsodium", "-pthread", "-o", binary],
                       check=True, cwd=work)
        cls.upgrade = (work / "upgrade").read_bytes()
        sample_archive(work, cls.target, cls.upgrade, cls.private, cls.public)

    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=self.work)
        self.addCleanup(temp.cleanup)
        self.test = Path(temp.name)
        self.home = self.test / "Local data"
        self.home.mkdir(mode=0o700)
        self.app = self.test / ("Bloodmail.exe" if self.windows else "Bloodmail/bloodmail")
        self.app.parent.mkdir(exist_ok=True)
        shutil.copy(self.work / "original", self.app)
        self.channel = self.test / release.channel_name(self.target)
        self.archive = self.test / release.archive_name(self.target)
        for path in [self.channel, self.archive]:
            shutil.copyfile(self.work / path.name, path)
        self.pending = self.home / "release.pending"
        self.marker = self.home / "release.install"

    def run_app(self, *steps, **env):
        def path(folder):
            return "Z:" + str(folder).replace("/", "\\") if self.windows else str(folder)
        prefix = [os.environ["BLOODMAIL_TEST_WINE"]] if self.windows else []
        environment = dict(os.environ, BLOODMAIL_HOME=path(self.home), BLOODMAIL_TEST_RELEASE=path(self.test), **env)
        sp.run([*prefix, self.app, *steps], env=environment, check=True, timeout=70, cwd=self.test)

    def assert_launched(self, version):
        marker = self.test / "launched"
        for _ in range(250):
            if marker.exists() and marker.stat().st_size:
                break
            time.sleep(.02)
        self.assertEqual(marker.read_text(), version)
        self.assertFalse(self.marker.exists())
        self.assertFalse(self.pending.exists())
        if version == "0.1.1":
            self.assertEqual(self.app.read_bytes(), self.upgrade)
        else:
            self.assertEqual(self.app.read_bytes(), (self.work / "original").read_bytes())

    def test_now_restarts_new_binary_with_no_profile_loss(self):
        account = self.home / "account.bm"
        account.write_bytes(b"untouched")
        self.run_app("2=-1", "3=-1", "5=-1", "1=2", "2=4", "3=6", "5=6")
        self.assert_launched("0.1.1")
        self.assertEqual(account.read_bytes(), b"untouched")
        requests = (self.test / "requests").read_text().splitlines()
        self.assertTrue(requests[0].endswith("/latest/download/" + self.channel.name))
        self.assertTrue(requests[1].endswith("/download/v0.1.1/" + self.archive.name))
        self.assertFalse(list(self.test.glob(".bloodmail-update-*")))

    def test_later_keeps_verified_copy_and_installs_offline_on_next_start(self):
        self.run_app("1=2", "2=4", "4=4")
        self.assertEqual(self.pending.read_bytes(), self.channel.read_bytes() + self.archive.read_bytes())
        self.assertEqual(self.marker.read_bytes(), self.channel.read_bytes())
        self.run_app("0=0", BLOODMAIL_TEST_OFFLINE="1")
        self.assert_launched("0.1.1")

    def test_closing_or_aborting_preserves_download_without_consent(self):
        self.run_app("1=2", "2=4", "3=6", "6=4")
        self.assertFalse(self.marker.exists())
        self.assertFalse(list(self.test.glob(".bloodmail-update-*")))
        self.run_app("1=4", "3=6", BLOODMAIL_TEST_OFFLINE="1")
        self.assertEqual(len((self.test / "requests").read_text().splitlines()), 2)
        self.assertTrue(self.pending.exists())
        self.assertFalse(list(self.test.glob(".bloodmail-update-*")))

    def test_incomplete_bad_signature_bad_archive_and_retry(self):
        good = self.channel.read_bytes()
        self.channel.write_bytes(flipped(good))
        self.run_app("1=10", "2=-1")
        self.channel.write_bytes(good + b"\0")
        self.run_app("1=10")
        self.channel.write_bytes(good)
        self.archive.write_bytes(self.archive.read_bytes()[:-32])
        self.run_app("1=2", "2=10", "3=-1")
        self.assertFalse(self.pending.exists())
        data = bytearray((self.work / self.archive.name).read_bytes())
        data[160] ^= 1
        self.archive.write_bytes(data)
        self.run_app("1=2", "2=10")
        self.assertFalse(self.pending.exists())
        shutil.copyfile(self.work / self.archive.name, self.archive)
        self.run_app("1=2", "2=4")
        self.assertTrue(self.pending.exists())

    def test_even_a_signed_zip_cannot_write_unknown_paths_or_links(self):
        # Sign deliberately malformed fixtures without the publisher's
        # validation so the receiving application's own checks run.
        with zipfile.ZipFile(self.archive) as z:
            records = [(entry.filename, z.read(entry)) for entry in z.infolist()]
        for name, mode in [("../unrelated", stat.S_IFREG), ("/absolute", stat.S_IFREG),
                           (records[0][0], stat.S_IFLNK)]:
            with self.subTest(name=name, mode=mode):
                info = zipfile.ZipInfo(name)
                info.create_system = 3
                info.external_attr = (mode | 0o755) << 16
                with zipfile.ZipFile(self.archive, "w") as z:
                    z.writestr(info, records[0][1])
                    for path, data in records[1:]:
                        entry = zipfile.ZipInfo(path)
                        entry.external_attr = (stat.S_IFREG | 0o644) << 16
                        z.writestr(entry, data)
                with self.assertRaises(ValueError):
                    release.verify_archive(self.target, self.archive, "0.1.1")
                payload = release.descriptor(self.target, self.archive, "v0.1.1")
                msg = self.test / "message"
                msg.write_bytes(payload)
                sig = sp.check_output(["openssl", "dgst", "-sha256", "-sign", "/dev/stdin", msg],
                                      input=self.private)
                self.channel.write_bytes(payload + sig)
                self.run_app("1=2", "2=10", "3=-1")
                self.assertFalse(self.pending.exists())
                self.assertFalse((self.test / "unrelated").exists())

    def test_already_running_download_ignores_duplicate_clicks(self):
        self.run_app("1=2", "2=-3", "3=6", "6=4", BLOODMAIL_TEST_DELAY="2")
        self.assertEqual(len((self.test / "requests").read_text().splitlines()), 2)
        self.assertTrue(self.pending.exists())

    def test_reverify_after_restart_and_reject_stale_download(self):
        self.run_app("1=2", "2=4", "4=4")
        self.pending.write_bytes(flipped(self.pending.read_bytes()))
        self.run_app("0=10", "1=2")
        self.assertFalse(self.marker.exists())
        self.assertFalse(self.pending.exists())
        self.assertFalse((self.test / "launched").exists())

    def test_no_downgrades_wrong_key_wrong_platform_or_unsigned_assets(self):
        for tag in ["v0.0.9", "0.1.0"]:
            release.sign(self.target, self.test, tag, self.private, self.public)
            self.run_app("1=7", "2=-1")
        other = self.test / "different.der"
        release.sign(self.target, self.test, "v0.1.1", test_key(other), other)
        self.run_app("1=10")
        other_target = "linux-x86_64" if self.windows else "windows-x86_64"
        sample_archive(self.test, other_target, self.upgrade, self.private, self.public)
        shutil.copyfile(self.test / release.channel_name(other_target), self.channel)
        self.run_app("1=10")
        self.channel.unlink()
        self.run_app("1=8")
        self.run_app("1=9", BLOODMAIL_TEST_OFFLINE="1")

    def test_interrupted_transfer_never_becomes_ready(self):
        self.run_app("1=2", "2=-2", BLOODMAIL_TEST_DELAY="10")
        self.assertFalse(self.pending.exists())
        self.run_app("1=2")
        self.assertFalse((self.home / "release.pending.part").exists())

    def test_unrelated_files_and_symlinks_are_never_removed(self):
        if self.windows:
            self.skipTest("Windows packages consist of one executable")
        extra = self.app.parent / "my files"
        extra.write_text("keep")
        self.run_app("1=2", "2=4", "3=12")
        self.assertEqual(extra.read_text(), "keep")
        extra.unlink()
        extra.symlink_to(self.home)
        self.run_app("1=4", "3=12")
        self.assertTrue(extra.is_symlink())

    def test_invalid_executable_is_discarded_instead_of_prompting_forever(self):
        sample_archive(self.test, self.target, b"not an executable", self.private, self.public)
        self.run_app("1=2", "2=4", "3=10", "5=-1")
        self.assertFalse(self.pending.exists())
        self.assertFalse(self.marker.exists())
        self.assertFalse(list(self.test.glob(".bloodmail-update-*")))

    def test_cannot_launch_rolls_back(self):
        if self.windows:
            self.skipTest("Linux ELF launch failure")
        sample_archive(self.test, self.target, self.upgrade[:20], self.private, self.public)
        self.run_app("1=2", "2=4", "3=6", "5=6")
        self.assert_launched("0.1.0")


@unittest.skipUnless(os.getenv("BLOODMAIL_TEST_WINE"), "Optional Wine check")
class WindowsInstallerTests(InstallerTests):
    windows = True


if __name__ == "__main__":
    unittest.main()
