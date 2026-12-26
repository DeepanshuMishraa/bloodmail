# Testing this build

## Mac smoke test

Run [the Mac setup](../README.md#run-on-your-mac) with a test Google Desktop client in `.env`. On first launch, check that only the welcome screen appears. Try **Tab**, **Shift-Tab**, the appearance button and **Privacy & permissions**. Disable contact photos before continuing, cancel in the browser, then try again. Confirm the inbox stays hidden until the account’s initial Gmail sync finishes. Quit during sync, relaunch and check that progress resumes from the saved checkpoint. Sign out after testing and relaunch to verify the welcome screen returns.

For the sample-specific checks below, run `./tools/run-macos.sh --demo` separately. Quit the demo before connecting a test account.

1. Hover the account avatar and its surroundings. Only the portrait should highlight. Drag the adjacent blank space to move the window. Check that the top-right toolbar has rounded corners, crisp icons, and four separate hover targets. Press **⌘R** and check that the refresh icon turns once and stops.
2. Open two drafts. Type in both. Use the first tab’s **×** and cancel at the prompt. Confirm that the second draft still has its text, selection and undo history. Use **⌘W** to close the current draft. Close Calendar, then use **⌘2** to reopen it. Repeat with a narrow window and the draft overflow menu.
3. Switch between Mail and Calendar and press **⌘B** twice in Mail, changing direction before the sidebar settles. Enable **Reduce motion** in General and try again. With macOS Reduce Motion enabled, General should show that the system controls it. No animation should continue after the controls settle.
4. With the window over a colorful background, toggle light and dark mode and Reduce Transparency. Open the account and message menus. Check text contrast, the selected tab, popover placement and keyboard focus. The native close, minimize and zoom controls should sit in one capsule and align with the avatar and toolbar icons. Verify the hover glyphs and zoom menu, enter and exit full screen, then move the window across displays. The capsule should follow the buttons without blocking clicks, doubling up or staying behind in full screen. Check **Increase contrast** separately.
5. Press **⌘K**, search for `files from Priya` and open a match. Try reply, start another draft with **⌘N**, switch to Calendar, and return to the draft. Check that the insertion point, text and attachments remain usable.
6. In Calendar, browse a different month using the small arrows, select a date and switch between Day, Week, Month and Agenda in the top-right menu. Toggle each source in the sidebar and check it independently. Click a striped delivery slot for the tracking card.
7. Drag across a free hour. Check the preview while changing the start across midnight, then undo the change. Add participants and, if available, Google Meet. Choose **Cancel** at the notification prompt and verify that the event has not been published.
8. Sign in, quit and relaunch. Check the profile and contact photos. Test receiving a direct authenticated meeting request from another account. Check that it appears once without reading the email. Compare the time zone, status and source message. Try a reschedule and cancellation. Check Google’s own event before enabling optional private copies.
9. Send an email to your test account, exercise the undo window and verify that the final message arrives once. Confirm labels, attachments and changes from Gmail on another device. For any failure record the app version, macOS version, action and expected result. Redact email addresses, message bodies, keys and credentials.

## Mail pagination

After building on Mac, quit Bloodmail and run `open -n dist/Bloodmail.app --args --demo --full-inbox` from the repository root. This opens a 512-message sample mailbox offline.

1. Scroll to the bottom. Check that the last row is fully visible and that the range beside the filters stays put. Click the right chevron, press **[** to return, then click the range and jump to the last page. Check the range and the disabled arrow at each end.
2. Select all on one page, turn the page and confirm the selection clears. Switch to Calendar and back. The mailbox should keep its page. Open Drafts and check that the pager disappears.
3. Repeat with a narrow window, Reduce Motion and Reduce Transparency. The current page should stay legible in both themes. Press **⌘G**, enter a valid page and press Return. Test an out-of-range value and Escape.
4. Quit the demo. In a connected mailbox with more than 35 messages, test the next page, a label, unread mail and a Gmail search. Normal mailbox pages should change while offline. A full Gmail search can only advance to a known cursor. Check that editing the query starts over and that returning from a thread keeps your page.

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
python3 tools/measure.py --welcome --scale 2 --seconds 5 --hz 60
python3 tools/measure.py --full-inbox --scale 2 --seconds 4 --hz 60
python3 tools/latency.py --full-inbox --scale 2 --samples 80
python3 tools/measure_sync.py --headers 512 --attachment-kib 6144 --download-kib 10240 --https compact --details --keyring
```

The desktop tests use XDamage to count actual paints during transitions and at rest. The Mac display list test runs with Apple Foundation or GNUstep and verifies which controls need redrawing. Checking the native glass material requires a Mac.

The provider suite uses simulated Google responses, a disposable home and local callback. The optional keyring test uses a private D-Bus session and a disposable GNOME keyring. The HTTPS measurement fetches Google’s public Gmail discovery document to load the real TLS stack. Its mailbox, uploads and downloads use synthetic data.

## Linux measurements

The stripped executable measured 3,602,216 bytes. In a 1140 × 708 logical window at 2× scale in Xvfb, the welcome screen used 7,557,120 bytes of process RSS and the permissions view used 7,630,848 bytes. Neither view used measurable CPU during its five-second idle sample. Each animation had finished before sampling began. The X11 client lets the OS reclaim the source artwork once the display server has copied it.

With animations on, a synthetic 512-message inbox at 2× scale reached 8,613,888 bytes of process RSS across the replay. The idle inbox used 0.0% CPU. The highest one-second sample during the 60-inputs-per-second replay was 1.71% of one logical core. The sampled pixel changed after a median of 2.98 ms for opening a message, 2.89 ms for Calendar and 9.81 ms for Quick Find over 80 samples per action. These timings measure the response at one point on the test display. They exclude the rest of each animation and any Google network round trip.

The separate instrumented sync test reached 10,805,248 bytes of app RSS while signing in, synchronizing headers, reading, downloading 10 MiB and queuing a 6 MiB upload. The temporary credential helper reached 9,572,352 bytes separately. These figures exclude display-server and compositor memory. They are samples on one Linux VM.

The 10 MB maximum remains unmet in the connected workload. Large messages, native frameworks, font fallback and multiple network connections can add memory. macOS, real Windows hardware and live Google or carrier accounts need their own measurements. No side-by-side Gmail speed comparison has been established.
