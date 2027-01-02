# Testing this build

## Linux keyboard and Orca

Use an X11 desktop with AT-SPI enabled, a working speech synthesizer and the default Bloodmail shortcuts. On Ubuntu install `orca at-spi2-core speech-dispatcher-espeak-ng libsystemd0`. The X11 client uses the local accessibility bus, not a browser or an accessibility overlay. Start Orca first (Super+Alt+S on GNOME), confirm that it speaks in a terminal, and leave it running. Use Orca's desktop keyboard layout with Num Lock off for the keypad shortcut below.

Build from the [repository root](building.md). Close any running Bloodmail first and use a disposable profile without credentials:

```sh
work=$(mktemp -d)
blood build --dev -o "$work/bloodmail"
BLOODMAIL_HOME="$work/setup" "$work/bloodmail"
```

1. **Setup.** Without a mouse, Tab to Google and Tab again to Microsoft. Expect a visible focus indicator and the provider name and button role. Enter opens the application ID entry. Leave it blank and press Enter. Expect a warning icon and Orca to announce “Error: Enter the application ID from Microsoft Entra.” Escape returns focus to Microsoft. Tab to Fastmail, press Enter and Tab to the app password. Expect a password role, not its contents. Escape returns to Fastmail. Quit with Ctrl+Q. Do not sign in.
2. **Inbox.** Run `BLOODMAIL_HOME="$work/sample" "$work/bloodmail" --demo`. This uses offline sample mail. Press Home, then Down twice, pausing to hear each row. Expect unread Amazon.nl, read The Browser Company, then unread Priya Bennett, “Re: Studio visit”. Check that the selection stripe follows the keyboard and unread rows have a dot and heavier type.
3. **Read and reply.** Press Enter. Expect Priya's name, subject and read-only text. Use Orca Say All (keypad +) to hear “Can you make Thursday afternoon?” Stop speech with Ctrl. Press R and expect the reply body, with its insertion point visible. Shift+Tab goes to Subject; Tab returns to the body. F6 moves to the editor buttons, Tab and Shift+Tab move between them, and F6 returns to the body. Type a short reply. Do not send.
4. **Dialog.** Escape opens “Discard changes?” with Cancel focused. Tab to Discard and Escape back to the reply. Check that the text and caret survived. Press Escape, Tab, Enter to discard **only the sample draft** and return to the message.
5. **Settings.** Ctrl+, opens General. Tab to Privacy, Shift+Tab back, then Tab through the sections to About demo. Enter opens the sample account dialog. Escape returns to About demo. Use Tab and Page Down to reach a switch, e.g. Detailed rows. Space changes its announced checked state without moving focus. Space again restores it. Escape returns to the reader, then Escape to Priya's row, now read. Ctrl+Q quits.

For the automated API and keyboard check, install `xvfb xauth xdotool dbus-daemon python3-pyatspi` as well. Run the following with the same build; it creates its own display, session bus and temporary profiles. It checks the exposed controls and text, not speech output.

```sh
env -u AT_SPI_BUS_ADDRESS xvfb-run -a -s '-noreset -screen 0 1280x800x24' \
  dbus-run-session -- /usr/bin/python3 tests/linux_accessibility.py "$work/bloodmail"
```

## Linux input methods

On Ubuntu install `xvfb xauth x11-utils xdotool xclip dbus-daemon fcitx5 fcitx5-modules fcitx5-pinyin`. Run the offline demo against a private fcitx5 server:

```sh
bash tests/linux_xim.sh "$work/bloodmail"
```

The check opens a draft with Ctrl+N, edits its subject, commits `你好` with Pinyin, cancels a second composition with Escape and stops fcitx5. It reads the subject back after each stage to catch missing keys, duplicate text, leaked composition keys and a broken fallback.

## Linux window resizing

Build the client as above. Install `xvfb xdotool python3-xlib openbox` for X11 and `labwc xwayland` for the nested Wayland run. Both checks start a private display and use offline demo mail.

```sh
/usr/bin/python3 tests/linux_resize.py "$work/bloodmail"
/usr/bin/python3 tests/linux_resize.py "$work/bloodmail" --xwayland
```

At each supported scale the test checks the rounded XShape mask, reads the hover cursors and drags all eight grips through the window manager. It also tests moving, maximizing, restoring, minimizing and closing the window. In the nested run, the mouse moves on the outer display so the Wayland compositor receives the drags.

## Closing and reopening the window

On Linux run `(cd tests/harness && blood pkg fetch && BLOOD_NO_VERDICT_CACHE=1 blood test -k 'Run in background' -k 'hidden IDLE' --timeout 240)` with Xvfb and xdotool installed. The test stages the real client with a synthetic mailbox and a disposable profile. The notification case requires `dbus-run-session`, `python3-dbus` and `python3-gi` for its own desktop service. Set `BM_CAPTURE_DIR` to an absolute path to an empty directory to capture full and compact settings with ImageMagick.

On each platform, use a disposable mailbox. With **Run in background** off, close the window and check that the process exits. Turn it on, leave a draft open, close the window and open the app again. Verify there is one window with the draft intact. Repeat with previews off and open a new mail alert. Check the right mailbox opens, then turn **New mail** off and confirm there are no alerts. Test the Dock on macOS and the notification icon on Windows. Explicitly quit, then reopen and verify the switch persists. Check that an approved update can restart and that system logout never just hides the window.

## Unread badge

On Linux run `(cd tests/harness && blood pkg fetch && BLOOD_NO_VERDICT_CACHE=1 blood test -k 'unread badge' --timeout 240)` with the background test dependencies above. The test uses a private session bus to check the LauncherEntry URI, signal types, hidden sync, dismissal, badge controls, quit and restart. Set `BM_CAPTURE_DIR` to capture the Notifications screen.

With two disposable accounts on macOS, Windows or KDE Plasma, select **Settings → Notifications → App icon badge → Count**. On Plasma pin the installed Bloodmail launcher and enable badges. Check the combined count on the running icon, then hide the window with **Run in background** on and receive mail. Dismiss the alert and reopen the app. Check that the count still includes that message. Mark it read, unread, archive it and sign out of one account. Check **Dot**, **Off** and zero unread messages. Verify that turning off **New mail** doesn’t turn off the badge.

## Mac interface zoom

Run `clang -std=c23 -Inative tests/mac_zoom.m -framework Foundation -o "$TMPDIR/mac_zoom" && "$TMPDIR/mac_zoom"` on macOS to check zoom limits and pointer coordinates.

In the offline demo, try **⌘+** and **⌘=**. Check the percentage in **View**, then click a message, open a draft and type `+ = - 0`. Check the caret, attachment drop target and toolbar buttons. Use **⌘-**, quit and reopen to verify the saved zoom. At 150%, narrow the window to 608 points wide and at least 630 tall. Check that zoom drops to 120%, then returns to 150% when you widen it to 720 points. Press **⌘0** to reset.

## Windows title bar

On a local Windows 11 22H2 or newer desktop, turn on **Transparency effects** in Windows and **Window transparency** in Bloodmail. Remote Desktop and Wine don't exercise the Mica backdrop.

1. Check the welcome screen and `Bloodmail.exe --demo --dark`. Maximize and restore each window. Look for one row of controls, with no faint second row above it.
2. Minimize, restore from the taskbar, drag the title bar and resize an edge. Check that Alt+Space opens the system menu and that double-clicking empty title-bar space toggles maximize.
3. Switch themes and toggle **Window transparency** off and back on while maximized. Check the controls again after restoring the window.
4. Open Notepad or Task Manager over Bloodmail and switch focus repeatedly via Alt+Tab, taskbar clicks, and clicking back into Bloodmail, both maximized and restored. Watch the top edge during each switch: no classic Windows title bar should flash over the app controls, Mica should follow focus, and enabling Windows **Show accent color on title bars and window borders** should not paint an accent strip over the title bar.
5. In **Settings → General**, click the version and paste into Notepad. Check that the number matches `Bloodmail.exe --version` and that the update controls still work.

## Mixed mail providers

Run `blood test` and `(cd tests/harness && blood pkg fetch && BLOOD_NO_VERDICT_CACHE=1 blood test -k 'mixed accounts ·' --timeout 240)` on Linux. The latter builds the real UI with a disposable vault, simulated Google and Microsoft responses, temporary TLS certificates and loopback IMAP, SMTP, Graph, CalDAV and CardDAV endpoints. It checks swipes in both directions across three providers, account dots, shortcuts, mailbox-specific read confirmation, cancellation without writes, account isolation, IMAP IDLE, restart and one SMTP submission. No provider credentials are needed. Set `BM_CAPTURE_DIR` to an absolute path to an empty output directory to capture the test UI with ImageMagick.

For a real account acceptance pass, use dedicated test mailboxes. Confirm sign-in, folder discovery, sender identity, MIME attachments, a calendar edit, authentication revocation and reconnection separately for each provider. Check that failing one mailbox does not overwrite another account’s local data.

## Outbox crash recovery

On Linux, run `(cd tests/harness && blood pkg fetch && BLOOD_NO_VERDICT_CACHE=1 blood test -k 'outbox recovery' --timeout 240)`. With the build dependencies installed this runs offline, without a display or credentials. Each case kills a staged client with `SIGKILL` and starts a new process against the same disposable profile and simulated provider.

The provider must see zero submissions during Undo, after switching away during Undo, or after the send is held but before upload. It must see exactly one after acceptance, whether or not the client recorded the confirmation. For in-flight attempts the test restarts the clock just before the deadline, then advances past it so a missed deadline can’t mask a missing hold. It checks Sent before reconnecting, and reopens unconfirmed messages from Scheduled after an account switch to verify the text and both attachment previews without the original files.

## Proton Mail Bridge

On Linux, run `(cd tests/harness && blood pkg fetch && BLOOD_NO_VERDICT_CACHE=1 blood test -k Proton --timeout 240)`. The local servers exercise STARTTLS, immediate TLS, certificate changes, invalid identities and refused upgrades. The desktop test selects a disposable certificate, syncs a synthetic inbox, marks mail read and sends once after restarting. It doesn’t need a Proton account.

For a live smoke test, follow the [Bridge guide](proton.md) with a dedicated paid test mailbox. Check a received message, its read state in Proton, and a send to yourself. Quit and reopen Bloodmail, then reconnect after changing a port in Bridge. Do not attach real credentials, exported keys, or screenshots of personal messages to bug reports.

## Fastmail browser sign-in

After [publishing the client metadata](../site/README.md#fastmail-sign-in), choose Fastmail and enter a test account’s primary email. Leave the app password blank. Confirm the browser prompts for mail access, cancellation leaves existing accounts untouched, and approval returns to the app through `/fastmail` on the local loopback port. Check inbox sync and a send to yourself, then quit and reopen to exercise token refresh. Repeat with the optional app password filled in and confirm no browser is launched.

## Remote image privacy

On Linux, run `blood test -k "remote image privacy"` and `tests/remote_images.sh`. The latter stages a disposable build with a fake HTTPS transport and uses Xvfb. It checks the exact anonymous requests for fresh, legacy and customized settings, including independent Gravatar, Favicon.im and Logo.dev opt-ins. It exercises keyboard controls, message changes, flagged mail, canceled or confirmed permission and disabling the tracking filter. Embedded pictures still decode when remote loading is off. No mail provider or external image host is contacted.

## Ask Bloodmail approvals

Use a sample mailbox or an isolated test account. Ask “Email alex@example.test subject Review saying Friday works.” Check the whole preview, press Return in the empty prompt, then reject it. No message should be queued. Repeat with a long message in a narrow window and scroll with Page Down. Verify the header, prompt and all lines remain readable. Tab focuses Reject first once both actions are visible.

In the sample account approve once, double-click the same spot, then Undo. Expect one recovered draft. Editing from a fresh card should open the full text without sending. Switch accounts, clear chat, wait ten minutes or change an event in Calendar before approval. Verify each stale preview is gone or blocked. On an isolated test provider, verify the reply headers, the label and folder after a change, Calendar guest list and time zone, a rejected server response and an interrupted send. A server error must never show a sent receipt.

## Mac smoke test

With a compatible trackpad and system haptics on, switch accounts, star a message, open Ask AI, attach a file and drag an event across time slots. Check feedback on each change. Cancel the file picker, try sending with an empty To field and scroll a list. Those should be silent. Drag the window edge slowly, then quickly. Expect a light tick after the first few points, spaced ticks through a long drag and no vibration at rest. Turn **General → Haptic feedback** off, repeat, switch accounts and relaunch. Check that the setting is still off.

Run [the Mac setup](getting-started.md#run-on-your-mac) with a dedicated test Google Desktop client. Test both a clean profile and one with a personal client already saved. On first launch, check that only the welcome screen appears. Try **Tab**, **Shift-Tab**, the appearance button and **Privacy & permissions**. From the permissions screen, open **Privacy Policy** and **Terms of Service** with both the keyboard and pointer. Check that they open the public pages without starting sign-in. Disable contact photos before continuing, cancel in the browser, then try again. Confirm Mail opens with the first available page. For a large test account, run the background sync checks below before signing out. After sign-out, relaunch to verify the welcome screen returns.

On a fresh profile, check for plain window edges and silent actions. After sign-in, open **Settings → General → Visual preset**. Check that **Quiet** is selected, then choose **Classic** and try each switch separately. Confirm the **Custom** label for mixed choices and check that mail banners and calendar reminders keep their settings. Restore **Classic**, then sign out.

On the welcome screen, drag each edge and corner continuously, then reverse direction before releasing. The artwork should meet the edges throughout the drag. Repeat with the setup guide and client details open. Check the compact layout, full screen and a move between displays with different scales. In light and dark mode, the Mac appearance button should have a single 32-point surface around its icon. Repeat with Reduce Transparency.

Watch the welcome screen for 15 seconds. Reflections should travel across all four corners, with drops falling at different times on the left and right. After about seven seconds of inactivity the last drop should settle and the window should stop requesting frames. Move the pointer and check that motion resumes. Check that motion pauses while reading the guide or permissions and when switching to another app. Returning to the welcome screen should resume the motion smoothly. With Reduce Motion on, the corners should stay still.

Toggle **Include Google Contacts** on the guide, then open the client details. Confirm the switch keeps its position and the red fill and droplet are visible only when enabled. Repeat in light and dark mode. In the signed-in workspace, select Blue. With **Blood mode** on, check the ruby switches, sidebar bead and window edges. Turn it off and check for a blue switch and clean edges. The choice should persist through quitting, signing out and switching accounts.

For [personal Google sign-in](google-setup.md#use-your-own-google-client), try a file, drag and drop, JSON paste and manual entry. Check the guide with Contacts off, reject a web client and try a wrong secret. **Save client** must leave the browser closed and store only the setup. Relaunch, sign in, sign out, then relaunch again. Check that the selected client and Contacts preference survive. Verify a locked credential store offers to unlock without launching authorization. Exercise **For this session** and check for a clean relaunch. **Forget client** must leave a retained mail index untouched. Check the other direction by removing the index with a saved client present.

Run `sh tests/mac_signing.sh` to test selection and certificate generation with fake Keychain and signing commands. On macOS, use `./tools/run-macos.sh --setup` once. Record `codesign -dr - dist/Bloodmail.app`, quit, rebuild with `./tools/run-macos.sh`, and check the same designated requirement and saved login. Verify that only initial grants prompt. Keep macOS Keychain locked-device protections enabled.

For the sample-specific checks below, run `./tools/run-macos.sh --demo` separately. Quit the demo before connecting a test account.

1. Click the avatar beside the window controls and drag the adjacent empty space to move the window. Check the account picker and the sidebar toggle in both sidebar sizes and in Calendar. Check that the top-right toolbar has rounded corners, crisp icons, and four separate hover targets. Press **⌘R** and check that the refresh icon turns once and stops.
2. Open a draft. With **Aa** both hidden and visible, select all in To, Cc, Bcc and Subject using longer text than the body and emoji. Verify the selection never affects the body. Hover over **Save draft** and the arrow next to **Send** until each tooltip appears and fades. The sheet should keep its translucency. Expand with **⇧⌘Return**, then use the inward arrows to float the draft again. Check selection, scroll position, attachments and undo. Expand two drafts, use the first tab’s **×** and cancel at the prompt. Confirm that the second draft is unchanged. Use **⌘W** to close the current draft. Close Calendar, then use **⌘2** to reopen it. Repeat with a narrow window and the draft overflow menu.
3. Switch between Mail and Calendar and press **⌘B** twice in Mail, changing direction before the sidebar settles. Enable **Reduce motion** in General and try again. With macOS Reduce Motion enabled, General should show that the system controls it. No animation should continue after the controls settle.
4. With the window over a colorful background, toggle light and dark mode and Reduce Transparency. Open the account and message menus. Check text contrast, the selected tab, popover placement and keyboard focus. The native close, minimize and zoom controls should sit in one capsule and align with the sidebar toggle and toolbar icons. Verify the hover glyphs and zoom menu, enter and exit full screen, then move the window across displays. The capsule should follow the buttons without blocking clicks, doubling up or staying behind in full screen. Check **Increase contrast** separately.
5. Press **⌘K**, search for `files from Priya` and open a match. Try reply, start another draft with **⌘N**, switch to Calendar, and return to the draft. Check that the insertion point, text and attachments remain usable.
6. In Calendar, browse a different month using the small arrows, select a date and switch between Day, Week, Month and Agenda in the top-right menu. Toggle each source in the sidebar and check it independently. Click a striped delivery slot for the tracking card.
7. Drag across a free hour. Check the preview while changing the start across midnight, then undo the change. Add participants and, if available, Google Meet. Choose **Cancel** at the notification prompt and verify that the event has not been published.
8. Sign in, quit and relaunch. Check the profile and contact photos. With both public lookups enabled, leave a verified message in Archive while offline. Relaunch online and stay in Inbox. Verify the missing image is cached before opening Archive, the message stays unread, and subsequent launches reuse the thumbnail. Turn off both lookups, restart and verify that neither directory receives requests. Test receiving a direct authenticated meeting request from another account. Check that it appears once without reading the email. Compare the time zone, status and source message. Try a reschedule and cancellation. Check Google’s own event before enabling optional private copies.
9. Send an email to your test account, exercise the undo window and verify that the final message arrives once. Confirm labels, attachments and changes from Gmail on another device. For any failure record the app version, macOS version, action and expected result. Redact email addresses, message bodies, keys and credentials.

## Mail, Calendar and agents

- In **Settings → General → Accent color**, choose Blue and open an email. Check **Reply**, **Forward** and **Open in Gmail** against the **Week** picker in Calendar. Look for an opaque blue center, a fine bright top edge and white labels. Switch to Monochrome and change appearance. Test another color in a dialog with **Cancel**. The neutral and destructive buttons should keep their own colors and the same edge treatment. Try Reduce Transparency and confirm the toolbar changes independently.
- Close Calendar, open it again from the mail sidebar and check that the date and view persist. Drag an editable event to an empty slot. It should stay there without an editor. Press **⌘Z** within seven seconds and check the restored time in Google Calendar.
- Try **Paste link** with a Google Meet code and a complete URL. Verify **Join the call** in the event and **Join Meet** in the message open the correct room. Check that a verified invitation with a time and a Meet link appears once when both Gmail and Calendar supply it. An undated link should require choosing a time.
- In **Settings → Shortcuts**, search for Reply. Record a conflicting combination and cancel. Hold modifiers to check the live keycaps. Save a free combination, relaunch and try it in the reader. Check that typing the old shortcut in a draft only inserts text. Use **Modified** to find the binding and **Shift Delete** to restore it.
- Use **J** and **K** to move through mail, **Return** to open and **Esc** to go back. Tab through visible controls in both directions. Use **F6** to leave an editor, activate a control with **Return**, then return to the text. Verify that only the frontmost dialog accepts input.
- Open an HTML newsletter with a colored header, a table, photos and links. Switch between the original and **More → Simplify layout**. Reply, reply all and forward in turn. Use **⇧⌘Return** to dock the draft, select text from both panes independently, and inspect a newsletter link without opening it. Hide and show the original, then return to the floating draft from each layout. Repeat at 560 × 420 and with Reduce Motion. Verify that contact results fit and that the draft, undo history and original layout survive resizing.
- Attach a picture and a text file to a reply. Preview both, use the arrows and press **Esc**. Test a PDF on macOS. Send a test message to yourself, watch the seconds change and undo it. Repeat with Reduce Motion.
- Hover over a toolbar icon, then move to its neighbor. Check that the first tooltip appears after a short pause and the next one follows promptly. Verify that moving away cancels it. Repeat near the window edge and with **Reduce motion** on.
- With a provider selected, open mail with only a classification preview. Check that two lines shimmer immediately under **Highlights** and the provider’s answer replaces them in place. Copy should appear only with a real result. Collapse during loading and check it stays collapsed. Scroll down during loading and verify the same passage stays in view.
- Reopen the email, then restart with offline caching enabled and open it again. The saved summary should appear without a shimmer or another request. Try a slow response, a failed request, a different message, a provider change and reduced motion. Check that the loader stops, stale summaries stay hidden and reduced motion uses static lines.
- Open a review containing a long code block. Copy it while folded, expand it and check indentation, line numbers and diff colors. Check that **Highlights** opens below the subject. Copy the summary, verify its language against the message, then collapse and reopen it. Check that the summary describes the review without quoting the bot’s prompt. When the fallback shows a passage from the message, click it to jump to the source. Try a social share button, the GitHub link and **Unsubscribe**. Inspect the destination and cancel.
- Check **Settings → Intelligence** with Apple Intelligence enabled and disabled. With a test account, choose an optional provider, reveal and hide a key, verify the model menu appears inside the sheet, change models and cancel. A failed test must keep the previous source. A successful test may use paid credits. Verify that only the chosen source receives eligible arrivals.
- Check **Label history** with a disposable mailbox. Pause and relaunch, then resume and inspect an older page. Review the cost and privacy notice before using an external model. Test **Move likely spam in Gmail** with a controlled inbox and verify **Undo** restores the message. Keep the switch off for the rest of the checks.
- Open a meeting near each edge of the window. Check that the card points to the meeting, the title wraps, and the organizer appears once. Copy the call link, expand the guests and notes, then resize the window. The details should scroll while the header and response stay in view. Open the response choices and press **Esc**. Verify that nobody receives an update.
- Open a holiday from a calendar with a long address. Check that the calendar name replaces the group address and that edit, delete and RSVP controls are absent.
- In **Subscriptions**, switch between a paid plan and a mailing list, open the supporting email and go back.
- Turn on **Settings → Privacy → Open tracking** with a disposable test account. Verify **Track opens** is on in the composer and remains on after relaunch. You can [verify the relay separately](../relay/README.md) with synthetic data. Send a message to another test account. Inspect the source for one image and no `Disposition-Notification-To` header. Verify Gmail acceptance appears separately from a subsequent image load and reply. Image caching and preloading can change the observed time.
- In an isolated demo session, connect a client through **Settings → Agents**. With **Run without review** on, try a category change, a draft and a send. Check that the category changes and the draft is saved. Repeat the send with the same request ID and verify only one copy reaches Sent with status `simulated`. Turn the switch off and use a new request ID. Check **Review → Agents**, decline the request and verify its status. Disconnect the client and confirm it loses access. See the [tool reference](integrations.md#find-and-read-mail).

## Multiple accounts

Use separate test accounts with distinct messages, calendars and contact photos. For a build with an existing saved sign-in, keep its original data directory.

1. Open the titlebar avatar and choose **Add account**. Cancel once, then add a second account. Verify the first is still available. Choose the same Google identity again and check that it has only one row.
2. Type a name or address in the picker. Try **↑**, **↓**, **Return**, **Escape**, **⌘⇧M** and **⌘⇧[** / **⌘⇧]**. Press **⌘1** and **⌘2** in the filtered picker and in an empty composer. Verify that mailbox order is stable. Click and drag the account dots and swipe both ways in the sidebar. One gesture should switch once. Vertical scroll and gestures over the message should leave the account unchanged. Check **⌥⌘1–3** and the corresponding View menu items, and verify that Quick Find still filters with **⌘1–6**. Check Mail, Calendar, Settings, the collapsed sidebar and a narrow window. With five or more accounts, check that search stays visible as rows scroll.
3. Start a reply with an attachment, switch accounts and open Search. Verify the reply, recipients, search results and calendars belong only to their respective accounts. Return to the draft, quit and reopen. Check both the selected mailbox and the draft. Repeat with the network disconnected and offline caching enabled.
4. Trigger new mail for an inactive test account. Check the in-app banner, then repeat with the window in the background. Opening each alert should select the right account and message. Switching during Undo Send should leave the countdown on the sending account. Return before it expires and undo the send.
5. Sign out of one account and relaunch. Check that the other account remains available. Reconnect the original and confirm its retained index resumes. Repeat with **Remove data…** and verify only that account gets a fresh index.
6. Disable notifications in the second account. Restart on the first, deliver new test mail to the second, and allow time for a background check. Take the test network offline, switch accounts and verify the second inbox shows the new message. With offline caching on, check the most recent small body too.
7. Delay a mark-as-read, a draft save and a scheduled send. Switch away and back before the responses arrive. Check that each request completes once for the original account. Reject an edit and verify its original mailbox rolls back. Repeat with an expired token.

## Mail pagination

After building on Mac, quit Bloodmail and run `open -n dist/Bloodmail.app --args --demo --full-inbox` from the repository root. This opens a 512-message sample mailbox offline.

1. Scroll to the bottom. Check that the last row is fully visible and that the range beside the filters stays put. Click the right chevron, press **[** to return, then click the range and jump to the last page. Check the range and the disabled arrow at each end.
2. Select all on one page, turn the page and confirm the selection clears. Switch to Calendar and back. The mailbox should keep its page. Open Drafts and check that the pager disappears.
3. Repeat with a narrow window, Reduce Motion and Reduce Transparency. The current page should stay legible in both themes. Press **⌘G**, enter a valid page and press Return. Test an out-of-range value and Escape.
4. Quit the demo. In a connected mailbox with more than 35 messages, test the next page, a label, unread mail and a Gmail search. Normal mailbox pages should change while offline. A full Gmail search can only advance to a known cursor. Check that editing the query starts over and that returning from a thread keeps your page.

## Background sync

1. Use a saved account with more than 500 messages and **Encrypted offline cache** enabled. Verify that the first inbox page opens before the older folders finish. Check that the progress card sits clear of Review and the account controls.
2. Open a message, switch to Calendar, and start an unsent draft. Let a few batches finish. Verify the reader and draft tabs, selection, text and scroll position. Confirm that page ranges and counts grow as the local index fills.
3. Click the card, close details with **Esc**, then click **−**. Check the toolbar indicator, the sidebar restore control in details, the narrow window layout, both themes, Reduce Motion and Reduce Transparency.
4. Record the count and quit normally. Disable networking and reopen. Check that already downloaded pages and message bodies open, with the previous count intact. Reconnect and verify the import advances. Leave the app running for this check. Explicitly removing saved mail should clear the checkpoint. Signing out should leave a retained encrypted mail index available for the same Google identity.
5. The Blood tests replay a rolling quota window for 28,000 messages, mixed success and throttle responses, expired Google cursors, unavailable credentials and progress controls. The desktop provider tests interrupt both a second listing and an in-flight IMAP range after a legacy login reconnects through **Settings → Privacy → Google access**. They relaunch with separate provider connections and verify that the upgraded refresh token and the uncommitted range are reused, including when the existing keyring entry is read-only. A new account without a usable keyring remains session-only.
6. Sign out partway through an IMAP range and return with the same account. Verify the app resumes at the range boundary. Repeat after a full sync and send a new message while signed out. Only the new message should need a body download. Confirm that another Google subject with the same address sees a separate index and that **Remove saved mail…** clears both while signed out.
7. Use a disposable account with more than 1,000 people. During **Indexing contacts**, open Compose, highlight an address, then let another page arrive. The same address should stay highlighted. Quit during contact indexing, relaunch and verify only missing pages load. Check that the last person on the final page appears in Compose and Ask AI.
8. Test a multi-service receipt, two different services billed through the same provider, a one-time order, an incoming merchant payment and a receipt with a Meet link. Verify each recurring plan appears once with its own price. In the reader, alternate dark and light mode. Neutral backgrounds and text should adapt while colored sections and images keep their appearance.

### Replay a large mailbox

Run `./tools/measure-import.sh` from the repository root on macOS or Linux with the normal Blood build dependencies. It compiles a separate program in a temporary directory, creates a disposable encrypted library and removes it on exit. It leaves the desktop profile and Google credentials untouched. The standard sync replay compares its halfway estimate with the remaining time on the simulated Gmail quota clock.

Run `./tools/measure-import.sh --bulk` for the automatic IMAP path. The synthetic account has 99,000 inbox messages, 600 in Spam and 400 in Trash. It reads a mixed first page, simulates a quit after 25,088 headers, rewinds to the encrypted checkpoint and finishes the scan. Verification walks 200 Gmail API pages of 500 IDs each, rejects any redundant metadata request, reopens the finished index and checks every ID, body pointer and folder flag. Only the newest five bodies are available at this stage. The benchmark reports local elapsed time, the slowest processing slice and the transfer size. The desktop yields between slices of up to 35 headers and commits the range once every block is ready. Run `./tools/measure-import.sh --paced` to include the desktop CPU budget between slices without simulated network delays. The replays report peak process RSS and check processing time against a separate stopwatch. The timed replay compares the remaining time shown after restart with the actual time to completion. It also checks that a forecast is available while verifying the last 100 pages. No connection to Google is made.

To add transfer time, run `./tools/measure-import.sh --wire` with the OpenSSL command-line tools installed. The test runs with the CPU budget enabled. It starts a temporary TLS server on loopback and points only the disposable client at it. It adds 250 ms per request and paces IMAP response bytes at 10 Mbit/s. The 200 REST pages use the same request delay with local responses. This measures a controlled workload, including a restart. Gmail processing time, user-specific message sizes, throttling, full bodies and attachments are outside the measurement.

The default replay supplies 27,922 synthetic messages in distinct conversations. It opens Inbox at 35, injects a throttle after 210, reconstructs the app from disk, verifies the retry deadline and resumes at the first missing ID. It simulates a second interruption after writing an updated index segment and before publishing the new checkpoint. It then verifies the prior index, finishes the background body downloads, reopens the finished index and checks the IDs and order on all 798 pages and the last body.

The replay then appends two conversations. It retrieves nine replies in reverse order with one full thread request. That case spends 120 [Gmail quota units](https://developers.google.com/workspace/gmail/api/guides/quotas) compared with 540 for nine full message requests. The second response omits a middle reply. After restarting, the replay fetches just that reply and checks the exact stored body for each of the twelve IDs. The Blood tests also cover deleted rows, unexpected messages in the response, duplicates, oversized threads and turning off the cache while a request is queued.

The local processing times include fixture generation and storage. The separate quota clock advances instantly between eligible requests. Neither measures Google network speed, real message sizes or desktop memory.

An upgrade check used the cache writer from `1fe2cd8` with 1,085 synthetic messages spanning three original index segments. After loading that profile, the current writer updated one row in each segment. Both the previous and current checkpoints restored all IDs, the expected labels and sampled bodies. Only the new checkpoint showed the changed flags. After an upgrade, use the new app to read the cache.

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

Blood 0.0.23 is pinned for the desktop. Use Clang 19 or newer with C23 `#embed`. For Linux packaging on Debian, install the compiler and native development tools, X11/XRender/Xext/XRandR (`libxrandr-dev`), XInput2 (`libxi-dev`), FreeType, Xft, Fontconfig, HarfBuzz, libsodium, curl headers, OpenSSL 3, mbedTLS, nghttp2 and zlib development packages. Install libsecret tools with a working Secret Service for saved sign-in, Zenity for file selection, libjpeg and libpng for contact pictures, and Xvfb, xdotool, xclip, `x11-xserver-utils`, curl, Clang++, XTest, unzip and D-Bus tools for the desktop tests. Leave loopback port 8789 free for the booking test. Regenerating icons requires pkg-config, Cairo and librsvg’s `rsvg-convert`. The website and Worker also need `wasm-ld`, Blood 0.0.28 and Node.js 22.2+ for the WebAssembly hosts.

```sh
blood pkg fetch
blood check
blood lint
blood test
tests/native_checks.sh
bash tests/release_signing.sh
tests/updates
(cd tools/release-tool && blood test)
(cd tools/assets && blood test && blood run -- icons --check && blood run -- sounds --check)
(cd booking && blood pkg fetch && blood test)
(cd relay/probe && blood test)
blood toolchain install 0.0.28
./relay/build.sh
(cd relay/worker && blood test)
(cd relay/integration && BLOOD_NO_VERDICT_CACHE=1 blood test)
(cd site && ./build.sh && BLOOD_NO_VERDICT_CACHE=1 blood test)
tools/package-linux.sh
export BLOODMAIL_BIN="$PWD/dist/Bloodmail/bloodmail"
(cd tests/harness && blood pkg fetch && BLOOD_NO_VERDICT_CACHE=1 blood test --timeout 240)
(cd tests/harness && blood run desktop.main -- --welcome --scale 2 --seconds 6 --hz 60)
(cd tests/harness && blood run desktop.main -- --full-inbox --scale 2 --seconds 6 --hz 60)
(cd tests/harness && blood run desktop.main -- --full-inbox --plain --scale 2 --seconds 6 --hz 60)
(cd tests/harness && blood run desktop.main -- --latency --full-inbox --scale 2 --samples 80)
(cd tests/harness && blood run desktop.main -- --sync --headers 512 --contacts 20000 --attachment-kib 25600 --download-kib 25600 --https compact --details --keyring)
```

Pass `--check-budget` to the Blood measurement driver for the desktop or sync workload to report each overrun in the JSON output and return a nonzero exit code. The optional Linux profile build also needs compiler-rt and llvm-profdata matching Clang, xauth and timeout. Set `BLOODMAIL_PGO=required` for a reproducible check that fails when the training step is unavailable. Use `BLOODMAIL_PGO=off` to check the standard release separately.

The desktop tests use a private X server and inspect rendered pixels. The latency probe checks each transition’s first changed pixel and the settled result. The Mac display list test runs with Apple Foundation or GNUstep and verifies which controls need redrawing. Checking the native glass material requires a Mac.

To check Windows text measurement, clipping, alignment and blending at 100%, 125%, 150% and 200%, run this from a Developer PowerShell with Clang 19+ and the Windows SDK:

```powershell
clang -std=c23 -Inative -DWIN32_LEAN_AND_MEAN -DNOMINMAX -DUNICODE -D_UNICODE -DCOBJMACROS tests/windows_text.c native/fonts.c native/families.c native/photo.c -lgdi32 -luser32 -lole32 -lwindowscodecs -luuid -o "$env:TEMP\windows-text.exe"
& "$env:TEMP\windows-text.exe"
```

The provider suite uses simulated Google responses, a disposable home and local callback. The optional keyring test uses a private D-Bus session and a disposable GNOME keyring. The HTTPS measurement fetches Google’s public Gmail discovery document to load the real TLS stack. Its mailbox, uploads and downloads use synthetic data.

For the app updater, run the [local installer and release checks](releases.md#local-verification). The tests stage synthetic packages away from this checkout and use disposable signing keys.

## Release measurements

### Calendar event card

On 29 December 2026 the Linux profile included opening **Design review** and its RSVP menu in the offline demo. Across three fresh launches per build at 2×, opening both surfaces increased mean process RSS by 0.47 MB with this profile and 1.15 MB with the previous profile. The measurement starts with the calendar visible and the pointer over the event.

In a separate 2× replay with Blood mode enabled, the open card used 0% CPU with no RSS growth over five idle seconds. Repeated open and close actions peaked at 1.70% of one core over a one-second window. Total RSS reached 9.55 MB in the calendar replay and 11.46 MB in the 512-message full-inbox replay, above the [8 MB peak target](performance.md). The full-inbox replay peaked at 2.82% of one core.

### Titlebar and calendar revision

The 29 December 2026 build measured 5,915,952 bytes for the full profile-optimized Linux package and 7,619,584 bytes for the Windows x64 cross-build including the embedded icon. The Linux 2× full-inbox replay used 0% CPU and 9.65 MB RSS in the quiet inbox. Its peak one-second CPU reading was 2.83% and the highest observed RSS was 11.38 MB. Both measured packages fit the 10 MB limit. Resident memory exceeded the [target](performance.md). The Apple Silicon package still needs a native Mac check.

### Desktop updater and drop animation

On 29 December 2026, the app at `38d1aad` measured 5,877,392 bytes for the full Linux x86-64 package and 7,567,872 bytes for the Windows x64 cross-build including its icon. The Windows executable ran under Wine. Both reported `0.1.0`. The native Mac and Windows packaging jobs are reserved for a future tag.

The 2× Linux desktop replay used a 1140 × 708 logical window, a synthetic full inbox and the default effects. The quiet inbox used 0% CPU and stayed at 9.53 MB RSS. Typing reached 11.17 MB resident memory. The highest rolling one-second CPU reading was 3.35% during pointer movement. The two measured packages fit the 10 MB limit. Memory and peak CPU exceeded the [performance targets](performance.md).

### Earlier baseline

These results come from the 29 December 2026 desktop code at `575a96f`. Sizes use decimal MB. The [performance requirements](performance.md) cover the complete package, active CPU and resident memory. Disk size and RAM are independent checks.

| Package | Complete size | Verification |
| --- | ---: | --- |
| Linux x86-64, profile optimized | 5,198,736 bytes | Packaged, launched and tested in Xvfb |
| Linux x86-64, standard | 5,045,296 bytes | Packaged with `BLOODMAIL_PGO=off` and passed the MCP smoke test |
| Windows x64, cross-built test executable | 6,874,624 bytes | Includes the icon. Tested sign-in setup with synthetic data, restart and 48 resize steps in Wine |

The size gate accepts exactly 10,000,000 bytes and rejects one byte more. The Windows SDK package and a signed macOS app still need native checks. Cross-compiling the Apple Silicon application code on Linux does not measure AppKit, the signed helper or the final Mac bundle.

### Desktop replay on Linux

The profile-optimized release used a 1140 × 708 logical window. Each desktop run used 512 synthetic messages, six seconds per input phase and 60 inputs per second. It included hovering, scrolling, opening and closing messages, switching calendar views and typing in a floating composer. CPU counts all app threads relative to one logical core. RSS includes resident shared libraries. The X server runs separately.

| Workload | Scale | Settled RSS | Peak RSS | Highest one-second CPU |
| --- | ---: | ---: | ---: | ---: |
| Welcome and permissions | 1× | 7.96 MB | 8.49 MB | 0.78% |
| Welcome and permissions | 2× | 7.94 MB | 8.53 MB | 0.79% |
| Inbox with Blood mode | 1× | 8.81 MB | 10.73 MB | 1.66% |
| Inbox with Blood mode | 2× | 8.83 MB | 10.76 MB | 1.99% |
| Inbox without Blood mode | 1× | 9.67 MB | 10.46 MB | 1.69% |
| Inbox without Blood mode | 2× | 9.58 MB | 10.42 MB | 2.62% |

The welcome replay includes opening Privacy & permissions. The Blood mode off runs include an earlier visit to Settings to change the preference. The inbox and welcome idle phases reported 0.0% CPU and no RSS growth. A separate 60-second run at 2× recorded no CPU time and held steady at 8,716,288 resident bytes.

**The app exceeded the 3–4 MB normal and 8 MB peak RSS targets.** The desktop input replay stayed within the 3% CPU target with Blood mode enabled. The sync and transfer tests below exceeded that CPU target.

### Interaction latency

| Action | First change, median | First change, 95th percentile | Target pixel, median |
| --- | ---: | ---: | ---: |
| Next page | 7.22 ms | 11.24 ms | 7.22 ms |
| Open email | 7.79 ms | 13.60 ms | 7.79 ms |
| Compose | 24.38 ms | 28.28 ms | 195.21 ms |
| Switch to Calendar | 8.81 ms | 11.71 ms | 121.23 ms |
| Quick Find | 11.30 ms | 28.72 ms | 11.30 ms |

Each action ran 80 times after three warmups at 2× scale. The test samples a pixel in the native window from key injection through its first change and then its expected value. The probe checks that the target color holds for 35 ms and reports the first frame of that interval. This separates initial feedback from the floating composer's fade. The measurements exclude physical display latency and Google round trips.

### Contacts, attachments and import

The instrumented release used the compact HTTPS and font libraries, a synthetic provider, encrypted storage and an isolated GNOME keyring. It loaded 20,000 saved contacts and 512 headers, selected the last contact by keyboard, and verified a 25 MiB attachment in each direction byte for byte. The client peaked at **17.67 MB RSS and 11.17% CPU** over a one-second window. The separate keyring helper peaked at 12.69 MB. Only the public discovery request used Google's servers.

A standalone replay indexed 100,000 synthetic headers over loopback TLS with a 10 Mbit/s IMAP limit and 250 ms of added latency per request. It resumed after 25,088 messages, checked 200 API pages and finished in **5 minutes 49 seconds**. The forecast on restart was 274 seconds and the remaining work took 273.6 seconds. Only the five newest bodies were downloaded. The fixture generated the REST responses locally.

That process used 5.43 CPU seconds over 349.41 seconds of elapsed time and peaked at **37.31 MB RSS**. A separate process-clock sample observed a one-second CPU spike of 23.28% when the test reopened the finished index and validated every ID, body pointer and folder flag. The unpaced local replay without TLS peaked at 25.97 MB. These measurements include the test harness and system libraries loaded by the process. Real Gmail timings and memory depend on message sizes, system resources and the network.
