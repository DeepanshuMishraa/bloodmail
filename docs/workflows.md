# Workflows and shortcuts

Jump to [saved views](#saved-views-and-automatic-labels), [Quick Find commands](#quick-find-commands), [snippets](#reply-snippets) or [scheduled sends and follow-ups](#snooze-and-follow-up-reminders).

> **Platform note:** Replace **⌘** with **Ctrl** on Windows and Linux unless noted otherwise.

## Inbox, reading and conversations

![Bloodmail inbox in the offline demo](bloodmail-home.png)

- **Inbox:** Collapse the sidebar with **⌘B**, refresh with **⌘R**, right-click a message for actions, or click sender avatars to multi-select and label, archive, star, or undo. Click the count beside a sender to open the conversation.
- **Row detail:** Narrow lists put the sender, subject and preview on separate lines. Wider lists use compact rows unless you enable **Settings → General → Detailed rows**. Categories such as Delivery are plain text. Buttons let you copy a sign-in code or jump to team notes.
- **Split view:** On wide windows, the inbox grows with the window beside the open message. Drag the divider or focus it and press **←** / **→** to keep a specific width. Double-click the divider or press **Home** to restore automatic sizing. Turn split view on or off in **View → Split view** or **Settings → General → Split view**. Narrow windows use the single-pane view.
- **Inbox sorting:** Inbox is newest-first by default. Turn on **Settings → General → Pinned first** (or **View → Pinned first**) to keep starred messages in a **Pinned** section at the top of Inbox instead. The setting is remembered on this device.
- **Advance after clearing:** Turn on **Settings → General → Advance to next email** to open the next eligible conversation in the current list after Archive, Trash or Snooze in the reader. It stays within the current ordering, skips other rows in the same conversation, stops at the end instead of wrapping, and keeps Undo available. Off by default.
- **Conversations:** Click a row to open an email. Use **[** and **]** to step through messages, **Shift+Return** to expand or collapse all, and **•••** to reveal quoted text. Reply targets the message with the ring around its sender.
- **Preview a thread:** In a wide reader, each mark beside the subject matches a sender on the timeline. Glide over marks to preview messages and known attachments without marking anything read, or click/drag-and-release to open one. With the strip focused, use **←** / **→**, **Home** / **End**, then **Return** to open or **Esc** to leave.
- **Pages:** Use the arrows or **[** and **]** to change pages, or click the range / press **⌘G** to jump to a page. Mailbox pages and labels open locally as messages arrive; full Gmail searches can still request additional results. **⌘A** selects only the current page.
- **Tabs:** Click **×** to close a tab without switching to it, or press **⌘W** to dismiss the frontmost panel or close the active view (you'll be asked before discarding edits). Reopen Calendar from the mail sidebar, **View options**, or the [navigation shortcuts](accounts.md#multi-account-shortcuts). The last mailbox stays open. **⇧⌘W** closes the window.
- **Sent and receipts:** Click the status beside a sent message to inspect its [receipt timeline](integrations.md#sent-mail-and-receipts). [Open tracking](../relay/README.md) applies to outgoing mail for this account on this device. It’s separate from [blocking tracking pixels](remote-images.md) in mail you receive.

### Saved views and automatic labels

Choose **All mail → New view**. Name the view and enter an exact sender domain (`acme.com`), pick a label, or use both to match either. **Exclude newsletters** is on by default. Views stay on this device for this account; an unread email counts once in each matching view.

Press **V**, then **1–9** for a saved view, or use **↑** / **↓** and **Return**. **Esc** from the list returns to All mail. To rename, reorder or delete a view, open it, click its name and choose **Edit view**. Deleting a view never changes mail or labels.

For a more precise saved search, click **+** beside **Smart lists** in the sidebar or choose **All mail → New smart list**. Give it a name and conditions using the same syntax as search (`from:acme`, `subject:invoice`, `has:attachment`, `is:unread`, `label:name`, words, or `-` before a condition to exclude it), then choose whether **all** or **any** condition has to match. **Exclude newsletters** is on by default. Smart lists group conversations, show unread counts in the sidebar and under **V**, and never move mail out of its folder. Press **Esc** from the list to return to All mail. To rename, change the conditions or delete a smart list, open it, click its name and choose **Edit smart list**. Lists and their rules stay on this device for this account; under **V**, the first **1–9** keys open saved views and the following keys open smart lists.

To label matches instead of just filtering the inbox, choose **Labels → New automatic label**. [Preview the rule](intelligence.md#automatic-labels) against cached mail before saving. These labels stay on this device and don’t require a model.

### Quick Find commands

Press **⌘K** to search cached mail, deliveries and calendar data (try `what needs a reply?` or `when am I free tomorrow?`). Press **⌘Return** for a full Gmail search.

Type `>` followed by a command, such as `>reply` or `>save draft`, to search actions only. Unprefixed queries also show a labeled **Actions** section beneath matching mail, so typing `snooze` or `done` finds the command without hiding a matching email. Use **↑** / **↓** to choose a mail result or action deliberately, **Return** to open or run it, and **Esc** to return to your mail. Quoted text and search operators still search mail without actions.

## Composing, replying and attachments

![Compose with a selected contact, a subject and an expanded writing area](bloodmail-compose.png)

- **Compose:** Press **N** in Mail or **⌘N** from any other view to write over your current tab (in Calendar, use the pencil beside the sidebar toggle). Click the outward arrows or press **⇧⌘Return** for a dedicated writing tab. Click the inward arrows beside **×** to return to the floating draft without closing it.
  - Type an address or press **↓** on a blank **To** line to show recent contacts. Use **↑**, **↓**, and **Return**, or the number shown beside a contact (**⌘** on a single-account Mac, **Alt** on Linux and Windows).
  - Type a subject and press **Return** to start a new conversation, or use **↓** and **Return** to continue a suggested thread with the chosen recipients.
- **Write and reply:** Press **R** (Reply), **Shift+R** (Reply all), or **F** (Forward) to open a floating draft. Expand to write beside the original when space permits. Use the pane icon or **⇧⌘Return** to hide or show the original. The inward arrows return to the floating draft from either view.
  - In a floating reply, click the sender row below your draft to collapse or reveal the original. Scroll or copy text there without changing your reply. The preview isn't added to the outgoing reply. In small windows the editor and attachments take priority.
  - A forward includes the original text once, even when its preview is collapsed. **Select All** in the message area selects your introduction while the original is shown separately. Click the pencil next to the original to edit the forwarded text inline.
  - Click **Aa** for formatting, lists, links, quotes and undo/redo. Formatting appears as markers in the editor. Saved drafts keep those markers; sent messages include styled HTML and a plain-text alternative. To send literal markers, put a backslash before each one, for example `\**not bold\**`. The original text below a forward stays literal.
  - Use the paperclip or **⇧⌘A** to attach files. **More options (…)** contains snippets, availability, signatures, reminders, open tracking when available, and discard.
  - Save a draft with **⌘S** or choose the arrow next to **Send** to schedule delivery.
  - For a reservation instead of a time suggestion, choose **Insert availability → Create booking link**. This requires the optional [self-hosted booking bridge](../booking/README.md). Return to the same menu in any draft to revoke an unused link.
  - The eight-second **Undo** countdown follows the send deadline (when Reduce Motion is on, numbers change without rolling).

![A reply beside the original email](bloodmail-reply.png)

- **Attachments:** Drop one or more files into a new message, reply, reply all, or forward (even before typing an address, or onto the editor in split view). Click a file to preview it or **×** to remove it.
  - **Forwarding files:** **Forward** carries the selected message’s ordinary file attachments automatically. Hidden inline images, signature logos and remote pictures stay with the original body, and files from other messages are never added. Each file card shows its name, size and loading state. If a file cannot be fetched, is unavailable or offline, the card shows **Retry** and the draft stays open; remove it with **×** or retry before sending. A partial set is never sent silently.
  - **Reply with files:** **Reply** and **Reply all** leave original files off by default. Choose **More options (…) → Include original files** to add the selected message’s ordinary files and see exactly what will be sent. Remove any file before sending.
  - Attach up to **8 files** totaling [25 MB](https://support.google.com/mail/answer/6584) (your Workspace administrator may set a lower limit). An over-limit forward stays in the editor until you remove files.
  - Bloodmail streams encrypted files when sending and saving drafts, and downloads large attachments up to 25 MB. Attachment bytes stay out of draft recovery and the outbox. File selection survives expand/collapse, saved-draft reopen, **Undo Send** and **Scheduled** sends. If a batch fails, existing attachments stay intact.

### Signatures

In **Settings → General → Signatures**, add up to eight named signatures for this account. Choose separate defaults for **New messages** and **Replies & forwards**, or choose **No signature**. Your previous plain-text signature stays in use until you save changes.

- In **Write**, select text to style it or add a web, `mailto:` or `tel:` link. Use **⌘B**, **⌘I**, **⌘U** and **⌘K** (Ctrl on Windows and Linux). Switch between **Light** and **Dark** to preview your changes.
- **Import HTML** opens a UTF-8 file, or you can paste markup in **HTML**. The editor keeps supported inline styles and tables, strips unsafe markup and never downloads remote images. Use the image button to add a local PNG or JPEG (up to three, 128 KB each) or to provide a missing `cid:` logo.
- In a draft, choose **More options → Add signature** or **Signature: [name]**, or press **⇧⌘G** to switch or remove it. Saved drafts retain their own copy. The signature library stays on this device; the selected signature and inline images travel with a saved server draft or sent message, along with a plain-text alternative.

### Reply snippets

Choose **More options → Insert snippet** in a draft or press **⌘T**. Search by name or wording, use **↑/↓** and **Return** to insert at the caret, then **⌘Z** to undo in one step.

- Select draft text first to reuse it. In the picker, **⌘N** creates a snippet and **⌘E** edits the selected one. Use **⌘S** to save or the trash icon to delete.
- Search for `snippets` in **Settings → Shortcuts** to change, clear or restore these four shortcuts. Changing **New snippet** or **Save snippet** won’t change the shortcuts for creating or saving a draft.
- **+ First name** inserts `{{first_name}}`. Bloodmail uses a single recipient’s local contact or verified reply name, never a guess from their email address. Replace any highlighted `«First name»` before sending or scheduling.
- Snippets stay on this device, separate for each account. The sample account and session-only sign-ins keep them until you quit.

### Snooze and follow-up reminders

- **Snooze:** Press **H** on an inbox conversation or choose **Snooze**. Type a time such as `in 45m`, `tomorrow 9`, `Fri 15:30` or `2027-01-05 15:30`; the dialog previews the resolved date, time and zone before accepting. Invalid, past, skipped or repeated local times are rejected. Four quick presets are editable in the dialog (**Edit presets**), **Pick date** / **Pick time** open the keyboard picker (also **Alt+↓** / **Shift+Alt+↓**), and **Ctrl+1**–**Ctrl+4** choose a preset. Snoozes run on this device while Bloodmail is open. Open **Review → Later** to inspect, **Change** or **Bring back** a snooze; Undo is available after snoozing, changing or removing one.
- **Schedule send:** Press **⇧⌘S** in a draft. Choose the recipient’s time zone to compare their next weekday at 09:00 with your local time. **Use time** fills the fields; **Schedule** confirms. [Keep Bloodmail running](sync-and-reading.md#local-scheduling-caveat) and your device awake.
- **Remind me:** Choose **More options → Remind me** in a draft, or click the bell on a sent message. Choose a local date and time, then **If no reply** or **Always**. Click the bell in a draft to edit an existing reminder. Draft reminders start only after a confirmed send. A newer incoming reply in the thread cancels **If no reply**; another message from you does not.

## Calendar, events and deliveries

![Week view with the calendar sidebar and a striped delivery slot](bloodmail-calendar.png)

- **Calendar:** Click **Calendar** in the mail sidebar or press **⌘2** (**⌥⌘2** with multiple accounts) to return to your previous view and scroll position.
  - Pick a date in the sidebar. Click a colored icon or its calendar name to hide that calendar. Hidden calendars show a muted icon and a crossed-out eye. Click again to restore them. **+** opens the calendar list and the option to add a calendar through Google. On smaller screens the sidebar button opens the same list. **Deliveries** and **From mail** have separate visibility controls.
  - Switch views with **D** (Day), **W** (Week), **M** (Month), or **A** (Agenda); press **G** for the date picker.
  - Drag on empty space to create a block. Moving or resizing an existing timed event saves immediately with a 7-second **⌘Z** / **Undo** window; drags update only start and end without sending guest emails (use the editor to notify guests).
  - Select an event to see the time, location, reminders and files. Use **Join the call** or copy the link beside it. Select the guest count to see responses. To open Google Calendar, click the blue event icon on editable events or the Google icon on read-only events when available.
  - Select the response at the bottom of an invitation to choose **Accept**, **Maybe** or **Decline**. With the keyboard, press **Return**, use **↑** or **↓**, then press **Return** to confirm. **Esc** closes the choices without responding.
- **Events:** On wider screens, the editor previews dates, times, and all-day events beside the calendar. Add guests by email, pick a reminder or repeat interval, and choose **Add Google Meet** on supported calendars—or use **Paste link** with a Meet URL or meeting code to reuse an existing room. Guest notifications require confirmation.

<details>
  <summary>See an invitation with a call, guests, and a file</summary>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="bloodmail-event-card.png">
    <img src="bloodmail-event-card-light.png" width="350" alt="Interview with Ana, with the meeting time, call link, room, guest responses, reminder, PDF, notes and RSVP">
  </picture>
</details>

![A pending invitation beside its calendar preview](bloodmail-event.png)

- **Deliveries:** Select an order or its Calendar entry and press **T** for tracking details. Jump to the expected date with the calendar icon, or use **Mark delivered** and **Undo** to correct a missing confirmation. See [Deliveries](integrations.md#deliveries) for supported carriers and optional Shippo checks.

## Review, subscriptions and mailing lists

- **Review:** Press **⌘3** (**⌥⌘3** with multiple accounts) to inspect follow-ups, later items, possible junk, and agent proposals. Review local classifications and give sender feedback.
- **Follow-ups:** [Reminders](#snooze-and-follow-up-reminders) stay on this device under **Review → Later**. At the deadline, conditional reminders wait for a fresh thread check, including after a restart. Open **Review → Today** to reschedule or dismiss a due reminder.
- **Paid plans:** Open a **Paid plans** card under **Subscriptions** to read its billing email. Bloodmail checks authenticated receipts, renewals, and cancellations (including separate products on one receipt). With offline caching running, unresolved billing emails move up the download queue while this tab is open.

![Paid plans with monthly and yearly costs from sample billing messages](bloodmail-subscriptions.png)

- **Mailing lists:** Hover over a sender row to reveal the bell and **Unsubscribe**. Click the bell to mute or unmute locally, select lists across pages to use the toolbar, and click the eye icon to preview unsubscribe destinations before confirming.

![Mailing lists with the actions visible on one row and a crossed-out bell beside a muted sender](bloodmail-mailing-lists.png)

## Intelligence and agent tools

No AI service receives your mailbox by default. Both local MCP agents and Intelligence providers are opt-in:

- **Local MCP agents** (**Settings → Agents**) — Enable local access, connect a trusted client and restart it while leaving Bloodmail running. Approve changes in **Review → Agents**. Enabling **Run without review** lets clients send mail, edit events and permanently delete messages without approval. See [Connect a local MCP client](integrations.md#connect-a-local-mcp-client).
- **Categories and summaries** (**Settings → Intelligence**): Choose **Automatic** (Apple Intelligence on supported Macs), **Local rules**, a desktop agent, a local MCP tool, or an API key for OpenAI, Google Gemini, or Anthropic. **Label history** lets a connected source review [eligible older messages](intelligence.md#include-older-mail); check [what gets shared](intelligence.md#data-sent-for-each-request) first. **Move high-confidence spam in Gmail** is a separate [opt-in for new arrivals](intelligence.md#what-changes-in-gmail).
- **Ask Bloodmail** (**⌘J** / **Ctrl+J** or the title-bar sparkle): Ask about a thread, find mail by sender, check your schedule, or request changes like *"Archive this email"* or *"Email Priya saying Friday works."* Review the account and exact address before approving, editing, or rejecting. See [Ask Bloodmail](intelligence.md#ask-bloodmail).
- **Reply suggestions** (**⌘D** / **Ctrl+D**): With [Suggested replies in the reader](intelligence.md#draft-a-reply) enabled, choose an option to edit. The same shortcut runs **Draft for me** in an empty reply. Both share thread excerpts with your selected model.
- **Background reply drafts** are a [separate opt-in for Gmail](intelligence.md#background-reply-drafts). For eligible new mail, your model receives a short preview before you open the message. Review and edit the local draft before sending.

## Appearance, audio and notifications

- On macOS, press **⌘+** or **⌘=** to enlarge the whole interface, **⌘-** to zoom out and **⌘0** to return to 100%. The **View** menu shows the current percentage. Bloodmail remembers your choice across accounts and restarts. Zoom ranges from 100% to 150% in steps of 10 percentage points. If the window is too small, enlarge it to restore your preferred zoom. Outgoing mail keeps its formatting.
- **Settings** (**⌘,**): Configure themes, privacy preferences, reminders, signatures, **Intelligence**, and **Agents**.
- **Fonts** (**Settings → General**): Set **Interface font** (menus and controls) and **Email body font** (reading and composing) independently. Search installed font families, hover or arrow through live previews, press **Enter** to apply or **Esc** to cancel, and use **Reset** to restore Allo (code keeps Geist Mono). Font choices stay on this device and leave outgoing mail unchanged.
- **Accent color** (**Settings → General → Accent color**): Choose **Monochrome** (follows window appearance: black buttons in light mode, white in dark mode), or Blue, Violet, Rose, Red, Orange, Green, or Teal. The toolbar retains its glass effect where available; calendar colors, mail categories, and destructive actions keep their own colors.
- **Visual preset** (**Settings → General**): New profiles start with **Quiet**: a plain frame and no typing or action sounds. **Classic** turns on Blood mode, typing and action sounds. Mixed choices show as **Custom**. These settings apply across accounts on this device. Neither preset changes your theme, accent, mail or calendar alerts, or Reduce motion setting.
- **Blood mode** adds liquid edges and ruby switches. A new menu, button or toast stays clean until a drop lands on it. Closing the surface clears its coating. **Reduce motion**, including the system setting, keeps the artwork still. Your accent returns to switches when Blood mode is off.
- **Desktop updates** — Bloodmail automatically checks [GitHub Releases](releases.md) at launch. Open **Settings → General → Check for updates** for a manual check and your installed version. Choose **Download now** or **Later**, then **Restart** or **Restart later**.
- **Sounds** (**Settings → Notifications**): Choose [audio feedback](interaction-sounds.md) for incoming mail, calendar reminders, typing and other actions independently. The **Interaction sounds** switch in General only affects actions.
- **Notifications** (**Settings → Notifications**): [Position and preview the banner](live-mail.md#new-mail-notifications), hide message previews, or disable alerts. Clicking an alert opens the email; in the background, your OS handles delivery.
- **Run in background** (**Settings → General**): [Keep syncing after closing the window](live-mail.md#run-in-background). Quit with **⌘Q** or **Ctrl+Q** to stop sync and alerts.

## Keyboard and shortcuts

- **Navigation:** Use **J** / **K** or **↓** / **↑** to browse mail, **Return** to open, and **Esc** to go back. Use **Tab** and **Shift+Tab** to move across visible controls, **Space** or **Return** to activate, and **F6** to jump between the editor and its controls.
- **Customize shortcuts:** Press **?** or **F1** while browsing, or open **Settings → Shortcuts**.
  - Search by command or key, select a row, and press **Return** to record a new combination.
  - Check for conflicts, then press **Return** to save or **Esc** to cancel.
  - Press **Delete** to clear a binding, **Shift+Delete** to restore its default, or filter by **Modified** to review changes.
