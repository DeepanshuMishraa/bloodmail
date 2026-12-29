#!/usr/bin/env python3
"""Install the exact compiler archive for one release runner, without a shared toolchain."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.0.23"
SHA256 = {
    "linux-x86_64": "22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a",
    "macos-arm64": "f211878a859e2c230a952092a10b07979783afc18d68ab321f4ea927c3e34355",
    "windows-x86_64": "5db3eb5c56217271f373b0000e5e6f8943a2eb22bf043af9d9da8aa95a2869dc",
}


def install(target, directory):
    manifest = (ROOT / "package.blood").read_text(encoding="utf-8")
    if re.findall(r'^\s*toolchain:\s*"([^"]+)"', manifest, re.M) != [VERSION]:
        raise ValueError("Update the release compiler pin and SHA-256 digests to match the package")
    windows = target == "windows-x86_64"
    filename = f"blood-{VERSION}-{target}" + (".zip" if windows else ".tar.gz")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as work:
        archive = Path(work) / filename
        url = f"https://github.com/anomalyco/blood/releases/download/v{VERSION}/{filename}"
        subprocess.run(["curl.exe" if os.name == "nt" else "curl", "--proto", "=https", "--proto-redir", "=https",
                        "--fail", "--location", "--silent", "--show-error", "--retry", "3", "--max-time", "300",
                        url, "-o", archive], check=True)
        return unpack(target, archive, directory / "toolchain")


def unpack(target, archive, dest):
    with archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != SHA256[target]:
            raise ValueError(f"Incorrect SHA-256 digest for Blood {VERSION} on {target}")
    dest.mkdir(mode=0o700)
    if target == "windows-x86_64":
        with zipfile.ZipFile(archive) as z:
            for info in z.infolist():
                item = Path(info.filename)
                if (item.anchor or ".." in item.parts or "\\" in info.filename or ":" in info.filename
                        or stat.S_ISLNK(info.external_attr >> 16)):
                    raise ValueError("Unexpected compiler archive path")
                z.extract(info, dest)
        binary = dest / "bin/blood.exe"
        store = dest / "share/blood/std-store"
    else:
        with tarfile.open(archive, "r:gz") as t:
            for entry in t:
                if not (entry.isfile() or entry.isdir()):
                    raise ValueError("Unexpected compiler archive member")
                t.extract(entry, path=dest, filter="data")
        binary = dest / "blood"
        store = dest / "std-store"
    if not binary.is_file() or not (store / "sysroot.k2").is_file():
        raise ValueError("Incomplete Blood toolchain")
    return binary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("target", choices=SHA256)
    args = cli.parse_args()
    binary = install(args.target, Path(os.environ["RUNNER_TEMP"]) / "bloodmail-builder")
    subprocess.run([binary, "--version"], check=True)
    with Path(os.environ["GITHUB_PATH"]).open("a", encoding="utf-8") as f:
        print(binary.parent, file=f)
