# Testing this build

## Mac smoke test

Run [the Mac setup](../README.md#run-on-your-mac) first. Use sample data to try the interface. Use a test Google account for provider changes.

1. With the window over a colorful background, toggle light and dark mode and Reduce Transparency. Open the account and message menus. Check text contrast, the window buttons, the selected tab, popover placement and keyboard focus.
2. Press **⌘K**, search for `files from Priya` and open a match. Try reply, start another draft with **⌘N**, switch to Calendar, and return to the draft. Check that the insertion point, text and attachments remain usable.
3. In Calendar, jump with **G**, select a block by dragging, then change the start across midnight. Check the duration and undo it. In week view click a striped delivery slot for the tracking card.
4. Sign in, quit and relaunch. Check the profile and contact photos. Test receiving a direct authenticated meeting request from another account. Check that it appears once without reading the email. Compare the time zone, status and source message. Try a reschedule and cancellation. Check Google’s own event before enabling optional private copies.
5. Send an email to your test account, exercise the undo window and verify that the final message arrives once. Confirm labels, attachments and changes from Gmail on another device. For any failure record the app version, macOS version, action and expected result. Redact email addresses, message bodies, keys and client files.

## Verify first-run package setup

A fresh checkout can still use a previously verified HTML package. On a Mac with the toolchain installed, test the packaging script with an empty package cache and then reuse that cache offline. Both builds should verify the dependency and leave the lockfile unchanged.

```sh
(
    set -eu
    scratch=$(mktemp -d "${TMPDIR:-/tmp}/bloodmail-test.XXXXXXXX")
    trap 'rm -rf "$scratch"' EXIT
    export BLOOD_PKG_CACHE="$scratch/packages"
    cp package.lock "$scratch/original.lock"
    ./tools/package-macos.sh
    BLOOD_OFFLINE=1 GIT_ALLOW_PROTOCOL='' ./tools/package-macos.sh
    cmp package.lock "$scratch/original.lock"
)
```

## Reproduce the checks

Blood 0.0.23 is pinned. Use Clang 19 or newer with C23 `#embed`. For Linux packaging on Debian, install the compiler and native development tools, X11/XRender/Xext, FreeType, Xft, Fontconfig, HarfBuzz, libsodium, curl headers, mbedTLS, nghttp2 and zlib development packages. Install libsecret tools with a working Secret Service for saved sign-in, Zenity for file selection, libjpeg and libpng for contact pictures, and Xvfb, xdotool, xclip, libXdamage, Python 3, CairoSVG, librsvg and D-Bus tools for the desktop tests.

```sh
blood pkg fetch
blood check
blood lint
blood test
python3 tools/app_icon.py --check
python3 tools/compile_assets.py --check
tools/package-linux.sh
export BLOODMAIL_BIN="$PWD/dist/Bloodmail/bloodmail"
BLOODMAIL_LONG_TESTS=1 python3 -m unittest discover -s tests -p '*.py'
python3 tools/measure.py --full-inbox --scale 2 --seconds 4 --hz 60
python3 tools/latency.py --full-inbox --scale 2 --samples 80
python3 tools/measure_sync.py --headers 512 --attachment-kib 6144 --download-kib 10240 --https compact --details --keyring
```

The provider suite uses simulated Google responses, a disposable home and local callback. The optional keyring test uses a private D-Bus session and a disposable GNOME keyring. The HTTPS measurement fetches Google’s public Gmail discovery document to load the real TLS stack. Its mailbox, uploads and downloads use synthetic data.

## Linux measurements

The stripped Linux package measured 3,291,544 bytes. A 512-message synthetic inbox at 2× scale in Xvfb reached 8,605,696 bytes of process RSS, with 0.0% inbox idle CPU and a highest one-second sample of 1.117% of one logical core during the tested interactions. The separate instrumented sync test reached 10,899,456 bytes of app RSS while signing in, synchronizing headers, reading, downloading 10 MiB and queuing a 6 MiB upload. The temporary credential helper reached 9,789,440 bytes separately. These figures exclude display-server and compositor memory. They are samples on one Linux VM.

The 10 MB maximum remains unmet in the connected workload. Large messages, native frameworks, font fallback and multiple network connections can add memory. macOS, real Windows hardware and live Google or carrier accounts need their own measurements. No side-by-side Gmail speed comparison has been established.
