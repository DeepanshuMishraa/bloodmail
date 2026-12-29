# Building and verification

Bloodmail compiles [Blood](https://github.com/anomalyco/blood) application code with native platform hosts for macOS (AppKit), Linux (X11/XWayland), and Windows (Win32).

## Build architecture

- **Runtime:** The installed client runs compiled Blood with native platform integrations and ships **without Python**. On macOS, the packager also compiles a small Swift helper for Apple Intelligence when supported by the SDK.
- **Build-time tooling:** Python 3 is used only on the build machine to stage package sources and assets in a temporary directory, generate icons, drive desktop/provider tests, and measure footprint.
- **Google setup:** All builds use the in-app Google OAuth setup. Packagers ignore `.env`, and the desktop client ignores Google client environment overrides.

## Direct Blood checks

Run `blood pkg fetch` from the repository root first (required to fetch the locked Blood HTML package), then run tests, typechecks, and linting:

```sh
blood pkg fetch
blood test
blood check
blood lint
```

## Platform packaging

For the version check, signed update manifests and stable self-signed Mac identity used by GitHub Actions, see [desktop releases](releases.md).

All three packaging scripts run `blood pkg fetch` before compiling and reuse the verified package cache on subsequent builds.

### macOS

```sh
./tools/package-macos.sh
```

Builds `dist/Bloodmail.app` without launching or installing dependencies. For interactive setup, local Keychain signing, and launch, see [Getting started](getting-started.md#run-on-your-mac).

### Linux

```sh
./tools/package-linux.sh
```

Produces `dist/Bloodmail/bloodmail` for X11 or XWayland.

- **Profile-Guided Optimization (PGO):** When matching Clang 19+ profiling tools, `Xvfb`, `xauth`, `xdotool`, and `timeout` are installed, packaging trains the compiler with a disposable offline demo for better startup locality. Set `BLOODMAIL_PGO=off` to skip training or `BLOODMAIL_PGO=required` to fail if training tools are unavailable.
- **Bundled libraries:** Uses [curl](https://curl.se/) and a minimal [FreeType](https://freetype.org) build for embedded fonts. Both source archives are verified against pinned SHA-256 digests and ship with their licenses.
  > Portions of this software are copyright © 2026 The FreeType Project (https://freetype.org). All rights reserved.

### Windows

Run in a Windows developer shell with Blood, Clang, Python 3 on `PATH` as `python`, and the Windows SDK:

```powershell
.\tools\package-windows.ps1
```

Produces `dist\Bloodmail.exe`.

## Verification, budgets and hygiene

- **Performance budgets:** See [Performance requirements](performance.md) for CPU, memory, and the 10 MB bundle limit.
- **Integration & smoke testing:** See [Testing this build](testing.md) for Mac smoke tests, large-mailbox replay, interaction latency, and provider tests.
- **Private assets & secrets:** Keep the private [Glyphwork Solid assets](../assets/glyphwork) and local builds inside this project. Never commit mailbox exports, tokens, or credentials.
