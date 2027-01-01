# Building and verification

Bloodmail compiles [Blood](https://github.com/anomalyco/blood) application code with native platform hosts for macOS (AppKit), Linux (X11/XWayland), and Windows (Win32).

## Build architecture

- The installed client runs compiled Blood with native platform integrations. The Mac package includes a small Swift helper for Apple Intelligence when supported by the SDK.
- The [native packaging helper](../tools/build-support.cpp) uses C++17 to stage sources, export notification sounds and verify the full installation size. Regular desktop packages need Clang and Clang++.
- Release tools, asset generators, the booking bridge and desktop replays use Blood 0.0.23. The [website](../site/README.md) and [relay Worker](../relay/README.md) compile with Blood 0.0.28. Their local WebAssembly host checks use Node.js 22.2 or newer.
- **Account setup** — All builds configure each mailbox in the app. Packagers ignore `.env`, and the desktop client ignores Google client environment overrides.

The mail and calendar providers compile with the rest of the Blood source. The native worker supplies socket I/O and certificate verification through OpenSSL on Linux, Security on macOS and Schannel on Windows. Linux builds require OpenSSL development headers.

## Direct Blood checks

Run `blood pkg fetch` from the repository root first (required to fetch the locked Blood HTML and XML packages), then run tests, typechecks, and linting:

```sh
blood pkg fetch
blood test
blood check
blood lint
```

## Platform packaging

For tag validation, Developer ID signing, Apple notarization and signed update manifests in GitHub Actions, see [desktop releases](releases.md).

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
- The Linux packager uses mbedTLS 3.2 or newer for curl when available. Install the OpenSSL development package (`libssl-dev`) for the native socket bridge on all Linux hosts. The updater still requires `libmbedtls-dev`.
- **Bundled libraries:** Uses [curl](https://curl.se/) and a minimal [FreeType](https://freetype.org) build for embedded fonts. Both source archives are verified against pinned SHA-256 digests and ship with their licenses.
  > Portions of this software are copyright © 2026 The FreeType Project (https://freetype.org). All rights reserved.
- **Portable release ZIP:** The Ubuntu 24.04 release job runs `./tools/package-linux.sh --portable`. It also links the runner’s `libsodium-dev` and `libmbedtls-dev` static archives and includes their notices in `curl-LICENSE` to keep the signed seven-file layout unchanged. The build checks the ELF dependencies before publishing the staged directory. Rebuild the ZIP to distribute fixes to embedded libraries. OpenSSL, nghttp2, zlib and X11 still receive system updates. Ordinary local builds keep the distribution’s shared libraries.

### Windows

Run in a Visual Studio developer shell with Blood, Clang, MSVC C++ Build Tools and the Windows SDK.

```powershell
.\tools\package-windows.ps1
```

Produces `dist\Bloodmail.exe`.

## Verification, budgets and hygiene

- **Performance budgets:** See [Performance requirements](performance.md) for CPU, memory, and the 10 MB bundle limit.
- **Integration & smoke testing:** See [Testing this build](testing.md) for Mac smoke tests, large-mailbox replay, interaction latency, and provider tests.
- Keep local builds, mailbox exports, tokens, and credentials out of Git. The app includes a [subset of Glyphwork](../assets/glyphwork).
