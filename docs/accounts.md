# Accounts and local storage

Keep multiple Google accounts signed in on one device and switch mailboxes seamlessly from the sidebar or keyboard.

## Multiple Google accounts

### Adding an account

1. Click the avatar beside the window controls and choose **Add account** to reuse the current OAuth client (or use the chevron beside it to choose a different client for that account).
2. Pick the other account in your browser. The current account stays connected if you cancel.
3. If your Google Cloud project is in **Testing**, make sure each address is added under [Audience → Test users](https://console.cloud.google.com/auth/audience).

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

Personalize these bindings in **Settings → Keyboard shortcuts**. Quick Find keeps its own numbered filters.

### Isolation and background behavior

- Bloodmail reopens the last selected account on launch.
- Each account has its own isolated mail, calendar, contacts, drafts, attachments, settings, AI credentials, and send queue.
- Switching accounts saves unsent drafts locally; pending changes and sends finish in the background under the account that started them. With offline caching on, the selected mailbox opens immediately from its local index while Gmail catches up.
- While Bloodmail runs, inactive accounts still fetch recent Inbox mail and unread counts even with [new mail alerts](live-mail.md#multiple-accounts) turned off. Queued sends take priority, and clicking an alert opens its original mailbox and message.
- Full indexing, calendar sync, AI processing, and agent access follow the active account. Check **Scheduled** in the sending account if the app was closed at send time or delivery could not be confirmed.

## Connecting and disconnecting

- **Browser sign-in:** Sign-in runs in your default browser. If you cancel there or close the tab, use **Cancel sign-in** or **Escape** in Bloodmail. If Google refuses access, check your project, enabled APIs, and test user list. Managed Workspace accounts may require administrator approval.
- **Credential vaults and encryption:** Bloodmail uses macOS Keychain, Linux Secret Service, or Windows Credential Manager. The system vault protects the encrypted list of connected accounts, and each mailbox has its own data key. On macOS, data is stored in `~/Library/Application Support/Bloodmail`.
- **Sign out:** Affects the selected account only—removing its saved login, provider keys, local drafts, and send queue (resolve unsent mail first). Other connected accounts stay signed in.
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
