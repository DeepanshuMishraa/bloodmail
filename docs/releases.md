# Desktop releases and updates

Bloodmail checks the [current repository’s releases](https://github.com/DeepanshuMishraa/bloodmail/releases) once when a desktop session starts. **Settings → General → Check for updates** shows the installed version and starts a manual check. You can also assign **Check for updates** a keyboard shortcut.

- **Later** keeps the current version. You can check again at any time.
- **Download now** streams the package to private local storage. The bar shows bytes received against the signed archive size. You can hide progress and keep working.
- **Restart** verifies the package again, saves draft recovery and swaps the installed app. Active sends, pending writes, unsaved calendar changes and failed draft recovery prevent replacement.
- **Restart later** records the exact approved update for the next desktop launch. That launch can complete the installation offline. Quitting with only a download leaves it ready for a decision.

Checks and progress are shared by all accounts. Neither the sample mailbox nor the MCP server starts an update check. Checks go directly to GitHub without Google credentials, account names, mail, contacts or a repository token. A private repository or an empty release list can return a missing asset. Automatic checks stay quiet in that case. Manual checks report that no public release is available.

## Installations

Extract the entire ZIP into a location you can write to. Keep the original application name and store personal files outside the installation.

| Platform | Release asset | Installed item |
| --- | --- | --- |
| Apple Silicon, macOS 15+ | `Bloodmail-macos-arm64.zip` | `Bloodmail.app` |
| Windows x64 | `Bloodmail-windows-x86_64.zip` | `Bloodmail.exe` |
| Linux x86-64 | `Bloodmail-linux-x86_64.zip` | `Bloodmail/bloodmail` and the files beside it |

The updater uses the running executable’s location. It refuses to exchange an unpackaged build, a directory with unrecognized files or a read-only installation. The replacement is unpacked beside the installed app. Linux and macOS exchange the two directories atomically on supported filesystems. Windows renames the old executable before moving the new one into place. A failed launch triggers a rollback attempt. The new app cleans up the previous package once its event loop starts.

## Publish from a tag

The [release workflow](../.github/workflows/release.yml) starts only on a pushed version tag. A regular push to a branch leaves it idle.

1. Set the same stable `X.Y.Z` in [package.blood](../package.blood), [APP_VERSION](../src/updates.blood) and [CFBundleShortVersionString](../packaging/Info.plist). Update the Mac build number as appropriate.
2. Run `python3 tools/release.py validate --tag vX.Y.Z` with that version. Commit the reviewed sources. Push the matching tag when ready to publish. Both `vX.Y.Z` and `X.Y.Z` are accepted. Use only one spelling per version.
3. The version gate runs before the three native jobs. Each runner verifies its pinned [Blood compiler](https://github.com/anomalyco/blood/releases/tag/v0.0.23) archive, checks the built executable’s `--version` and tests its package. The complete installed app must fit within 10,000,000 bytes including embedded resources, libraries, helpers and signatures.
4. The publishing job checks the tag again, signs all three manifests and verifies the signatures against the app’s public key. It uploads the three ZIPs, three manifests and `SHA256SUMS.txt` to a draft before publishing. An older maintenance version cannot replace a newer release as the default update. An already published version fails the gate.

All files and encrypted [Actions secrets](https://docs.github.com/en/actions/security-for-github-actions/security-guides/using-secrets-in-github-actions) belong to this repository. Restrict permission to push release tags to trusted maintainers. Publishing uses the workflow’s temporary GitHub token. The packages use no GitHub credentials. A private release becomes available to ordinary installations when the repository and release are publicly accessible.

## Signing and verification

[Blood’s built-in updater](https://github.com/anomalyco/blood/blob/0eeb8c50ea9f6d7a316deb3a584a2593e9bd4375/compiler/drive_core/toolchain/update.blood) manages compiler installations. Bloodmail has its own update channel for the packaged app.

| Encrypted Actions secret | Used by | Checked against |
| --- | --- | --- |
| `BLOODMAIL_UPDATE_SIGNING_KEY` | Publish step only. RSA-3072 private PEM for the release descriptors. | [Embedded verification key](../assets/release-public.der) |
| `BLOODMAIL_MACOS_SIGNING_IDENTITY` | Mac signing step only. Stable self-signed certificate and private key in PEM sequence format. | [Embedded Mac certificate](../assets/macos-release.cer) |

The macOS runner imports the signing identity into a temporary keychain. It signs the helper and library before the app and removes the keychain on exit. The app verifies the nested code, sealed resources, exact leaf certificate, bundle identifier, executable name and version with the Security framework. The runner exercises this same verifier against the final bundle, an incorrect version and a modified resource. Local development identities remain separate. The Mac release is self-signed.

Each `.update` file contains a 128-byte zero-padded descriptor followed by a 384-byte RSA PKCS#1 v1.5 signature using SHA-256. It binds the release tag, exact platform, archive length and SHA-256 digest. The app accepts only a newer stable version and downloads its archive from that tag’s [GitHub release assets](https://docs.github.com/en/rest/releases/assets#get-a-release-asset). The installer accepts a fixed list of uncompressed ZIP members and creates each destination by its compiled name. It rejects links, duplicates, extra files, unsupported formats and size mismatches.

Keep the two signing identities stable. GitHub does not offer a download of existing secret values. Plan key changes through a release trusted by installed clients before retiring an identity. A replacement key alone cannot update clients pinned to the original.

## Local verification

Linux tests use disposable keys, local file-backed release responses, an isolated profile and a private display. No tag or release is created.

```sh
blood test
bash tests/native_checks.sh
bash tests/release_signing.sh
PYTHONPATH=tests python3 -m unittest -v updates.VersionTests updates.InstallerTests update_window release_https
```

Set `BLOODMAIL_TEST_WINE` to the path of Wine’s 64-bit executable and run `PYTHONPATH=tests python3 -m unittest -v updates.WindowsInstallerTests` for the optional cross-compiled Windows installer checks. These require Clang 19 or newer, MinGW and Wine.
