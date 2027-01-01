# Desktop releases and updates

Bloodmail checks the [current repository’s releases](https://github.com/DeepanshuMishraa/bloodmail/releases) once when a desktop session starts. **Settings → General → Check for updates** shows the installed version and starts a manual check. You can also assign **Check for updates** a keyboard shortcut.

- **Later** keeps the current version. You can check again at any time.
- **Download now** streams the package to private local storage. The bar shows bytes received against the signed archive size. You can hide progress and keep working.
- **Restart** verifies the package again, saves draft recovery and swaps the installed app. Active sends, pending writes, unsaved calendar changes and failed draft recovery prevent replacement.
- **Restart later** records the exact approved update for the next desktop launch. That launch can complete the installation offline. Quitting with only a download leaves it ready for a decision.

Checks and progress are shared by all accounts. Neither the sample mailbox nor the MCP server starts an update check. Checks go directly to GitHub without Google credentials, account names, mail, contacts or a repository token. Until the first release, GitHub can return a missing asset. Automatic checks stay quiet in that case. Manual checks report that no public release is available.

## Installations

On Debian 13 or Ubuntu 24.04 amd64, use the [matching `.deb` and APT](getting-started.md#debian-and-ubuntu-amd64) for both installation and upgrades. The packages install `/usr/bin/bloodmail` and do not add an APT repository. The ZIP updater cannot replace system-managed files.

On Mac, open the DMG, drag **Bloodmail** onto **Applications**, eject the disk image, then launch Bloodmail from Applications. The Mac ZIP remains available for the automatic updater.

On Windows and Linux, extract the entire ZIP into a location you can write to. Keep the original application name and store personal files outside the installation.

| Platform | Release asset | Installed item |
| --- | --- | --- |
| Debian 13 amd64 | `bloodmail_amd64.deb` | `/usr/bin/bloodmail` and desktop integration |
| Ubuntu 24.04 amd64 | `bloodmail_ubuntu24.04_amd64.deb` | `/usr/bin/bloodmail` and desktop integration |
| Apple Silicon, macOS 15+ | `Bloodmail-macos-arm64.dmg` | `Bloodmail.app` |
| Windows x64 | `Bloodmail-windows-x86_64.zip` | `Bloodmail.exe` |
| Linux x86-64 | `Bloodmail-linux-x86_64.zip` | `Bloodmail/bloodmail` and the files beside it |

The updater uses the running executable’s location. It refuses to exchange an unpackaged build, a directory with unrecognized files or a read-only installation. The replacement is unpacked beside the installed app. Linux and macOS exchange the two directories atomically on supported filesystems. Windows renames the old executable before moving the new one into place. A failed launch triggers a rollback attempt. The new app cleans up the previous package once its event loop starts.

### Recover a Linux ZIP installation

| Update message | Recovery |
| --- | --- |
| Update needs the original app path | Launch `Bloodmail/bloodmail` from the fully extracted ZIP. Point shortcuts at that executable, not the dynamic loader or a renamed binary. |
| Extra files are blocking the update | Move added files, directories and links out of `Bloodmail`. A sibling such as `~/.local/opt/compat` is not part of the swap. If unsure, keep the old folder as a backup and extract a fresh copy. |
| Update can’t write to the app folder | Move the complete app to a directory you own, such as `~/.local/opt`. Both `Bloodmail` and its parent must be writable. Don’t run the app as root. |

After fixing the installation, reopen Bloodmail or use **Check for updates**. A verified download can be retried offline. A failed deferred install isn’t retried automatically. For older builds missing `libsodium.so.23` or `libmbedcrypto.so.7`, switch to the [portable ZIP](getting-started.md#portable-zip-on-arch-linux-and-cachyos) instead of modifying the old package.

## Write What’s New

Add a section to [changelog.markdown](../changelog.markdown) for the new version. Keep older sections. Each one-line bullet is a native icon name in backticks, a bold title, an em dash and a plain-text description. For example:

```markdown
## 1.0.6

- `globe` **Send on their time** — Compare your local time with the recipient’s before scheduling.
- `bell` **Follow up later** — Set a reminder on a sent message.
```

Choose a monochrome icon from the [bitmap table](../native/bitmaps.h) (for example `globe`, `bell`, `bookmark`, `sparkles`, `tag`, `calendar-check` or `shield-alert`). Keep the wording short and note opt-ins or setup requirements. Run `blood test -k "release notes"` before tagging. The release workflow runs these tests to reject a missing, duplicate or empty version section, malformed entries and unknown icons for the build. No HTML, remote images, Markdown renderer or runtime download is involved.

The desktop app embeds the file and reads only the exact installed version, in file order. A fresh installation records a baseline. After an upgrade, the card waits for the mailbox or calendar rather than covering sign-in, sync or a recovered draft. The last shown version is local to the device, not an account. Reopen it in **Settings → General → What’s new** beside the update button (also available in `--demo`).

Scroll or use the arrow keys, Page Up/Down or Home/End. Space pages forward and Shift+Space pages back. Tab focuses the page buttons and Done; Space or Enter activates the focused button. Press Escape or choose Done to close. **Settings → General → Reduce motion** makes scrolling and page changes immediate.

## Publish from a tag

The [release workflow](../.github/workflows/release.yml) starts only on a pushed version tag. Branch pushes never publish a release. When the dependency lock, compiler installer or native build recipes change on `main`, [a separate workflow](../.github/workflows/release-cache.yml) primes the caches for future tags. This lets tags reuse [the default branch cache](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching) without a signing environment or a write token.

1. Set the same stable `X.Y.Z` in [package.blood](../package.blood), [APP_VERSION](../src/updates.blood), [CFBundleShortVersionString](../packaging/Info.plist) and [changelog.markdown](../changelog.markdown). Update the Mac build number as appropriate.
2. Run `tools/release validate --tag vX.Y.Z` with that version. Commit the reviewed sources. Push the matching tag when ready to publish. Both `vX.Y.Z` and `X.Y.Z` are accepted. Use only one spelling per version.
3. The version gate starts native packaging on all three platforms and a separate test job in parallel. Each runner verifies its pinned [Blood compiler](https://github.com/anomalyco/blood/releases/tag/v0.0.23) archive, checks the built executable’s `--version` and tests its package. The complete installed app must fit within 10,000,000 bytes including embedded resources, libraries, helpers and signatures.
4. As soon as the Mac build passes, a fresh Mac runner signs the Mac app and submits it to Apple. It staples the ticket and verifies the updater ZIP. The job packages that same app and a link to Applications in a Finder window using [the installer layout](../packaging/dmg/layout.json). It signs and notarizes the DMG separately, staples the ticket, then mounts the read-only installer to verify both signatures, Gatekeeper assessments, app contents and the Applications shortcut. Any failure blocks publication.
5. Debian 13 and Ubuntu 24.04 build their own `.deb` files against the distribution’s libraries. Each package must install in a clean container without recommended packages, open the offline demo as an unprivileged user and uninstall cleanly.
6. After all tests, platform builds and notarization pass, the publishing job checks the tag again, signs all three manifests and verifies the signatures against the app’s public key. It uploads the Mac DMG, both `.deb` installers, three ZIPs, three manifests and `SHA256SUMS.txt` to a draft before publishing. An older maintenance version cannot replace a newer release as the default update. An already published version fails the gate.

All files and encrypted [Actions secrets](https://docs.github.com/en/actions/security-for-github-actions/security-guides/using-secrets-in-github-actions) belong to this repository. Restrict permission to push release tags to trusted maintainers. Publishing uses the workflow’s temporary GitHub token. The packages use no GitHub credentials.

The [shared setup action](../.github/actions/release-setup/action.yml) rechecks the digest and layout of the compiler archive and verifies the locked Blood package sources on every run. Only Linux reuses compiled curl and FreeType, keyed by build recipe, architecture and installed development packages. Cold builds use the same commands as cache hits. Signing keys, app binaries, update manifests, notarization files and local Blood plan keys are excluded from these caches.

## Signing and verification

[Blood’s built-in updater](https://github.com/anomalyco/blood/blob/0eeb8c50ea9f6d7a316deb3a584a2593e9bd4375/compiler/drive_core/toolchain/update.blood) manages compiler installations. Bloodmail has its own update channel for the packaged app.

Set these [environment secrets](https://github.com/DeepanshuMishraa/bloodmail/settings/environments) in **macos-signing**. Only the macOS signing and notarization job uses that environment. Limit access to trusted release tags.

| Environment secret | Value |
| --- | --- |
| `APPLE_CERTIFICATE_BASE64` | Base64 of a password-protected .p12 export containing one valid **Developer ID Application** certificate and its private key |
| `APPLE_CERTIFICATE_PASSWORD` | Password for the .p12 export |
| `APPLE_API_KEY_BASE64` | Base64 of the original App Store Connect .p8 file |
| `APPLE_API_KEY_ID` | Key ID for the .p8 file |
| `APPLE_API_ISSUER_ID` | Issuer UUID for a team key. Leave unset for an individual key on Xcode 26 or newer. |

Each signing step uses a temporary keychain and removes it on exit. The app and its nested code use hardened runtime and secure timestamps. The DMG has its own timestamped Developer ID signature. Separate steps use [Apple’s notary service](https://developer.apple.com/documentation/security/customizing-the-notarization-workflow) and delete the temporary keys and app submission ZIP on exit. A rejection or timeout stops the job. The submission ID and available rejection details appear in the job log.

Keep `BLOODMAIL_UPDATE_SIGNING_KEY` as a **repository secret**. Only the publish step uses this RSA-3072 private PEM to sign update manifests. The corresponding [public key](../assets/release-public.der) is embedded in the app. The former self-signed Mac secret is unused.

The Mac updater checks the Developer ID Application chain and requires the same Apple Team ID as the installed app, allowing certificate renewal within that team. It also checks nested code, sealed resources, bundle identifier, executable name and version. Install the first notarized release manually if you previously used a local or self-signed build.

Each `.update` file contains a 128-byte zero-padded descriptor followed by a 384-byte RSA PKCS#1 v1.5 signature using SHA-256. It binds the release tag, exact platform, archive length and SHA-256 digest. The app accepts only a newer stable version and downloads its archive from that tag’s [GitHub release assets](https://docs.github.com/en/rest/releases/assets#get-a-release-asset). The installer accepts a fixed list of uncompressed ZIP members and creates each destination by its compiled name. It rejects links, duplicates, extra files, unsupported formats and size mismatches.

Keep the update key and Apple Team ID stable. GitHub does not offer a download of existing secret values. Plan key changes through a release trusted by installed clients before retiring an identity. A replacement key alone cannot update clients pinned to the original.

## Local verification

To build a `.deb` on Debian 13 or Ubuntu 24.04 amd64, install `dpkg-dev` and `desktop-file-utils` alongside the [Linux build tools](../.github/actions/release-setup/action.yml). Run `tools/package-linux.sh` and then `tools/package-deb.sh` on the same distribution. The package in `build/releases/` uses the verified app version, `dpkg-shlibdeps` for linked libraries and [explicit dependencies](../packaging/debian/control) for runtime-loaded libraries and desktop helpers. The [release workflow](../.github/workflows/release.yml) runs [the installation test](../tests/deb-package.sh) only in disposable containers.

Linux tests use disposable keys, local file-backed release responses, an isolated profile and a private display. No tag or release is created. The [Blood release tool](../tools/release-tool/src/main.blood) needs OpenSSL 3 development headers on Linux. Only the prebuilt Linux binary signs manifests. The `tools/release` build wrapper refuses to run with a signing key in the environment.

```sh
blood test
bash tests/native_checks.sh
bash tests/release_signing.sh
(cd tools/release-tool && blood test)
tests/updates
(cd tests/harness && blood pkg fetch && BLOOD_NO_VERDICT_CACHE=1 blood test -k 'update window' -k 'release transport' --timeout 240)
```

`tests/updates` also reproduces a renamed installation, a direct loader launch, extra files, symlinks, a failed exchange and recovery with an offline cache. Run it as a normal user for permission checks. For a rolling-distribution smoke test on x86-64 with Docker, run these on the Ubuntu release builder:

```sh
tools/package-linux.sh --portable
tools/release pack --tag "v$(tools/release version)" --target linux-x86_64
bash tests/portable_linux.sh
```

The smoke test installs dependencies only in a disposable Arch container and starts the real demo window as an unprivileged user without the two older libraries.

Set `BLOODMAIL_TEST_WINE` to the path of Wine’s 64-bit executable and run `tests/updates` for the optional cross-compiled Windows installer checks. These require Clang 19 or newer, MinGW and Wine.
