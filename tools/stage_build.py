#!/usr/bin/env python3
"""Stage a package build with just the two Google Desktop app settings."""
import os
from pathlib import Path
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
KEYS = ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET")


def google_settings(path):
    # Parse a deliberately small dotenv subset. Never evaluate shell code,
    # export settings to child processes, or print a credential in an error.
    values = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line.startswith("export "):
            line = line[7:].lstrip()
        name, sep, value = line.partition("=")
        name = name.strip()
        if name not in KEYS:
            continue
        if not sep or name in values:
            raise ValueError(f"Set {name} exactly once in .env")
        value = value.split("#", 1)[0].strip()
        if len(value) >= 2 and value[0] in ('"', "'") and value[-1] == value[0]:
            value = value[1:-1]
        values[name] = value
    client, secret = (values.get(k, "") for k in KEYS)
    if not client and not secret:
        return "", ""
    if not client or not secret:
        raise ValueError("Set both GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env")
    if len(client) > 400 or not re.fullmatch(r"[a-zA-Z0-9._-]+\.apps\.googleusercontent\.com", client):
        raise ValueError("Check GOOGLE_CLIENT_ID in .env. Use a Google Desktop app client.")
    if not re.fullmatch(r"[a-zA-Z0-9._-]{1,512}", secret):
        raise ValueError("Check GOOGLE_CLIENT_SECRET in .env. Paste the Desktop app secret directly.")
    return client, secret


def stage_build(target, env_path):
    client, secret = google_settings(env_path)
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    if any(target.iterdir()):
        raise ValueError("Use an empty staging directory")
    for name in ("package.blood", "package.lock"):
        shutil.copyfile(ROOT / name, target / name)
    for name in ("assets", "src", "native"):
        shutil.copytree(ROOT / name, target / name)
    if client:
        # Both values are restricted to literal ASCII identifier characters.
        # The checked-in source stays untouched, even on a failed build.
        dest = target / "src/google/build_client.blood"
        dest.chmod(0o600)
        dest.write_text("namespace bloodmail\n\n"
                        f'priv const GOOGLE_CLIENT_ID: str = "{client}"\n'
                        f'priv const GOOGLE_CLIENT_SECRET: str = "{secret}"\n', encoding="utf-8")
    return bool(client)


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Pass an empty build directory")
    env_path = ROOT / ".env"
    if not env_path.exists():
        with os.fdopen(os.open(env_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as file:
            file.write((ROOT / ".env.example").read_bytes())
    if stage_build(Path(sys.argv[1]), env_path):
        print("Google sign-in configured from .env")
    else:
        print("Google sign-in unavailable. Fill GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env and rebuild.",
              file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit(f"Bloodmail build setup failed. {error}") from None
