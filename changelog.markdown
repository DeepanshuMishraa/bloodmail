# Bloodmail

## 1.6.4

- `pencil-square` **Write in a floating draft or a tab** — Click Aa for formatting, links, lists and quotes. Expand the draft into its own tab and bring it back without losing your place or undo history.
- `reply` **Keep the original in view** — Click the sender to fold or reveal the message below your reply. Scroll and copy from it independently. Forwards show the original once, with a pencil to edit it.
- `inbox` **Scan your inbox more easily** — Detailed rows give the sender, subject and preview their own lines. The list grows with wide windows. Drag the divider to set a width or double-click to reset it.
- `users` **Keep private notes on conversations** — Create a team in Settings → Team to organize follow-ups under emails. Notes stay on this device. Mentioning someone doesn’t send them a message or invitation.
- `bell` **Manage mail from notifications** — Archive, mark as read or delete mail from notifications on Mac and supported Linux desktops. Mute labels and folders in Settings → Notifications.
- `envelope` **Open email links in Bloodmail** — Set Bloodmail as your default email app on Mac or Linux. Email links open an editable draft with any recipients, subject and message supplied by the link.
- `palette` **Follow your Omarchy theme** — On Linux, choose Omarchy under Settings → General → Appearance to match your desktop colors and accent as you switch themes.
- `calendar` **Spot calendars in the sidebar** — Calendar icons now use the same monochrome style as the inbox sidebar.
- `monitor` **Switch windows without a flash** — On Windows, the system title bar no longer flashes over Bloodmail when focus changes.
- `copy` **Copy your version number** — Click the version in Settings → General to copy it to the clipboard.

## 1.6.3

- `monitor` **Zoom in on Mac** — Press ⌘+ to enlarge the whole interface up to 150%, ⌘- to zoom out or ⌘0 to reset. Bloodmail remembers your zoom across restarts without changing the formatting of outgoing mail.
- `envelope-open` **Mark a conversation read when you open it** — Opening a thread from your inbox, search results or a notification clears the unread dot even if an older message was unread. New replies stay unread until you select them.
- `rows-3` **Read clearer message previews** — HTML email previews now show message text instead of tags and styles. This also fixes previews already saved in your Archive.
- `layout-list` **Scroll through long newsletters more smoothly** — Bloodmail redraws the visible part of the message instead of the entire newsletter, keeping text and images in front of their backgrounds.
- `inbox` **Browse large mailboxes faster** — Bloodmail reuses folder order, unread counts and conversation summaries. Moving or restoring a message no longer requires rebuilding every conversation.
- `refresh` **Reopen saved mail faster** — A smaller local index reduces the work needed at startup. Bloodmail upgrades your existing index automatically without downloading your mail again.

## 1.6.2

- `sidebar` **Read beside your inbox** — Wide windows now show the message list and reader side by side. Drag the divider to resize the list, double-click to reset it, or turn off Split view in the View menu.
- `keyboard` **Move between conversations** — In split view, press Up or Down to open the previous or next conversation. The focus bar follows the selected row.
- `filter-lines` **Filter mail in a narrow inbox** — The Unread only button now has more space between the All mail menu and the page arrows, so it’s easier to click the right control.
- `inbox` **See unread mail across accounts** — In Settings → Notifications → App icon badge, choose Count, Dot or Off. The badge follows your combined unread Inbox count on Mac, Windows and supported Linux launchers.
- `bell` **Hear new mail without typing sounds** — Set incoming mail, calendar reminders, typing and interaction sounds separately in Settings → Notifications. Adjust alert volume without changing your device volume.
- `calendar-week` **See overlapping all-day events** — Day and Week views stack events with readable titles. Choose +N more to see the rest. Opening a timed draft no longer adds an empty all-day row.
- `rows-3` **Read tables in newsletters** — Columns line up across rows and leave room for headings, padding and images. A small logo no longer pushes the text beside it onto a separate row.
- `envelope-open` **Manage subscriptions in the reader** — The Manage subscription button now fits its label and shows both rounded edges, even in split view.
- `layout-list` **Scroll more smoothly on Linux** — Touchpads and high-resolution wheels now move in smaller steps. Bloodmail reuses text measurements and can redraw just the pane you scroll.
- `keyboard` **Type with fcitx5 on Linux** — Typing, shortcuts and navigation work on X11 and XWayland without disabling the input method. Composing text inserts only the characters you confirm.
- `user` **See sender photos on Linux** — JPEG photos now appear on Arch Linux and other systems where Bloodmail couldn’t find the installed JPEG library.
- `arrows-expand` **Resize the Linux window more easily** — Grab any edge or rounded corner and follow the resize cursor. You can still resize the free side of a partially maximized window.
- `monitor` **Spot Bloodmail on the Linux taskbar** — The app icon fills more of its tile and stays sharp at small sizes.
- `download` **Install on Arch Linux and CachyOS** — The setup guide now covers the community-maintained bloodmail-bin package. Use your AUR helper to install it and keep it up to date.

## 1.6.1

- `pen-square` **Design a signature for each account** — Format text, add links and logos, or import HTML in Settings → General → Signatures. Pick separate defaults for new mail and replies, or switch signatures while writing.
- `inbox` **Try Bloodmail before signing in** — Choose Try demo to explore a sample inbox offline. Exit demo returns you to setup, where each provider has a guide and a list of what you’ll need.
- `sun` **Start in Quiet mode** — New installations start without liquid edges or interaction sounds. Choose Classic in Settings → General or turn either effect on separately. Existing choices stay in place.
- `star` **Choose where starred mail goes** — Inbox now shows the newest messages first. Turn on View → Pinned first to group starred mail at the top. The setting follows you across accounts on this device.
- `eye-off` **Decide when images load** — New profiles block remote images, filter likely tracking pixels and leave sender photo and company lookups off. Load once applies only to the open message, even if mail refreshes while you decide.
- `shield-alert` **Review agent changes before they happen** — MCP starts off. When you enable it on a new profile, writes wait for approval unless you explicitly allow Run without review in Settings → Agents.
- `envelope-open` **Keep confirmed sends in Sent after a crash** — Bloodmail saves the Sent entry and receipt before clearing the outbox. An interrupted send with an uncertain result won’t be retried automatically.
- `rows-3` **Read cleaner inbox previews** — Invisible padding in newsletters no longer appears as rows of boxes or bars. The fix also applies to cached previews without another sync.
- `keyboard` **Read and reply with Orca on Linux** — Navigate setup, messages, replies, dialogs and settings with the keyboard. Screen readers can follow focus, read message text and announce selections.
- `monitor` **Adjust Linux display scale** — Choose 100%, 125%, 150%, 175% or 200% in Settings → General. Auto follows the display as you move the window between monitors.
- `download` **Install with APT** — Debian 13 and Ubuntu 24.04 now have separate amd64 packages. Choose the matching .deb for desktop integration and use APT to install upgrades.
- `refresh` **Update the portable Linux app** — The ZIP no longer needs older system versions of libsodium or libmbedcrypto. Bloodmail explains blocked updates and supports update verification with mbedTLS 4.
- `bell` **Check reply reminders consistently** — Sending, syncing and Review now share the same rules for follow-ups. Tests cover replies from yourself, duplicate deliveries and incomplete threads after a restart.
- `check-circle` **Catch regressions before release** — Pull requests now run Linux checks automatically. Desktop tests also cover crashes during sends, account switching and marking mail read after a Proton Mail Bridge import.

## 1.0.6

- `lock` **Connect Proton Mail** — Choose Add account → Proton Mail and enter the password generated by Proton Mail Bridge. Bridge requires a paid Proton Mail plan and must run on this computer.
- `inbox` **Add a POP3 inbox** — Choose Other mailbox → POP3 to download mail and send through SMTP. Marking, archiving or deleting mail here leaves the server copies untouched.
- `refresh` **Gmail sync past the first 35 messages** — Valid draft IDs no longer interrupt the import. Bloodmail retries an incomplete list once and shows where sync paused if it happens again.
- `globe` **Pick a time zone in Schedule Send** — On Mac, the menu now opens above the scheduling panel so you can see and select the first results.
- `monitor` **A clearer Windows title bar** — Only one set of minimize, maximize and close buttons appears when window transparency is on.
- `keyboard` **Scroll smoothly through What’s New** — The list moves as you scroll, follows trackpad momentum on Mac and keeps keyboard focus on the page buttons.
- `file-text` **Find setup and troubleshooting guides** — The website links directly to What’s New and Fastmail setup. The guides cover Proton Mail, POP3, Gmail sync recovery, background mail and image privacy.

## 1.0.5

- `repeat` **Keep mail running in the background** — Turn on Run in background in Settings → General to keep syncing after you close the window. New mail alerts follow your notification settings. Quit stops sync.
- `eye-off` **Keep photos, skip likely trackers** — In Settings → Privacy, leave Load remote images on and enable Block likely tracking pixels. A unique photo URL can still reveal when you open mail.
- `globe` **Send on their time** — Choose the recipient’s time zone in Schedule Send. Compare both clocks and pick their next workday.
- `bell` **Follow up on a thread** — Choose “If no reply” or “Always” while composing or from Sent. Due reminders appear in Review.
- `bookmark` **Save your best replies** — Save snippets for each account and fill in the recipient’s first name automatically.
- `magnifier` **Run commands in Quick Find** — Type > to see actions for the current screen, complete with your keyboard shortcuts.
- `filter-lines` **Make your own inbox views** — Save filters as named views and see unread counts change as mail arrives.
- `tag` **Label mail automatically** — Preview which messages match a rule before applying it. Include cached mail if you like. Labels stay on this device.
- `calendar-check` **Share a booking link** — Let guests pick a time with a self-hosted, single-use link. Revoke it from Insert availability.
- `sparkles` **Start with a suggested reply** — Turn on reply suggestions to see options in the reader. Pick one to edit before sending.
- `pencil-square` **Have a draft waiting** — Opt in to local drafts for new Gmail messages. Exclude senders and review each reply before sending.
- `keyboard` **Set your own shortcuts** — Customize the keys for snippets and suggested replies in Settings → Shortcuts.
- `shield-alert` **Choose how agents act** — Authorized MCP tools now act without review by default. Require approval per account in Settings → Agents.
- `monitor` **A clearer first run** — Welcome controls fit smaller windows, Windows setup text is sharper, and Linux X11 starts at 100% scale.
- `file-text` **Search the documentation** — Choose Read the docs on the Bloodmail website to browse setup, shortcuts, privacy and developer guides. Searches stay in your browser.
- `gear` **More of Bloodmail runs on Blood** — The open-tracking relay, booking server, release tools and desktop test workflows have moved from JavaScript to Blood.
- `envelope-open` **Revisit what’s new** — See release notes after an upgrade or reopen them in Settings → General, even when you’re offline.
