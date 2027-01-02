# Accounts and local storage

Keep Google, Microsoft, Fastmail, Proton Mail and custom server accounts signed in on one device.

## Multiple accounts

### Adding an account

1. Click the avatar beside the window controls and choose **Add account**.
2. Select [Google](google-setup.md), [Microsoft](outlook.md), [Fastmail](mailboxes/README.md#fastmail-sign-in), [Proton Mail](proton.md) or [Other mailbox](custom-mail.md) (IMAP or POP3). Use a separate address for each mailbox.
3. Complete the provider’s sign-in or check the incoming and outgoing hosts. Cancelling leaves the current account connected.

For Proton Mail, enter the username and password from the local Bridge app. If Bridge changes its ports or certificate, open **Settings → Privacy → Proton Mail → Manage** for that mailbox rather than adding the address again.

### Separate inboxes

Bloodmail shows one mailbox at a time. Each account keeps its own inbox, folders, drafts, contacts, calendar and outgoing messages. The account picker shows the addresses, provider logos and unread counts for your connected accounts.

### Mark all as read

Select the checkmark above the inbox to see the account address and the number of unread messages, including replies and messages on other pages. Choose **Include archived mail** to extend the selection within this mailbox. Spam, Trash, Drafts and scheduled messages are excluded. Cancel makes no changes. Approval sends batches to this account only. You can switch accounts while they finish. Messages arriving after the count stay unread.

### Switching mailboxes

- Click the avatar in the titlebar to open the picker. The selected account has a checkmark. Other rows show unread counts or a reconnect prompt.
- With two or more accounts, swipe horizontally on the Mail or Calendar sidebar. A swipe to the left selects the next account. Swipe right for the previous one. Click or drag the centered dots at the bottom, or use Shift with the mouse wheel. Hover over a dot to see its email address.
- Type a name or address to filter the picker, use **↑** and **↓** to move, and press **Return**.
- You can also switch accounts from the address bar at the top of **Settings**.

### Multi-account shortcuts

| Action | macOS | Windows / Linux |
| --- | --- | --- |
| Jump to mailbox by saved order (filtering does not renumber) | **⌘1–9** | **Ctrl+1–9** |
| Open account picker | **⇧⌘M** | **Ctrl+Shift+M** |
| Cycle through accounts | **⇧⌘[** / **⇧⌘]** | **Ctrl+Shift+[** / **Ctrl+Shift+]** |
| Open Inbox, Calendar, or Review (single account) | **⌘1–3** | **Ctrl+1–3** |
| Open Inbox, Calendar, or Review (multiple accounts) | **⌥⌘1–3** | **Ctrl+Shift+1–3** |

Personalize these bindings in **Settings → Shortcuts**. Quick Find keeps its own numbered filters.

### Isolation and background behavior

- Bloodmail reopens the last selected account on launch.
- Each account has its own mail, calendar, contacts, drafts, attachments, AI credentials and send queue. Choose [remote image settings](remote-images.md) and [notification previews](live-mail.md#new-mail-notifications) separately for each account.
- Switching accounts saves unsent drafts locally; pending changes and sends finish in the background under the account that started them. With offline caching on, the selected mailbox opens immediately from its local index while Gmail catches up.
- While Bloodmail runs, inactive accounts still fetch recent Inbox mail and unread counts even with [new mail alerts](live-mail.md#multiple-accounts) turned off. Queued sends take priority, and clicking an alert opens its original mailbox and message.
- With caching enabled, one inactive account at a time can continue [indexing older mail and filling calendar history](sync-and-reading.md#first-sync-and-large-accounts). AI processing and agent access follow the active account.
- **Settings → General → [Run in background](live-mail.md#run-in-background)** applies to the whole device. It keeps Bloodmail running after you close the window. **Quit** stops sync and scheduled sends. If you miss a send or delivery is uncertain, check **Scheduled** in the sending account.

## Connecting and disconnecting

- **Browser sign-in:** Sign-in runs in your default browser. If you cancel there or close the tab, use **Cancel sign-in** or **Escape** in Bloodmail. If Google refuses access, check your project, enabled APIs, and test user list. Managed Workspace accounts may require administrator approval.
- **Credential vaults and encryption:** Bloodmail uses macOS Keychain, Linux Secret Service, or Windows Credential Manager. The system vault protects the encrypted list of connected accounts, and each mailbox has its own data key. On macOS, data is stored in `~/Library/Application Support/Bloodmail`.
- **Sign out:** Affects the selected account only—removing its saved login, provider keys, local drafts, and send queue (resolve unsent mail first). It also permanently deletes that account’s local teams and notes, even when offline mail is kept. Copy any notes you need before confirming. Other connected accounts stay signed in.
  - When the sign-out dialog offers to keep encrypted mail, you can reuse that index on your next verified sign-in.
  - Choose **Remove data…** to erase the local mail as well.
  - On the welcome screen, **Remove saved mail…** clears all signed-out mailboxes.

## Check disk usage on macOS

To see total disk usage for all Bloodmail data (saved messages, drafts, attachments, and photos):

```sh
du -sh "$HOME/Library/Application Support/Bloodmail"
```

To see the size of the encrypted mail cache and indexes alone across saved accounts:

```sh
find "$HOME/Library/Application Support/Bloodmail" -type f \
  \( -name 'mail-*.bm' -o -name 'mailbox.bm' -o -name 'indexes.bm' \) \
  -exec stat -f '%b' {} + | awk '{n+=$1} END {printf "%.1f MiB\n", n/2048}'
```

---

**Next:** [Explore Bloodmail workflows and shortcuts →](workflows.md)
