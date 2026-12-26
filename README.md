# Bloodmail

A private, macOS-first Gmail and Google Calendar client. [Blood](https://github.com/anomalyco/blood) handles the application, layout, mail, calendar and search. AppKit, Win32 and X11 provide the desktop hosts. This is a local testing build for one Google account.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/bloodmail-welcome.png">
  <img src="docs/bloodmail-welcome-light.png" alt="Bloodmail welcome screen with Ruby and Continue with Google">
</picture>

**Opening a configured app?** Choose **Continue with Google**, authorize access in your browser and return to Bloodmail. **Privacy & permissions** lets you turn off Google contact photos before connecting. On the next launch, your saved account opens directly.

**Building your own copy?** [Set up a Google Desktop app](#configure-google-once-for-your-build) and put the two values in the repository’s root `.env` before building. Everyone using that build can sign in with their own authorized Google account.

## Run on your Mac

Use a native Terminal on an Apple Silicon Mac with macOS 15 or later, [Homebrew](https://brew.sh) and the Xcode command line tools. If needed, run `xcode-select --install` first and wait for the installer to finish. Use an account with access to this private repository.

```sh
gh repo clone DeepanshuMishraa/bloodmail
cd bloodmail
cp -n .env.example .env
chmod 600 .env
open -e .env
# Save your Google client ID and secret before running this line.
./tools/run-macos.sh --setup
```

If you use Git over SSH, the equivalent clone command is `git clone git@github.com:DeepanshuMishraa/bloodmail.git`. From an existing checkout, quit the previous app and run `git pull --ff-only`. Use the same steps above starting at `cp -n`. The copy leaves an existing `.env` intact.

The setup flag installs missing [Blood 0.0.23](https://github.com/anomalyco/blood/releases/tag/v0.0.23) and [libsodium](https://formulae.brew.sh/formula/libsodium). It checks the installed Clang for C23 `#embed` support and uses [Homebrew LLVM](https://formulae.brew.sh/formula/llvm) if needed. The build script checks the installer digest, bundles the library, signs locally, verifies the signature and checks that the packaged executable can enumerate MCP tools. Nothing is notarized or uploaded. After the first build, open `dist/Bloodmail.app` directly. Rebuild with `./tools/run-macos.sh`.

The first build needs internet access to fetch the locked Blood HTML package from GitHub. All three packaging scripts run `blood pkg fetch` before compilation. Subsequent builds reuse the verified package cache.

Sample mail and events are available only in the isolated offline demo. Quit the normal app and run `./tools/run-macos.sh --demo` to try it. To return to your account, quit the demo and open the app normally. The original horizontal tabs, collapsible sidebar, Allo and Geist Mono are shared across hosts. On Mac the sidebar and tab strip use native vibrancy. Window controls, toolbar and transient menus use Liquid Glass when available. Reading and writing surfaces filter more of the desktop color. Reduce Transparency, Increase Contrast or the app’s opaque setting switch off the translucent background.

Only the circular avatar opens the account menu in the title bar. The empty space beside it drags the window. **Settings → General → Reduce motion** makes tabs, the sidebar, menus, switches and the composer change instantly. The app also follows the Mac’s [Reduce Motion setting](https://developer.apple.com/documentation/appkit/nsworkspace/accessibilitydisplayshouldreducemotion).

## Configure Google once for your build

1. Choose a [Google Cloud project](https://console.cloud.google.com/projectselector2/home/dashboard) and enable the [Gmail API](https://console.cloud.google.com/apis/library/gmail.googleapis.com), [Google Calendar API](https://console.cloud.google.com/apis/library/calendar-json.googleapis.com) and [People API](https://console.cloud.google.com/apis/library/people.googleapis.com) for contact photos.
2. Open [Google Auth Platform](https://console.cloud.google.com/auth/overview) in that project. Choose **Get started** if prompted. Supply the app name, support email and developer contact email, then choose your audience. For an external app in Testing, add each Gmail address you intend to use under [Audience → Test users](https://console.cloud.google.com/auth/audience).
3. In [Data Access](https://console.cloud.google.com/auth/scopes), add the [Google scopes](https://developers.google.com/identity/protocols/oauth2/scopes) listed below. The profile and email entries may appear as `userinfo.profile` and `userinfo.email`.
4. Under [Clients](https://console.cloud.google.com/auth/clients), create a **Desktop app** named Bloodmail. Copy its client ID and client secret from the creation dialog into the two lines in `.env` alongside `package.blood`. Use a [desktop OAuth client](https://developers.google.com/identity/protocols/oauth2/native-app) so the app can use a temporary loopback port and PKCE.
5. Quit Bloodmail and rebuild with `./tools/run-macos.sh --setup` the first time, or `./tools/run-macos.sh` after that. The terminal prints **Google sign-in configured from .env** on success. A changed value takes effect after a rebuild. If you change the client ID, sign out of the old account and sign in again.

```dotenv
GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=your-desktop-client-secret
```

| Feature | Scopes used by Bloodmail |
| --- | --- |
| Sign-in and account photo | `openid`, `email`, `profile` |
| Read, organize and send mail | `https://www.googleapis.com/auth/gmail.modify` |
| View calendars and manage events | `https://www.googleapis.com/auth/calendar.calendarlist.readonly`, `https://www.googleapis.com/auth/calendar.events` |
| Optional sender photos | `https://www.googleapis.com/auth/contacts.readonly`, `https://www.googleapis.com/auth/contacts.other.readonly` |
| Optional [Pub/Sub setup](docs/live-mail.md) only | `https://www.googleapis.com/auth/pubsub` |

The packaging scripts use Python 3 and read only these two keys from `.env`. A missing file is initialized from [.env.example](.env.example). Blank values leave Google sign-in unavailable. Incomplete or invalid pairs stop the build. Git ignores `.env`. **Desktop credentials can be recovered from a distributed app.** Use a dedicated Desktop app client. Keep web app secrets, service account keys and user tokens out of these fields. Review [Google’s verification requirements](https://developers.google.com/workspace/gmail/api/auth/scopes) before expanding beyond private testing.

Sign-in runs in your default browser. If you cancel there or close the tab, use **Cancel sign-in** or **Escape** in Bloodmail. If Google refuses access, check the project, API settings and test user list. Managed accounts may require administrator approval.

A saved account uses Keychain on Mac, Secret Service on Linux or Credential Manager on Windows. Local snapshots, staged files, portraits and pending mail use encrypted storage. The Mac data directory is `~/Library/Application Support/Bloodmail`. Sign out from the account menu to clear the local account and return to the welcome screen. Resolve unsent drafts and queued mail first.

## Try the main workflows

![Bloodmail inbox in the offline demo](docs/bloodmail-home.png)

| In the app | What to try |
| --- | --- |
| Tabs | Use **×** to close a tab without switching to it. Press **⌘W** to dismiss the frontmost panel or close the active view. You’ll be asked before discarding edits. Use **+**, **⌘1** or **⌘2** to reopen Mail or Calendar. The last mailbox stays open. **⇧⌘W** closes the window. |
| Inbox | Collapse with **⌘B**, refresh with **⌘R**, right-click a message, click sender avatars to select, then label, archive, star or undo. Open a thread and use **[** and **]** to move between messages. |
| Pages | Use the arrows or **[** and **]** to change pages. Click the range or press **⌘G** to jump to a page. Mailbox pages and labels open locally after the first sync. Full Gmail searches can still request additional results. **⌘A** selects only the current page. |
| Find | **⌘K** searches cached mail, deliveries and calendar data. Try `what needs a reply?` or `when am I free tomorrow?`. Use **⌘Return** for a full Gmail search. |
| Compose | Press **N** and type an address or pick a recent contact. On a blank To line, use **⌘1–5** on Mac or **Alt 1–5** on Linux and Windows for the displayed contacts. Type a subject and press **Return** to start a new conversation. Use **↓** and **Return** to continue a suggested thread with the recipients you chose. |
| Write and reply | **R** replies, **Shift R** replies to everyone, **F** forwards. Expand a reply to focus on writing. Insert a free time, add a file with **⇧⌘A**, save a draft with **⌘S** or open a second tab with **⌘N**. Regular sends have an eight-second undo window. |
| Calendar | **⌘2** opens Calendar. Pick a date in the sidebar, toggle individual Google calendars or hide Deliveries and From Gmail. On smaller screens the sidebar button opens the calendar list. Use the view menu or **D**, **W**, **M**, **A** to switch views. **G** opens the date picker. Drag to select, move or resize a block. Review before saving. From an invitation, view the event and respond when available. |
| Events | On wider screens, the editor previews dates, times and all-day events next to the calendar. Add guests by email, pick a reminder or repeat interval, and choose **Add Google Meet** on supported calendars. Guest notifications require confirmation. |
| Deliveries | Click a striped delivery slot to inspect the items, progress, delivery window and source mail. **T** opens tracking details. |
| Review and subscriptions | **⌘3** shows follow-ups, later items, possible junk and agent proposals. Review local classifications and give sender feedback. Select eligible one-click lists in **Subscriptions**, then confirm the batch. |
| Settings | **⌘,** opens settings. Choose density, theme, privacy, calendar reminders, signature and agent access. **?** shows shortcuts. Windows and Linux use Ctrl for these Command shortcuts. |

![A sample delivery window in the native week view](docs/bloodmail-calendar.png)

## What syncs

- [Events from Gmail](docs/events-from-gmail.md) appear locally for eligible verified invitations and confirmed bookings, even when unread. Google events take precedence. Proposals can be reviewed in an editor. Saving private Google copies of missing direct invitations is optional. Automatic capture does not RSVP.
- [Account and sender photos](docs/profile-photos.md) use the Google profile, saved and other contacts, an encrypted thumbnail cache and bundled brand marks. Public lookups are off by default. Initials remain when no trusted picture is available.
- [Live Gmail updates](docs/live-mail.md) use Gmail history by default. Configure a dedicated Pub/Sub subscription for push. Calendar refreshes on its own schedule and when the requested view needs data. **⌘R** refreshes manually.
- [Tracking, privacy and MCP](docs/integrations.md) covers supported carriers, Gmail updates, optional Shippo checks, local agent tools and approvals. No AI service receives the mailbox by default.

Scheduled mail, snoozes, reminders and background checks run on this device. Keep the app open and your Mac awake for timed sends. Missed sends wait for review. First sign-in syncs all Gmail folders, including Sent, Drafts, Spam and Trash, before opening the mailbox. The first run after upgrading also builds this index. Large accounts take longer and Gmail may pause requests. You can quit and resume from the last encrypted checkpoint. Bloodmail keeps up to 512 headers in the working set, with the full index, header blocks and supported message bodies encrypted on disk by default. New arrivals are cached with their bodies, while changes to labels on existing messages request only metadata. Separate attachments download on demand. With the cache off or a session-only login, the app holds the folder index and headers for this session and fetches bodies when needed. A message over the 16 MiB response limit may have only a header. The native reader keeps headings, emphasis, links and photos. **Show images** allows anonymous HTTPS image requests for the open message after confirmation. Use **Open in Gmail** for original HTML, unsupported messages or larger files. This is a private test build. Start with a test account before relying on it for important mail.

## Build and verification

Use the packaging scripts to build from `.env`. A direct `blood build` uses the empty source defaults and accepts `BLOODMAIL_CLIENT_ID` and `BLOODMAIL_CLIENT_SECRET` from the process environment at launch. For direct Blood commands, run `blood pkg fetch` from the repository root first, then `blood test`, `blood check` and `blood lint`. See [testing and footprint](docs/testing.md) for native integration tests and measurement boundaries. Keep the private [Glyphwork Solid assets](assets/glyphwork) and builds in this project. Never commit mailbox exports, tokens or credentials.

- **macOS** — `tools/package-macos.sh` builds the app without launching or installing dependencies.
- **Linux** — `tools/package-linux.sh` produces `dist/Bloodmail/bloodmail` for X11 or XWayland. The package uses [curl](https://curl.se/) and a small [FreeType](https://freetype.org) build for the embedded faces. The build verifies both source archives against pinned SHA-256 digests and ships the licenses. Portions of this software are copyright © 2026 The FreeType Project (https://freetype.org). All rights reserved.
- **Windows** — run `.\tools\package-windows.ps1` in a Windows developer shell with Blood, Clang, Python 3 on PATH as `python`, and the Windows SDK. The output is `dist\Bloodmail.exe`.
