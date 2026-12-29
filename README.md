# Bloodmail

A private, macOS-first Gmail and Google Calendar client. [Blood](https://github.com/anomalyco/blood) handles the application, layout, mail, calendar and search. AppKit, Win32 and X11 provide the desktop hosts. Keep multiple Google accounts signed in on one device and [switch mailboxes](#multiple-google-accounts) from the sidebar.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/bloodmail-welcome.png">
  <img src="docs/bloodmail-welcome-light.png" alt="The Bloodmail welcome screen with Ruby, four liquid corners and Use your own OAuth client">
</picture>

**First launch** — Choose **Use your own OAuth client**. Follow the [Google setup guide](#use-your-own-google-client) and save your desktop client. No shared Google credentials ship with Bloodmail. **Continue with Google** appears once you save the setup. **Privacy & permissions** lets you review the [Privacy Policy](https://bloodmail.dipxsy.app/privacy) and [Terms of Service](https://bloodmail.dipxsy.app/terms) and adjust Contacts access. Your inbox opens while [older mail syncs in the background](#what-syncs).

## Run on your Mac

Use a native Terminal on an Apple Silicon Mac with macOS 15 or later, [Homebrew](https://brew.sh) and the Xcode command line tools. If needed, run `xcode-select --install` first and wait for the installer to finish. Use an account with access to this private repository.

```sh
gh repo clone DeepanshuMishraa/bloodmail
cd bloodmail
./tools/run-macos.sh --setup
```

If you use Git over SSH, the equivalent clone command is `git clone git@github.com:DeepanshuMishraa/bloodmail.git`. For an existing checkout, quit the previous app and run `git pull --ff-only` followed by `./tools/run-macos.sh`. Keep your saved account connected when updating. Bloodmail can resume an unfinished import from an earlier build.

The setup flag installs missing [Blood 0.0.23](https://github.com/anomalyco/blood/releases/tag/v0.0.23) and [libsodium](https://formulae.brew.sh/formula/libsodium). It checks the installed Clang for C23 `#embed` support and uses [Homebrew LLVM](https://formulae.brew.sh/formula/llvm) if needed. The build script checks the installer digest, bundles the library, signs locally, verifies the signature and checks that the packaged executable can enumerate MCP tools. Nothing is notarized or uploaded. After the first build, open `dist/Bloodmail.app` directly. Rebuild with `./tools/run-macos.sh`.

### Keep the same Mac identity across updates

After upgrading from a previous ad hoc build, quit Bloodmail and run `./tools/run-macos.sh --setup` once. The packager reuses **Bloodmail Local Development** or creates a self-signed code-signing certificate and a non-exportable key in your user Keychain. It preauthorizes `/usr/bin/codesign` for that key. The bundle and Google credential service both remain `com.bloodmail.desktop`. Subsequent `./tools/run-macos.sh` builds verify the same signing identity. Nothing is added to the system trust store.

macOS may request access once for the signing key and once for the existing Google credential after this change. Check the app and item names before allowing persistent access. Use **Always Allow** only for your own trusted build. Keep the existing credential so you retain your encrypted cache. [Apple explains how Keychain recognizes an updated app](https://developer.apple.com/library/archive/technotes/tn2206/_index.html).

To choose an existing certificate instead, export `BLOODMAIL_SIGN_IDENTITY` with its exact name or fingerprint for each build. Set it to `-` for an ad hoc build that skips certificate setup. This mode can prompt again after a rebuild. Without a local identity, a plain build also uses ad hoc signing and prints a warning.

The first build needs internet access to fetch the locked Blood HTML package from GitHub. All three packaging scripts run `blood pkg fetch` before compilation. Subsequent builds reuse the verified package cache.

Sample mail and events are available only in the isolated offline demo. Quit the normal app and run `./tools/run-macos.sh --demo` to try it. To return to your account, quit the demo and open the app normally. The original horizontal tabs, collapsible sidebar, Allo and Geist Mono are shared across hosts. On Mac the sidebar and tab strip use native vibrancy. Window controls, toolbar and transient menus use Liquid Glass when available. Reading and writing surfaces filter more of the desktop color. Reduce Transparency, Increase Contrast or the app’s opaque setting switch off the translucent background.

The sidebar button sits beside the window controls. Hover over your name or photo at the bottom of Mail or Calendar for connection status. Click it to switch accounts or open Settings. Switching between Inbox and Calendar keeps your place, including the scroll position in Agenda. **Settings → General → Reduce motion** keeps the welcome artwork still and makes tabs, the sidebar, menus, switches and the composer change instantly. The app also follows the Mac’s [Reduce Motion setting](https://developer.apple.com/documentation/appkit/nsworkspace/accessibilitydisplayshouldreducemotion).

On a compatible Mac trackpad, you’ll feel a light tap when you switch accounts, star a message, dock the composer, attach files or snap a calendar event into place. Drag a window edge for spaced ticks as you resize. **Settings → General → Haptic feedback** turns these off for all accounts on this Mac.

## Use your own Google client

Choose **Use your own OAuth client** to see four setup steps. Google creates a JSON file for your **Desktop app** in step 4. It contains the client ID and secret. Click **Choose JSON file**, drop the file onto the guide, or paste its contents. Review the client details before saving. If you already have the values, choose **Enter manually**. Bloodmail accepts Google's `installed` JSON format and uses its own Google endpoints, local callback and PKCE. Use a project you control. Keep the downloaded file private.

**Save client** returns you to the welcome screen without starting sign-in. Bloodmail keeps the client ID, optional secret and Contacts choice in macOS Keychain, Windows Credential Manager or Linux Secret Service. Your Google account login is stored separately. If saving fails, unlock the credential store and retry, or choose **For this session** to keep your client in memory until you quit.

**Continue with Google** uses the saved client after a restart or sign-out. Choose **Manage saved Google client** on the welcome screen to edit the setup. Save your edits before signing in again. To remove the device setup, choose **Forget client** before making any edits. This leaves any saved mail index intact.

To change only the client for a connected account, choose **Settings → Privacy → Google sign-in → Manage** and authorize the same Google account. Cancelling leaves the current account connected.

<details>
  <summary>See the four-step Google setup guide</summary>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/bloodmail-google-client.png">
    <img src="docs/bloodmail-google-client-light.png" alt="Four steps in Google Cloud, with a choice between Google’s JSON file and manual entry">
  </picture>
</details>

### Create a Google client

The in-app guide links directly to the following steps. Bloodmail automatically requests [the required scopes](#google-oauth-scopes), adjusted for Contacts and optional [Pub/Sub](docs/live-mail.md). Each OAuth project has its own enabled APIs, audience and consent settings.

1. [Enable Gmail, Calendar and People together](https://console.cloud.google.com/flows/enableapi?apiid=gmail.googleapis.com,calendar-json.googleapis.com,people.googleapis.com) in one Google Cloud project. If you turn off Google Contacts, the guide leaves out People.
2. Open [Google Auth Platform](https://console.cloud.google.com/auth/overview) in that project. Choose **Get started** if prompted and enter the app name and contact details. If your audience is External and the app is in Testing, add your own addresses under [Audience → Test users](https://console.cloud.google.com/auth/audience). Google [expires these test authorizations after seven days](https://support.google.com/cloud/answer/15549945). You can authorize again with your saved client.
3. Choose **Copy scopes and open Data Access** in the guide. In [Data Access](https://console.cloud.google.com/auth/scopes), use **Add or remove scopes → Manually add scopes** to paste the list when needed. Save the changes.
4. In [Clients](https://console.cloud.google.com/auth/clients), create a [Desktop app](https://developers.google.com/identity/protocols/oauth2/native-app) and download its JSON. Import it in Bloodmail. Web clients, API keys and service accounts cannot be used for desktop sign-in.

### Upgrading from a shared client

Mailboxes previously connected through a client bundled in a build pause sync until you supply your own client. Choose the original Google account when reconnecting. Bloodmail keeps the local mail index, account settings and drafts. Accounts already using a personal client keep their existing sign-in.

### Google OAuth scopes

Open [Data Access](https://console.cloud.google.com/auth/scopes) → **Add or remove scopes**. For the default setup with Google Contacts, paste these eight entries into [Manually add scopes](https://support.google.com/cloud/answer/15549135?hl=en). Choose **Add to table**, **Update** and **Save**. Google may have selected the first three already.

```text
openid
https://www.googleapis.com/auth/userinfo.email
https://www.googleapis.com/auth/userinfo.profile
https://mail.google.com/
https://www.googleapis.com/auth/calendar.calendarlist.readonly
https://www.googleapis.com/auth/calendar.events
https://www.googleapis.com/auth/contacts.readonly
https://www.googleapis.com/auth/contacts.other.readonly
```

- **Sign-in and profile photo.** The app requests `openid`, `email` and `profile`. The console uses the full `userinfo` URLs for the last two.
- **[Gmail](https://developers.google.com/workspace/gmail/imap/xoauth2-protocol).** One sign-in requests `https://mail.google.com/` for the Gmail API and IMAP. This restricted permission includes permanent deletion. Bloodmail’s IMAP reader only lists folders and reads message IDs, headers and flags. Include the full scope and demonstrate the IMAP workflow in your verification submission.
- **[Calendar](https://developers.google.com/workspace/calendar/api/auth).** The two permissions list your calendars and let you view and edit their events.
- **Google Contacts.** The last two permissions cover saved contacts and [Other contacts](https://developers.google.com/people/api/rest/v1/otherContacts/list), which Google saves automatically from past interactions. If either is missing, enable the [People API](https://console.cloud.google.com/apis/library/people.googleapis.com) in the OAuth client’s project. Bloodmail requests only names, email addresses and photos to match senders and find recipients locally. To omit both, turn off **Privacy & permissions → Google Contacts** before sign-in. Your own profile photo still works. **Indexing contacts** runs alongside mail. With the offline cache enabled, the composer can use saved contacts on restart while Bloodmail resumes incomplete pages. Type a name or address to search, or use the chevrons to browse suggestions.
- **Optional push updates.** Add `https://www.googleapis.com/auth/pubsub` only if you configured a [Pub/Sub topic and pull subscription](docs/live-mail.md). Standard sync works without it.

### Bloodmail’s Google Auth Platform branding

| Field | Public address |
| --- | --- |
| Application home page | [https://bloodmail.dipxsy.app/](https://bloodmail.dipxsy.app/) |
| Application privacy policy link | [https://bloodmail.dipxsy.app/privacy](https://bloodmail.dipxsy.app/privacy) |
| Application terms of service link | [https://bloodmail.dipxsy.app/terms](https://bloodmail.dipxsy.app/terms) |

Use these links for the official Bloodmail project. In [Branding](https://console.cloud.google.com/auth/branding), add `dipxsy.app` to **Authorized domains** and confirm the project owner or editor has [verified ownership](https://support.google.com/cloud/answer/13807376?hl=en) in Search Console. Review the [privacy requirements](https://support.google.com/cloud/answer/13806988?hl=en) when app features or data handling change. These public links are separate from the desktop sign-in callback.

### Multiple Google accounts

1. Click your name or photo at the bottom of the sidebar and choose **Add account** to reuse the current client. The chevron beside it lets you use a different client for that account. Pick the other account in your browser. The current account stays connected if you cancel. If your Google project is in Testing, add each address as a test user.
2. Select a name to open its mailbox. A checkmark identifies the active account. The other rows show unread counts or a request to reconnect. Type a name or address to filter the list, use **↑** and **↓** to move, then press **Return**. You can also switch from the address at the top of Settings.
3. With multiple accounts, press **⌘1–9** to jump to a mailbox in saved order. Filtering the picker doesn’t renumber accounts. **⇧⌘M** opens the picker and **⇧⌘[** or **⇧⌘]** cycles through all accounts. Use **Ctrl** in place of **⌘** on Windows and Linux.
4. **⌘1–3** opens Inbox, Calendar or Review with one account. With multiple accounts use **⌥⌘1–3** on Mac or **Ctrl+Shift+1–3** elsewhere. Personalize these in **Settings → Keyboard shortcuts**. Quick Find keeps its own numbered filters.

Bloodmail reopens the last selected account. Each account has its own mail, calendar, contacts, drafts, attachments, settings, AI credentials and send queue. Switching saves unsent drafts locally. Pending changes and sends finish in the background under the account that started them. With offline caching on, the selected mailbox opens from its local index while Gmail catches up. You can keep using your existing account and index when you add a second login.

While Bloodmail runs, other accounts fetch recent Inbox mail and unread counts even with [new mail alerts](docs/live-mail.md#multiple-accounts) turned off. Queued sends get priority. An alert opens its original mailbox and message. Full indexing, calendar sync, AI processing and agent access follow the selected account. Check **Scheduled** in the sending account if the app was closed at send time or delivery could not be confirmed.

### Connecting and disconnecting

Sign-in runs in your default browser. If you cancel there or close the tab, use **Cancel sign-in** or **Escape** in Bloodmail. If Google refuses access, check the project, API settings and test user list. Managed accounts may require administrator approval.

Bloodmail uses Keychain on Mac, Secret Service on Linux or Credential Manager on Windows. The system vault protects the encrypted list of connected accounts. Each mailbox has a separate data key. The Mac data directory is `~/Library/Application Support/Bloodmail`.

**Sign out** affects the selected account only. It removes its saved login, provider keys, local drafts and send queue. Resolve unsent mail first. When the sign-out dialog offers to keep encrypted mail, you can reuse that index on your next verified sign-in. Choose **Remove data…** to erase the local mail too. Other connected accounts stay signed in. On the welcome screen, **Remove saved mail…** clears all signed-out mailboxes.

<details>
<summary>Check disk usage on a Mac</summary>

In Terminal, run the following to see all Bloodmail data on this Mac, including saved messages, drafts, attachments and photos.

```sh
du -sh "$HOME/Library/Application Support/Bloodmail"
```

Bloodmail stores the mailbox in encrypted files. For the mail cache and indexes alone across saved accounts, run

```sh
find "$HOME/Library/Application Support/Bloodmail" -type f \
  \( -name 'mail-*.bm' -o -name 'mailbox.bm' -o -name 'indexes.bm' \) \
  -exec stat -f '%b' {} + | awk '{n+=$1} END {printf "%.1f MiB\n", n/2048}'
```

</details>

## Try the main workflows

![Bloodmail inbox in the offline demo](docs/bloodmail-home.png)

| In the app | What to try |
| --- | --- |
| Fonts | In **Settings → General**, use **Interface font** for menus and controls and **Email body font** for reading and composing. Search installed font families, hover or use the arrow keys to preview, then press Enter to apply or Escape to cancel. **Reset** restores Allo for that choice. Code keeps Geist Mono. Font choices stay on this device and leave outgoing mail unchanged. |
| Interaction sounds | **Settings → General → Interaction sounds** controls [Ruido feedback](docs/interaction-sounds.md) for actions, typing, new messages and reminders across accounts. Sounds are on by default. |
| Blood mode | Liquid edges, falling drops and ruby switches are on by default. Click **Blood mode** below the Settings sections, or beside the Settings heading in a narrow window, to turn the effects off for all accounts and the welcome screen. Your chosen accent still applies to buttons and returns to switches when Blood mode is off. Liquid travels along the perimeter, around messages and onto controls. Coverage follows the time the app stays open, including time in the background. Quit or turn it off to clear it. **Reduce motion** keeps the decoration still. You can assign **Toggle Blood mode** a shortcut. |
| Appearance | Open **Settings → General → Accent color**. Monochrome follows the window appearance, with black buttons in light mode and white in dark mode. Pick Blue, Violet, Rose, Red, Orange, Green or Teal. Action buttons use the full accent color with a fine border and a short highlight. The toolbar keeps its glass effect where available. Calendar colors, mail categories and destructive actions keep their own colors. |
| Tabs | Use **×** to close a tab without switching to it. Press **⌘W** to dismiss the frontmost panel or close the active view. You’ll be asked before discarding edits. Reopen Calendar from the mail sidebar. **View options** and the [navigation shortcuts](#multiple-google-accounts) also reopen closed tabs. The last mailbox stays open. **⇧⌘W** closes the window. |
| Inbox | Collapse with **⌘B**, refresh with **⌘R**, right-click a message, click sender avatars to select, then label, archive, star or undo. Click the count beside a sender to see the conversation. |
| Conversations | Click a line to open an email. Use **[** and **]** to step through messages, **Shift+Return** to expand or collapse all, and **•••** to reveal quoted text. Reply acts on the email with the ring around its sender. |
| Preview a thread | In a wide reader, each mark beside the subject matches a sender on the timeline. Glide over the marks to preview messages and known attachments without marking anything read. Click a mark or drag and release to open one. With the strip focused, use **←** and **→**, **Home** or **End**, then **Return** to open or **Esc** to leave. |
| Pages | Use the arrows or **[** and **]** to change pages. Click the range or press **⌘G** to jump to a page. Mailbox pages and labels open locally as messages arrive. Full Gmail searches can still request additional results. **⌘A** selects only the current page. |
| Find | **⌘K** searches cached mail, deliveries and calendar data. Try `what needs a reply?` or `when am I free tomorrow?`. Use **⌘Return** for a full Gmail search. |
| Compose | Press **N** in Mail or **⌘N** from another view to write over your current tab. In Calendar, use the pencil beside the sidebar toggle. Click the expand icon or press **⇧⌘Return** to open the same draft in a full tab. Type an address or pick a recent contact. On a blank To line, use **↑**, **↓** and **Return** to pick a contact. You can also use **⌘1–5** on a single-account Mac or **Alt 1–5** on Linux and Windows. Type a subject and press **Return** to start a new conversation. Use **↓** and **Return** to continue a suggested thread with the recipients you chose. |
| Attachments | Drop one or more files into a new message, reply, reply all or forward, even before typing the address. In split view, drop on the editor beside the original. Click a file to preview it or **×** to remove it. Attach up to eight files totaling [25 MB](https://support.google.com/mail/answer/6584). Bloodmail streams the encrypted files when sending and saving drafts. Large attachments can be downloaded up to 25 MB. Your Workspace administrator may set a lower sending limit. If a batch fails, existing attachments stay intact. |
| Write and reply | **R** for Reply, **Shift R** for Reply all and **F** for Forward open a floating draft. Use the expand icon or **⇧⌘Return** to write beside the original. You can scroll, select text and follow newsletter links in the original while editing your reply. Narrow windows use a full editor. In split view the same shortcut hides or shows the original. Insert a free time, add a file with **⇧⌘A**, save a draft with **⌘S** or start another draft with **⌘N**. The eight-second Undo countdown follows the send deadline. When Reduce Motion is on, the numbers change without rolling. |
| Sent | Open the status beside a sent message for the [receipt timeline](docs/integrations.md#sent-mail-and-receipts). Turn on [Open tracking](relay/README.md) in Privacy settings or the composer for all new mail on this device. Setup is automatic. |
| Notifications | Open **Settings → Notifications** to [position and preview the banner](docs/live-mail.md#new-mail-notifications), hide message details or disable alerts. Click an alert to open the email. While Bloodmail is in the background, your system handles the notification. |
| Calendar | Click **Calendar** in the mail sidebar or press **⌘2** (**⌥⌘2** with multiple accounts) to reopen your previous view. Pick a date in the sidebar, toggle individual Google calendars or hide Deliveries and From Gmail. On smaller screens the sidebar button opens the calendar list. Use the view menu or **D**, **W**, **M**, **A** to switch views. **G** opens the date picker. Drag on empty space to create a block. Moving or resizing an existing timed event saves immediately. Use **⌘Z** or **Undo** for seven seconds. Drags update only start and end and request no guest emails. Use the editor to notify guests. From an invitation, view the event and respond when available. |
| Events | On wider screens, the editor previews dates, times and all-day events next to the calendar. Add guests by email, pick a reminder or repeat interval, and choose **Add Google Meet** on supported calendars. To reuse an existing room, use **Paste link** with a Meet URL or meeting code. The clean URL appears in the shared event notes. Join or copy the link from the event. Guest notifications require confirmation. |
| Deliveries | Select an order or its Calendar entry. **T** opens tracking details. Jump to the expected date with the calendar icon, or use **Mark delivered** and **Undo** to correct a missing confirmation. |
| Review | **⌘3** (**⌥⌘3** with multiple accounts) shows follow-ups, later items, possible junk and agent proposals. Review local classifications and give sender feedback. |
| Subscriptions | Open a **Paid plans** card to read its billing email. Bloodmail checks authenticated receipts, renewals and cancellations, including separate products on one receipt. With the offline cache running, unresolved billing emails move up the download queue while this tab is open. In **Mailing lists**, hover over a sender to reveal the bell and **Unsubscribe**. Click the bell to mute or unmute locally. Select lists across pages to use the toolbar. The eye icon previews unsubscribe destinations. |
| Settings | **⌘,** opens settings. Choose your theme, privacy preferences, reminders and signature. **Intelligence** selects who labels mail and writes highlights. **Agents** grants mailbox tools to individual clients. Windows and Linux use Ctrl for these Command shortcuts. |
| Keyboard | Use **J** and **K** or **↓** and **↑** to browse mail, **Return** to open and **Esc** to go back. Use **Tab** and **Shift Tab** to visit visible controls, and **Space** or **Return** to activate one. In a form, **Tab** moves between fields. **F6** moves focus between the editor and its controls. |
| Shortcuts | Press **?** or **F1** while browsing, or open **Settings → Shortcuts**. Search by command or key, select a row and press **Return** to record. Press your combination, check for conflicts and press **Return** to save or **Esc** to cancel. **Delete** clears the selected shortcut. **Shift Delete** restores its default. Use **Modified** to review your changes. |

![Week view with the calendar sidebar and a striped delivery slot](docs/bloodmail-calendar.png)

<details>
<summary>Compose, reply, manage subscriptions and edit an event</summary>

![Compose with a selected contact, a subject and an expanded writing area](docs/bloodmail-compose.png)

![A reply beside the original email](docs/bloodmail-reply.png)

![Paid plans with monthly and yearly costs from sample billing messages](docs/bloodmail-subscriptions.png)

![Mailing lists with the actions visible on one row and a crossed-out bell beside a muted sender](docs/bloodmail-mailing-lists.png)

![A pending invitation beside its calendar preview](docs/bloodmail-event.png)

</details>

## Try the agent tools

In **Settings → Agents**, enable local access, connect a client and restart it. Leave Bloodmail open. Try “Find the emails about the studio visit” or “Mark the latest one as Needs reply.” Open **Review → Agents** to check suggested changes. A request to send mail opens a composer for you to review. Only pressing **Send** there queues it.

For automatic labels and summaries, choose a source separately in **Settings → Intelligence**. Automatic uses Apple Intelligence on supported Macs. You can also use local rules, a desktop agent, a local MCP tool, or a key for OpenAI, Google Gemini or Anthropic. Local labels cover the saved mailbox. **Label history** lets a connected source review [eligible older messages](docs/intelligence.md#include-older-mail). Check [what gets shared](docs/intelligence.md#data-sent-for-each-request) before enabling it. **Move likely spam in Gmail** is a separate [opt-in for new arrivals](docs/intelligence.md#what-changes-in-gmail).

Open **Ask Bloodmail** with the sparkle beside the title-bar tools or **⌘J** on Mac and **Ctrl+J** elsewhere. Ask about a thread, find mail by sender or check your schedule. Ask for a change such as “Archive this email” or “Email Priya saying Friday works.” Choose a match when more than one person has that name. Answer any follow-up in the same chat, then check the account and exact address before you approve, edit or reject. [Chat and sources](docs/intelligence.md#ask-bloodmail) explains what the selected provider receives.

In an empty **Reply** or **Reply all**, click **Draft for me** or press **⌘D** on Mac or **Ctrl+D** elsewhere. The selected model suggests a reply above your signature. Type to cancel, undo to remove it, or edit and send when you're ready.

## What syncs

**Conversations.** Inbox, Sent, Favorites, Important, Archive and labels group replies within the active account before pagination. Bloodmail uses [Gmail threads](https://developers.google.com/workspace/gmail/api/guides/threads) and reply headers. For a Duck.com relay with missing references it also checks the correspondent, distinctive subject, reply markers and a seven-day window. Older cached headers update locally. Opening a conversation leaves other messages unread until you visit them. Search, drafts, scheduled mail, Spam and Trash keep individual results. Reply addresses and Gmail thread IDs stay intact.

Conversations have one subject, with the newest email at the bottom. Bloodmail opens the selected message, the latest reply and unread mail. Click an earlier message to expand it in place. The message count by the subject expands or collapses the entire thread. Use **[** and **]** to move between emails, **Return** to fold the selected message and **Shift-Return** to expand or collapse all.

Bloodmail loads nearby expanded messages from its local cache first. Scrolling and expanding all leave unread mail unread. Select an email to use its full reader, open files or check recipients. Each reply arrow targets that exact message. **Show quoted text** reveals previous replies. The actions menu offers **Show original layout** when there’s a separate HTML version. **Esc** returns to the mailbox.

**First sync.** For a large account, Bloodmail opens as soon as the first inbox page is available, up to 35 recent messages. If Inbox is empty, the first available page from the other folders can unlock Mail. Older messages, drafts, Sent, Spam and Trash keep arriving while you read, compose or use Calendar. Folder counts and page ranges reflect the messages already on this device.

**Large accounts.** For accounts with more than 90 messages, the first inbox request includes up to five full messages and headers for the rest of the page. Bloodmail then reads headers in batches of up to 256 and checks for gaps. When the Gmail API handles a batch, it requests up to 50 headers and adjusts the pace to the available [Gmail quota](https://developers.google.com/workspace/gmail/api/guides/quotas). Three or more missing messages in a conversation can share a thread request during indexing. Open an indexed message to fetch its body immediately. Once the index is ready, Bloodmail downloads remaining bodies while the queue is idle. It groups adjacent replies in the same header block and retries missing replies individually. Both passes resume from disk with caching enabled. **All folders ready** means the index is complete. An older message you haven’t opened may still need a connection.

**Progress.** The sidebar shows the number synced, the percentage and estimated time remaining. Bloodmail updates the estimate as batches arrive and includes the final check for missing messages. With the local cache enabled, the forecast uses saved progress and recent speeds after reopening. The countdown stays hidden when the total is unknown or sync is paused. Use **−** to move progress beside Refresh. Click that indicator to see details and restore the sidebar card. Compact windows use the toolbar automatically.

**Automatic indexing.** Bloodmail reads up to 256 headers per request from All Mail, Spam and Trash over a dedicated IMAP connection. It checks Gmail’s ID list to catch hidden or missing messages. If IMAP is unavailable it continues over the Gmail API. Messages without previews fetch their bodies when opened, ahead of the offline queue. After the first page, background work on older mail and contacts uses measured CPU time to decide when to handle the next batch. Opening mail and sending messages take priority over the next batch.

Existing accounts with narrower permissions keep syncing. To update an older login without signing out, choose **Settings → Privacy → Google access → Reconnect**. Quitting during a batch preserves the first unfinished range. If Google omits an unchanged permission list, sign-in uses the scopes requested for that login and renewal keeps the saved grant. Explicit permission changes always take precedence.

**Re-index on demand.** Choose **Settings → General → Mail index → Re-index** to rebuild the local copy of this account from Gmail. Confirming first checks your connection and account. A rebuild replaces downloaded mail and can take time. It leaves drafts, queued sends, settings and mail on Google intact. Ordinary launches, refreshes and sign-ins resume automatically.

**Quit and resume.** With a saved sign-in and the default local cache, quit normally and reopen Bloodmail to continue. Each completed batch publishes the updated index and unfinished Gmail IDs together. Bloodmail keeps the previous copy of each encrypted index segment until the replacement is committed. Existing caches upgrade in place. Older builds cannot read the upgraded index. A lost connection or a [Gmail rate limit](https://developers.google.com/workspace/gmail/api/guides/quotas) can slow downloads. The app keeps the count visible and [retries temporary failures](https://developers.google.com/workspace/gmail/api/guides/handle-errors) without repeating the successful part of a batch. If a page token or Gmail history ID expires, Bloodmail checks message IDs again, fills gaps and removes missing IDs only after the last page. Your saved inbox stays available during this check. Signing back into the same Google account resumes a partial index or loads changes since its saved Gmail history ID. A separate device key protects the signed-out index catalog. Bloodmail checks both the Google account identifier and the verified address before reopening a mailbox. Signed-out accounts have no background sync.

**Offline mail.** The app keeps up to 512 headers in its working set. The index, header blocks, supported message bodies and import checkpoint use encrypted local files. New arrivals include their bodies. Changes to labels on existing messages fetch only metadata. With caching disabled or a session-only login, the app holds the index and headers for that session and fetches bodies as needed.

**Reading.** The native reader preserves headings, emphasis, links and inline artwork. Newsletters keep supported tables, buttons and cards. Neutral backgrounds, borders and text follow the window’s appearance. Colored panels and images retain the sender’s colors, and hard-to-read links adjust for contrast. Choose **More → Simplify layout** for a text-first view. Tall posters scroll at reading width and adjacent newsletter panels keep their own links. [Image formats and limits](docs/integrations.md) vary by platform. HTML code blocks and fenced plain text keep indentation and line numbers. Diffs distinguish additions, removals and hunk headers. Expand long blocks in place or copy the whole source while folded. **Highlights** opens with a summary or short, clickable excerpts. Summaries follow the language of the message. Clear language mismatches fall back to local excerpts. Click its header to fold it. Recognized share links and GitHub notification footers use compact actions. Click a file card or an embedded attachment to preview it. Use the arrow keys to switch files and Escape to return. You can also preview files before sending. PNG, JPEG and short text previews work across desktops. macOS also previews the first page of a PDF, HEIC, GIF, AVIF and WebP files supported by the system. Preview files up to 6 MiB and the first 8 KiB of text. Other attachments use the download control. Bloodmail reuses embedded pictures and fetches separate non-inline parts on demand. Remote HTTPS images load for ordinary mail when you open it. Turn this off in **Settings → Privacy → Load remote images**. Flagged messages still require confirmation through **Show images**. The request omits Google credentials, but the sender may still see that an image was requested. A message over the 16 MiB response limit may have only a header. Use **Open in Gmail** for original HTML, unsupported messages or larger files.

- [Events from Gmail](docs/events-from-gmail.md) appear locally for eligible verified invitations and confirmed bookings, even when unread. A dated Meet link can also create a local event. Use **Join Meet** in the message or Calendar. Google events take precedence. Proposals can be reviewed in an editor. Saving private Google copies of missing direct invitations is optional. Automatic capture does not RSVP.
- [Account and sender photos](docs/profile-photos.md) use the Google profile, saved and other contacts, an encrypted thumbnail cache and bundled brand marks. Public sender photos and company logos are on by default for new accounts. When you reopen a saved account, Bloodmail fills in missing images for previously indexed mail in the background. You can turn either lookup off in **Settings → Privacy**. Initials remain when no trusted picture is available.
- [Live Gmail updates](docs/live-mail.md) use a read-only Inbox listener and Gmail history by default. A dedicated Pub/Sub subscription is optional. Calendar refreshes on its own schedule and when the requested view needs data. **⌘R** refreshes manually.
- [Intelligence](docs/intelligence.md) covers Apple Intelligence on compatible Macs, local categories, optional OpenAI, Google Gemini and Anthropic keys, and exactly what a connected provider receives.
- [Tracking, privacy and MCP](docs/integrations.md) covers supported carriers, Gmail updates, optional Shippo checks and reviewed agent tools. Connect Claude Code, Codex, Grok Build, Prime Agent or Pi in **Settings → Agents**. Choose a separate source for summaries in **Settings → Intelligence**. No AI service receives the mailbox by default.

Scheduled mail, snoozes, reminders and background checks run on this device. Keep the app open and your Mac awake for timed sends. Missed sends wait for review. Try a test account before relying on this build for important mail.

## Build and verification

The installed client runs Blood with native platform integrations. On macOS, the packager also builds a small Swift helper for Apple Intelligence when the SDK supports it. It ships without Python. On the build machine, Python 3 stages the package sources and assets in a temporary directory. The other Python tools generate icons, drive desktop and provider tests and measure the built app.

All builds use the in-app Google setup. The packagers ignore `.env` and the desktop ignores Google client environment overrides. For direct Blood commands, run `blood pkg fetch` from the repository root first, then `blood test`, `blood check` and `blood lint`. See the [performance requirements](docs/performance.md) for CPU, memory and the 10 MB bundle limit, and [testing and footprint](docs/testing.md) for native integration checks. Keep the private [Glyphwork Solid assets](assets/glyphwork) and builds in this project. Never commit mailbox exports, tokens or credentials.

- **macOS** — `tools/package-macos.sh` builds the app without launching or installing dependencies.
- **Linux** — `tools/package-linux.sh` produces `dist/Bloodmail/bloodmail` for X11 or XWayland. When matching Clang 19+ profiling tools, Xvfb, xauth, xdotool and timeout are installed, packaging trains the compiler with a disposable offline demo for better startup locality. Set `BLOODMAIL_PGO=off` to skip this step or `BLOODMAIL_PGO=required` to fail if training is unavailable. The package uses [curl](https://curl.se/) and a small [FreeType](https://freetype.org) build for the embedded faces. The build verifies both source archives against pinned SHA-256 digests and ships the licenses. Portions of this software are copyright © 2026 The FreeType Project (https://freetype.org). All rights reserved.
- **Windows** — run `.\tools\package-windows.ps1` in a Windows developer shell with Blood, Clang, Python 3 on PATH as `python`, and the Windows SDK. The output is `dist\Bloodmail.exe`.
