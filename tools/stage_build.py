#!/usr/bin/env python3
"""Stage only the sources and assets used to build the desktop client."""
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


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Pass an empty build directory")
    try:
        stage_build(Path(sys.argv[1]))
    except (OSError, ValueError) as error:
        raise SystemExit(f"Bloodmail build setup failed. {error}") from None
