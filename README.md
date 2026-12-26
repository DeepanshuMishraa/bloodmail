# Bloodmail

A private, macOS-first Gmail and Google Calendar client. [Blood](https://github.com/anomalyco/blood) handles the application, layout, mail, calendar and search. AppKit, Win32 and X11 provide the desktop hosts. This is a local testing build for one Google account.

![Bloodmail inbox with sample messages and connected tabs](docs/bloodmail-home.png)

## Run on your Mac

Use a native Terminal on an Apple Silicon Mac with macOS 15 or later, [Homebrew](https://brew.sh) and the Xcode command line tools. If needed, run `xcode-select --install` first and wait for the installer to finish. Use an account with access to this private repository.

```sh
gh repo clone DeepanshuMishraa/bloodmail
cd bloodmail
./tools/run-macos.sh --setup
```

If you use Git over SSH, the equivalent clone command is `git clone git@github.com:DeepanshuMishraa/bloodmail.git`. From an existing checkout, quit the previous build and run `git pull --ff-only`, then `./tools/run-macos.sh --setup`.

The setup flag installs missing [Blood 0.0.23](https://github.com/anomalyco/blood/releases/tag/v0.0.23) and [libsodium](https://formulae.brew.sh/formula/libsodium). It checks the installed Clang for C23 `#embed` support and uses [Homebrew LLVM](https://formulae.brew.sh/formula/llvm) if needed. The build script checks the installer digest, bundles the library, signs locally, verifies the signature and checks that the packaged executable can enumerate MCP tools. Nothing is notarized or uploaded. After the first build, open `dist/Bloodmail.app` directly. Rebuild with `./tools/run-macos.sh`.

The first build needs internet access to fetch the locked Blood HTML package from GitHub. All three packaging scripts run `blood pkg fetch` before compilation. Subsequent builds reuse the verified package cache.

**First launch opens a sample inbox.** You can try it before signing in. For a session completely isolated from a connected account, quit Bloodmail and run `open -n dist/Bloodmail.app --args --demo`. Quit the demo before launching normally to connect Google. The original horizontal tabs, collapsible sidebar, Allo and Geist Mono are shared across hosts. macOS uses native vibrancy with Liquid Glass on supported systems. Reduce Transparency and the app’s appearance settings control the fallback.

Only the circular avatar opens the account menu in the title bar. The empty space beside it drags the window. **Settings → General → Reduce motion** makes tabs, the sidebar, menus, switches and the composer change instantly. The app also follows the Mac’s [Reduce Motion setting](https://developer.apple.com/documentation/appkit/nsworkspace/accessibilitydisplayshouldreducemotion).

## Connect Gmail and Calendar

This private build needs a [Google OAuth desktop client](https://developers.google.com/identity/protocols/oauth2/native-app). No shared Google credentials ship in the repository.

1. Choose a [Google Cloud project](https://console.cloud.google.com/projectselector2/home/dashboard). Enable the [Gmail API](https://console.cloud.google.com/apis/library/gmail.googleapis.com) and [Google Calendar API](https://console.cloud.google.com/apis/library/calendar-json.googleapis.com). Enable the [People API](https://console.cloud.google.com/apis/library/people.googleapis.com) for Google contact photos.
2. Configure [Google Auth Platform](https://console.cloud.google.com/auth/overview) in that project. For an external app in Testing, add the Gmail address you will use under **Audience → Test users**. Under **Clients**, create a **Desktop app** OAuth client and download its JSON. Keep it outside this checkout.
3. In Bloodmail, click the top-left account avatar, select **Connect Gmail → Choose client JSON**, and open that file. Leave **Show profile photos from Google Contacts** checked for contact images. Click **Sign in with Google** and finish in the system browser.
4. After authorization, check your account photo and email address. Use **⌘2** to view Calendar. If Google refuses access, verify the project, test user and API choices. A managed Workspace account may need administrator approval. Reconnect if Google expires the testing grant.

Google permissions cover sign-in, email, profile, Gmail modify, calendar events, and the read-only calendar list. Contacts and other contacts are optional read-only permissions. The desktop uses PKCE and a temporary loopback callback. Credentials use Keychain on Mac, Secret Service on Linux and Credential Manager on Windows. Local snapshots, staged files, portraits and pending mail use encrypted storage. The Mac data directory is `~/Library/Application Support/Bloodmail`. Sign out from the account menu to clear the local account. Resolve unsent drafts and queued mail first.

## Try the main workflows

| In the app | What to try |
| --- | --- |
| Tabs | Use **×** to close a tab without switching to it. Press **⌘W** to dismiss the frontmost panel or close the active view. You’ll be asked before discarding edits. Use **+**, **⌘1** or **⌘2** to reopen Mail or Calendar. The last mailbox stays open. **⇧⌘W** closes the window. |
| Inbox | Collapse with **⌘B**, refresh with **⌘R**, right-click a message, click sender avatars to select, then label, archive, star or undo. Open a thread and use **[** and **]** to move between messages. |
| Find | **⌘K** searches cached mail, deliveries and calendar data. Try `what needs a reply?` or `when am I free tomorrow?`. Use **⌘Return** for a full Gmail search. |
| Compose | **N** creates a message. **R** replies, **Shift R** replies to everyone, **F** forwards. Add a file, insert a free time, save a draft with **⌘S** or open a second tab with **⌘N**. Regular sends have an eight-second undo window. |
| Calendar | **⌘2** opens Calendar. **D**, **W**, **M**, **A** switch views. **G** opens the date picker. Drag to select, move or resize a block. Review before saving. From an invitation, view the event and respond when available. |
| Deliveries | Click a striped delivery slot to inspect the items, progress, delivery window and source mail. **T** opens tracking details. |
| Review and subscriptions | **⌘3** shows follow-ups, later items, possible junk and agent proposals. Review local classifications and give sender feedback. Select eligible one-click lists in **Subscriptions**, then confirm the batch. |
| Settings | **⌘,** opens settings. Choose density, theme, privacy, calendar reminders, signature and agent access. **?** shows shortcuts. Windows and Linux use Ctrl for these Command shortcuts. |

![A sample delivery window in the native week view](docs/bloodmail-calendar.png)

## What syncs

- [Events from Gmail](docs/events-from-gmail.md) appear locally for eligible verified invitations and confirmed bookings, even when unread. Google events take precedence. Proposals can be reviewed in an editor. Saving private Google copies of missing direct invitations is optional. Automatic capture does not RSVP.
- [Account and sender photos](docs/profile-photos.md) use the Google profile, saved and other contacts, an encrypted thumbnail cache and bundled brand marks. Public lookups are off by default. Initials remain when no trusted picture is available.
- [Live Gmail updates](docs/live-mail.md) use Gmail history by default. Configure a dedicated Pub/Sub subscription for push. Calendar refreshes on its own schedule and when the requested view needs data. **⌘R** refreshes manually.
- [Tracking, privacy and MCP](docs/integrations.md) covers supported carriers, Gmail updates, optional Shippo checks, local agent tools and approvals. No AI service receives the mailbox by default.

Scheduled mail, snoozes, reminders and background checks run on this device. Keep the app open and your Mac awake for timed sends. Missed sends wait for review. The cache keeps up to 512 headers and a bounded set of bodies. Mail is displayed as inert text with remote content blocked. Use **Open in Gmail** for original HTML, unsupported messages or larger files. This is a private test build. Start with a test account before relying on it for important mail.

## Build and verification

For direct Blood commands, run `blood pkg fetch` from the repository root first, then `blood test`, `blood check` and `blood lint`. See [testing and footprint](docs/testing.md) for native integration tests and measurement boundaries. Keep the private [Glyphwork Solid assets](assets/glyphwork) and builds in this project. Never commit mailbox exports, tokens or client files.

- **macOS** — `tools/package-macos.sh` builds the app without launching or installing dependencies.
- **Linux** — `tools/package-linux.sh` produces `dist/Bloodmail/bloodmail` for X11 or XWayland. The package uses [curl](https://curl.se/) and a small [FreeType](https://freetype.org) build for the embedded faces. The build verifies both source archives against pinned SHA-256 digests and ships the licenses. Portions of this software are copyright © 2026 The FreeType Project (https://freetype.org). All rights reserved.
- **Windows** — run `.\tools\package-windows.ps1` in a Windows developer shell with Blood, Clang and the Windows SDK. The output is `dist\Bloodmail.exe`.
