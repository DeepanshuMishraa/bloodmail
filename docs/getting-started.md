# Getting started

[Download Bloodmail](https://bloodmail.dipxsy.app/) for Mac, Windows or Linux. These guides follow `main`, which can include fixes newer than the [latest published release](https://github.com/DeepanshuMishraa/bloodmail/releases/latest).

## Install Bloodmail

### Debian and Ubuntu (amd64)

Download the file for your distribution from [GitHub Releases](https://github.com/DeepanshuMishraa/bloodmail/releases/latest). In the download folder, run the matching command:

| Distribution | Install or upgrade |
| --- | --- |
| Debian 13 (Trixie) | `sudo apt install ./bloodmail_amd64.deb` |
| Ubuntu 24.04 (Noble) | `sudo apt install ./bloodmail_ubuntu24.04_amd64.deb` |

APT installs the required libraries and adds **Bloodmail** to the applications menu. Launch it there or run `bloodmail` as your normal user on X11 or XWayland. For updates, download the newer `.deb` and repeat the command instead of using the in-app updater. To uninstall, run `sudo apt remove bloodmail`.

### Arch Linux and CachyOS (x86-64)

The community-maintained [bloodmail-bin](https://aur.archlinux.org/packages/bloodmail-bin) package in the Arch User Repository (AUR) installs the official Linux binary. Review the PKGBUILD before installing. With an AUR helper such as `yay`, run:

```sh
yay -S bloodmail-bin
```

Launch **Bloodmail** from the applications menu or run `bloodmail`. Update it through your AUR helper rather than the in-app updater. If you prefer a manual install, use the [portable ZIP](#portable-zip-on-arch-linux-and-cachyos).

### Other downloads

- **Mac** (Apple silicon, macOS 15 or later): Open the disk image, drag **Bloodmail** to **Applications** and launch it there.
- **Windows** (x64): Extract the ZIP to a folder you can write to and run `Bloodmail.exe`.
- **Linux** (x86-64, X11 or XWayland): Extract the entire ZIP and run `./Bloodmail/bloodmail`. Keep the files together.

### Portable ZIP on Arch Linux and CachyOS

Use the x86-64 ZIP from a release with the portable Linux build. It no longer needs `libsodium.so.23` or `libmbedcrypto.so.7`. If `~/.local/opt/Bloodmail` already exists, quit the app and move the old folder aside first. On an up-to-date Arch-based desktop, install the remaining dependencies from the distribution, then unpack the ZIP as your normal user:

```sh
sudo pacman -S --needed unzip libx11 libxrender libxext libxrandr libxi libxft fontconfig harfbuzz libnghttp2 zlib
# On systems with OpenSSL 4, the LTS runtime installs alongside it.
test -e /usr/lib/libssl.so.3 || sudo pacman -S --needed openssl-3
mkdir -p "$HOME/.local/opt"
unzip "$HOME/Downloads/Bloodmail-linux-x86_64.zip" -d "$HOME/.local/opt"
"$HOME/.local/opt/Bloodmail/bloodmail"
```

Install `libsecret` with a working Secret Service for saved sign-in, and `zenity` for file selection. Keep your profile, launchers and any private compatibility files **outside** `Bloodmail`. Launch the executable directly, not via `ld-linux` or a copied loader. Never replace or symlink incompatible system libraries. See [update recovery](releases.md#recover-a-linux-zip-installation) if an older workaround still prevents an update.

## First launch

Choose **Try demo** to [explore offline](#offline-demo-mode) or select a provider to connect a mailbox. Each row lists what you need. **Guide** opens the instructions in your browser without starting sign-in. **Privacy & permissions** lets you review the [Privacy Policy](https://bloodmail.dipxsy.app/privacy) and [Terms of Service](https://bloodmail.dipxsy.app/terms) and adjust Google Contacts access.

Use **Tab** or **Shift+Tab** to move through controls and **Enter** or **Space** to activate one. With a provider focused, use **↑** and **↓** to change rows, **→** for its guide and **←** to return to the provider. **Esc** backs out of setup.

- [Google](google-setup.md): Create a Desktop OAuth client for Gmail and Google Calendar. Import its JSON file in Bloodmail.
- [Microsoft](outlook.md): Enter the application ID of your Microsoft Entra desktop app for Outlook or Microsoft 365.
- [Fastmail](mailboxes/README.md#fastmail-sign-in): Enter your primary address. Leave **App password** blank to sign in through your browser.
- [Proton Mail](proton.md): Run Proton Mail Bridge on this computer and use its generated password. Bridge requires a paid Proton Mail plan.
- [Other mailbox](custom-mail.md): Choose IMAP to sync folders or POP3 to download inbox mail. Both use SMTP to send and support optional CalDAV and CardDAV.

To [add another account](accounts.md#adding-an-account), click your avatar. Swipe across the sidebar to switch inboxes.

## After you sign in

- **First sync:** A large Gmail inbox opens with up to 35 recent messages. Click the sync indicator to [check progress](sync-and-reading.md#progress-and-automatic-indexing) or [resume a paused import](sync-and-reading.md#gmail-sync-pauses-at-35-messages).
- **Background mail:** Closing the window quits by default. To keep syncing, turn on [Run in background](live-mail.md#run-in-background) in **Settings → General**. Choose **New mail** and **Show previews** for each account in **Settings → Notifications**.
- **Image privacy:** Bloodmail hides remote images and [blocks likely tracking pixels](remote-images.md) by default. Choose **Show images → Load once** in a message or adjust this account’s choices in **Settings → Privacy**.
- **Updates:** Open **Settings → General → What’s new** to read the [release notes](../changelog.markdown) for your installed version offline. Use **Check for updates** to [update a packaged build](releases.md).

## Linux display scale

Choose **Settings → General → Display scale** to size Bloodmail independently of other apps. Pick **Auto**, **100%**, **125%**, **150%**, **175%** or **200%**. Changes apply immediately across accounts and carry over to the welcome screen. The offline demo keeps its own choice only until you quit.

- **X11:** Auto uses the desktop’s `Xft.dpi` resource (96 DPI = 100%), rounded to the nearest step. Without that resource, on multi-monitor XRandR 1.5 desktops Bloodmail follows the physical DPI of the monitor containing most of the window. It falls back to 100% for a single display or missing or inconsistent measurements. Screen width alone never increases the scale.
- **XWayland:** Auto uses 100% in X11 coordinates so the compositor can scale the window once. Choose a fixed percentage if your compositor leaves X11 apps unscaled.
- **Launch override:** Quit Bloodmail completely, then run, for example, `BLOODMAIL_SCALE=1.5 ./Bloodmail/bloodmail`. Values `1`, `1.25`, `1.5`, `1.75` and `2` override the saved choice and hide the scale control for that launch. Start normally to use your saved choice again.

## Run on your Mac

To build from source, follow the steps below. For Windows and Linux builds, see [Building and verification](building.md).

Use a native Terminal on an Apple Silicon Mac with macOS 15 or later, [Homebrew](https://brew.sh), and the Xcode command line tools. If needed, run `xcode-select --install` first and wait for the installer to finish.

```sh
git clone https://github.com/DeepanshuMishraa/bloodmail.git
cd bloodmail
./tools/run-macos.sh --setup
```

- **SSH clone:** `git clone git@github.com:DeepanshuMishraa/bloodmail.git`
- **Updating an existing checkout:** Quit the running app, then run `git pull --ff-only` followed by `./tools/run-macos.sh`. Keep your saved account connected when updating—Bloodmail can resume an unfinished import from an earlier build.
- **Rebuilding later:** After the first build, open `dist/Bloodmail.app` directly or rebuild with `./tools/run-macos.sh`.

### What `--setup` does

1. Installs missing [Blood 0.0.23](https://github.com/anomalyco/blood/releases/tag/v0.0.23) and [libsodium](https://formulae.brew.sh/formula/libsodium).
2. Checks the installed Clang for C23 `#embed` support and uses [Homebrew LLVM](https://formulae.brew.sh/formula/llvm) if needed.
3. Fetches the locked Blood HTML package from GitHub via `blood pkg fetch` (requires internet access on the first build; subsequent builds reuse the verified package cache).
4. Verifies the installer digest, bundles libraries, signs locally, verifies the signature, and checks that the packaged executable can enumerate MCP tools. Nothing is notarized or uploaded.

## Keep the same Mac identity across updates

After upgrading from a previous ad hoc build, quit Bloodmail and run `./tools/run-macos.sh --setup` once.

- The packager reuses **Bloodmail Local Development** or creates a self-signed code-signing certificate and a non-exportable key in your user Keychain, preauthorizing `/usr/bin/codesign` for that key.
- The bundle identifier and Google credential service both remain `com.bloodmail.desktop`. Subsequent `./tools/run-macos.sh` builds verify the same signing identity. Nothing is added to the system trust store.
- macOS may request access once for the signing key and once for the existing Google credential after this change. Check the app and item names before allowing persistent access, and use **Always Allow** only for your own trusted build. Keep the existing credential so you retain your encrypted cache. ([Apple Technical Note TN2206](https://developer.apple.com/library/archive/technotes/tn2206/_index.html) explains how Keychain recognizes an updated app.)

### Custom or ad hoc signing

- Export `BLOODMAIL_SIGN_IDENTITY` with an exact certificate name or fingerprint for each build to use an existing certificate.
- Set `BLOODMAIL_SIGN_IDENTITY=-` for an ad hoc build that skips certificate setup (this mode can prompt for Keychain access again after a rebuild). Without a local identity, a plain build also uses ad hoc signing and prints a warning.

## Offline demo mode

On the welcome screen, choose **Try demo** or press **D**. No sign-in is needed. Explore sample mail and events, try a reply or change settings. Nothing is sent. Choose **Exit demo** in the title bar or press **Esc** in the unfiltered inbox to discard demo changes and return to setup.

You can also start directly in a standalone demo with `--demo`. For example, on Mac:

```sh
./tools/run-macos.sh --demo
```

To return from the standalone demo, quit it and open the app normally.

## Platform experience and macOS polish

The horizontal tabs, collapsible sidebar, Allo, and Geist Mono are shared across hosts. On macOS, Bloodmail integrates deeply with native system features:

- **Vibrancy and Liquid Glass:** The sidebar and tab strip use native vibrancy; window controls, toolbar, and transient menus use Liquid Glass when available. Reading and writing surfaces filter more of the desktop color. System **Reduce Transparency**, **Increase Contrast**, or Bloodmail's opaque setting switch off the translucent background.
- The avatar beside the window controls opens the account picker and shows connection status on hover. Use the sidebar toggle beside the tabs to collapse the sidebar. With multiple accounts, swipe horizontally in the sidebar or click a dot at the bottom to switch.

- **Reduce motion:** **Settings → General → Reduce motion** keeps the welcome artwork still and makes tabs, the sidebar, menus, switches, and the composer change instantly. Bloodmail also follows macOS's [Reduce Motion setting](https://developer.apple.com/documentation/appkit/nsworkspace/accessibilitydisplayshouldreducemotion).
- **Haptic feedback:** On a compatible Mac trackpad, you'll feel a light tap when switching accounts, starring a message, docking the composer, attaching files, or snapping a calendar event into place—plus spaced ticks when dragging a window edge to resize. Disable via **Settings → General → Haptic feedback** for all accounts on this Mac.

---

**Next:** [Explore workflows and shortcuts →](workflows.md)
