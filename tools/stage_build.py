#!/usr/bin/env python3
"""Stage only the sources and assets used to build the desktop client."""
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]


def stage_build(target):
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    if any(target.iterdir()):
        raise ValueError("Use an empty staging directory")
    for name in ("package.blood", "package.lock"):
        shutil.copyfile(ROOT / name, target / name)
    for name in ("assets", "src", "native"):
        shutil.copytree(ROOT / name, target / name, ignore=shutil.ignore_patterns(
            ".env", ".env.*", "client_secret*.json", "credentials*.json", "token*.json",
            "*.pem", "*.key", "*.p12", "*.pfx"))


# All three packagers use the same decimal limit after embedding resources,
# stripping and signing, before replacing the previous working build.
BUNDLE_LIMIT = 10_000_000


def verify_bundle(path):
    if path.is_file():
        size = path.stat().st_size
    elif path.is_dir():
        def fail(error):
            raise error
        size = sum((Path(parent) / name).lstat().st_size
                   for parent, _, names in os.walk(path, onerror=fail) for name in names)
    else:
        raise ValueError(f"No packaged app at {path}")
    if not 0 < size <= BUNDLE_LIMIT:
        raise ValueError(f"Invalid bundle size of {size:,} bytes. Expected 1 to {BUNDLE_LIMIT:,} bytes.")
    print(f"Bloodmail bundle uses {size:,} of {BUNDLE_LIMIT:,} bytes.")
    return size


if __name__ == "__main__":
    try:
        if len(sys.argv) == 3 and sys.argv[1] == "--check-size":
            verify_bundle(Path(sys.argv[2]))
        elif len(sys.argv) == 2 and sys.argv[1] != "--check-size":
            stage_build(Path(sys.argv[1]))
        else:
            raise ValueError("Pass an empty build directory or --check-size PATH.")
    except (OSError, ValueError) as error:
        raise SystemExit(f"Bloodmail packaging failed. {error}") from None
