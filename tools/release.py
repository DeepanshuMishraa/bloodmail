#!/usr/bin/env python3
"""Check tags, package the native build and sign its bounded update descriptor."""
import argparse
import hashlib
import os
from pathlib import Path
import plistlib
import re
import stat
import subprocess
import sys
import tempfile
import zipfile

from stage_build import BUNDLE_LIMIT, verify_bundle

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "assets/release-public.der"
PART = r"(?:0|[1-9][0-9]{0,5})"
VERSION = re.compile(rf"{PART}\.{PART}\.{PART}")
TARGETS = {"linux-x86_64": "Bloodmail", "macos-arm64": "Bloodmail.app", "windows-x86_64": "Bloodmail.exe"}
PAYLOAD_SIZE = 128
SIGNATURE_SIZE = 384
MAX_ARCHIVE = BUNDLE_LIMIT + 16_384

# A release is a single portable installation, never a build or profile
# directory. The receiver has its own allowlist and creates no symlinks.
FILES = {
    "linux-x86_64": ("bloodmail", "bloodmail.desktop", "bloodmail.png", "Allo-OFL.txt",
                     "GeistMono-OFL.txt", "FreeType-LICENSE", "curl-LICENSE"),
    "macos-arm64": ("Contents/MacOS/bloodmail", "Contents/Info.plist", "Contents/Resources/Bloodmail.icns",
                    "Contents/Resources/arrival.wav", "Contents/Resources/reminder.wav",
                    "Contents/_CodeSignature/CodeResources"),
    "windows-x86_64": ("",),
}
MAC_EXTRA = {"Contents/Frameworks/libsodium.dylib", "Contents/Resources/libsodium-LICENSE",
             "Contents/Helpers/BloodmailIntelligence", "Contents/CodeResources"}


def project_version(root=ROOT):
    manifest = (root / "package.blood").read_text()
    program = (root / "src/updates.blood").read_text()
    plist = plistlib.loads((root / "packaging/Info.plist").read_bytes())
    versions = re.findall(r'^\s*version:\s*"([^"]+)"', manifest, re.M)
    display = re.findall(r'^priv const APP_VERSION: str = "([^"]+)"', program, re.M)
    if (len(versions) != 1 or not VERSION.fullmatch(versions[0]) or display != versions
            or plist["CFBundleShortVersionString"] != versions[0]):
        raise ValueError("The package, desktop and Info.plist must declare the same stable X.Y.Z version")
    return versions[0]


def check_tag(tag, version):
    if not VERSION.fullmatch(version) or tag not in (version, f"v{version}"):
        raise ValueError(f"Expected tag v{version} or {version} for this build")
    return tag


def mark_latest(version, tags):
    """A maintenance release should not change the default update channel."""
    parts = tuple(map(int, version.split(".")))
    latest = True
    for name in tags:
        stable = name.strip().removeprefix("v")
        if not VERSION.fullmatch(stable):
            continue
        published = tuple(map(int, stable.split(".")))
        if parts == published:
            raise ValueError(f"Bloodmail {version} is already published")
        if parts < published:
            latest = False
    return latest


def archive_name(target):
    return f"Bloodmail-{target}.zip"


def channel_name(target):
    return f"Bloodmail-{target}.update"


def allowed(target):
    return set(FILES[target]) | (MAC_EXTRA if target == "macos-arm64" else set())


def inside(target, name):
    return TARGETS[target] + ("/" + name if name else "")


def verify_archive(target, archive, version):
    if archive.is_symlink() or not 0 < archive.stat().st_size <= MAX_ARCHIVE:
        raise ValueError("Unexpected archive size or link")
    with zipfile.ZipFile(archive) as z:
        names = {inside(target, path) for path in FILES[target]}
        allowed_names = {inside(target, path) for path in allowed(target)}
        entries = z.infolist()
        actual = set(z.namelist())
        if len(entries) != len(actual) or not names <= actual <= allowed_names or z.comment:
            raise ValueError("Unexpected release layout")
        if sum(item.file_size for item in entries) > BUNDLE_LIMIT:
            raise ValueError("Oversized installation")
        for item in entries:
            if (item.compress_type != zipfile.ZIP_STORED or item.flag_bits or item.extra or item.comment or
                    not stat.S_ISREG(item.external_attr >> 16) or not item.file_size):
                raise ValueError(f"Unsupported member {item.filename}")
        if z.testzip() is not None:
            raise ValueError("Damaged ZIP member")
        if target == "macos-arm64":
            info = plistlib.loads(z.read("Bloodmail.app/Contents/Info.plist"))
            if info.get("CFBundleIdentifier") != "com.bloodmail.desktop" or info.get("CFBundleShortVersionString") != version:
                raise ValueError("Mac bundle identity or version mismatch")


def check_executable(target, version, root=ROOT):
    # Only the native packaging job executes its own build. The signing
    # job treats all downloaded artifacts as data.
    app = root / "dist" / TARGETS[target]
    binary = app / FILES[target][0] if FILES[target][0] else app
    actual = subprocess.check_output([binary, "--version"], timeout=15, text=True).strip()
    if actual != version:
        raise ValueError(f"{target} executable does not report version {version}")


def package(target, folder, version, root=ROOT):
    src = root / "dist" / TARGETS[target]
    if src.is_symlink():
        raise ValueError("Release root is a link")
    verify_bundle(src)
    members = sorted(src.rglob("*")) if src.is_dir() else [src]
    folder.mkdir(parents=True, exist_ok=True)
    archive = folder / archive_name(target)
    with zipfile.ZipFile(archive, "w", allowZip64=False) as z:
        for path in members:
            if path.is_symlink():
                raise ValueError("Links are not supported in update archives")
            if path.is_dir():
                continue
            name = path.relative_to(src).as_posix() if path != src else ""
            if not path.is_file() or name not in allowed(target):
                raise ValueError(f"Unexpected file {path.name}")
            info = zipfile.ZipInfo(inside(target, name), (2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            mode = 0o755 if name in ("", "bloodmail", "Contents/MacOS/bloodmail", "Contents/Helpers/BloodmailIntelligence",
                                     "Contents/Frameworks/libsodium.dylib") else 0o644
            info.external_attr = (stat.S_IFREG | mode) << 16
            z.writestr(info, path.read_bytes())
    verify_archive(target, archive, version)
    print(f"Packaged {target} {version} in {archive.name}")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def descriptor(target, archive, tag):
    text = f"BM1\n{tag}\n{target}\n{archive.stat().st_size}\n{digest(archive)}\n".encode("ascii")
    if len(text) >= PAYLOAD_SIZE:
        raise ValueError("Invalid descriptor length")
    return text.ljust(PAYLOAD_SIZE, b"\0")


def sign(target, folder, tag, private_key, public_key=PUBLIC):
    archive = folder / archive_name(target)
    version = tag.removeprefix("v")
    check_tag(tag, version)
    verify_archive(target, archive, version)
    payload = descriptor(target, archive, tag)
    # The key comes from the publish job's encrypted Actions secret. Keep it
    # out of argv, command output, the checkout and all published artifacts.
    with tempfile.TemporaryDirectory() as work:
        d = Path(work)
        message = d / "descriptor"
        message.write_bytes(payload)
        key = d / "private.pem"
        with key.open("xb") as f:
            if os.name != "nt":
                os.fchmod(f.fileno(), 0o600)
            f.write(private_key)
        sig = subprocess.check_output(["openssl", "dgst", "-sha256", "-sign", key, message])
        key.unlink()
        if len(sig) != SIGNATURE_SIZE:
            raise ValueError("Expected an RSA-3072 signature")
        signature = d / "signature"
        signature.write_bytes(sig)
        public = d / "public.pem"
        subprocess.run(["openssl", "rsa", "-inform", "DER", "-RSAPublicKey_in", "-in", public_key,
                        "-pubout", "-out", public], check=True, stderr=subprocess.DEVNULL)
        subprocess.run(["openssl", "dgst", "-sha256", "-verify", public, "-signature", signature, message],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    (folder / channel_name(target)).write_bytes(payload + sig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["validate", "latest", "pack", "sign"])
    parser.add_argument("--tag", required=True)
    parser.add_argument("--target", choices=TARGETS)
    parser.add_argument("--out", type=Path, default=ROOT / "build/releases")
    args = parser.parse_args()
    version = project_version()
    check_tag(args.tag, version)
    if args.command == "latest":
        print("BLOODMAIL_LATEST=" + ("true" if mark_latest(version, sys.stdin) else "false"))
        return
    if args.command == "pack":
        if not args.target:
            parser.error("Choose the target to package")
        check_executable(args.target, version)
        package(args.target, args.out, version)
    elif args.command == "sign":
        secret = os.environ.pop("BLOODMAIL_UPDATE_SIGNING_KEY", "")
        if not secret:
            raise SystemExit("Set the repository Actions secret BLOODMAIL_UPDATE_SIGNING_KEY")
        files = []
        for target in TARGETS:
            sign(target, args.out, args.tag, secret.encode("ascii"))
            files.extend([archive_name(target), channel_name(target)])
        (args.out / "SHA256SUMS.txt").write_text("".join(f"{digest(args.out / f)}  {f}\n" for f in files))
    print(f"Verified Bloodmail {version} for {args.tag}")


if __name__ == "__main__":
    main()
