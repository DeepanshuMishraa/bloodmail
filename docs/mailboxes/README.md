# Fastmail and switching accounts

Choose a provider on the welcome screen. To add another mailbox, click your avatar in the title bar and choose **Add account**.

## Fastmail sign-in

Choose **Fastmail** and enter your primary Fastmail login address, not a sending alias. Bloodmail sets the IMAP and SMTP servers for you, even if you use a custom domain.

- **In your browser:** Leave **App password** blank, choose **Continue in browser** and approve mail access on Fastmail’s site.
- **With an app password:** Choose **App passwords** to [create one in Fastmail](https://www.fastmail.com/settings/security/devicekeys) with **Mail** access. Paste it into **App password** and choose **Connect account**. Don’t enter your regular Fastmail password in Bloodmail.

## Switching mailboxes

Each account opens in its own inbox. Swipe left or right over the sidebar, click the dots at the bottom, or select an address from the account picker. Use **⌘1–9** on Mac or **Ctrl+1–9** on Windows and Linux to [switch by saved order](../accounts.md#multi-account-shortcuts).

![Account picker showing three synthetic accounts](accounts.png)

| Google | Microsoft | Custom mail server |
| --- | --- | --- |
| ![Gmail inbox](google-inbox.png) | ![Outlook inbox](outlook-inbox.png) | ![IMAP inbox](imap-inbox.png) |

## Marking messages as read

Select the checkmark above the message list. The confirmation uses individual unread messages across all pages in the selected inbox only. You can include archived mail. Messages in Drafts, Spam and Trash stay unchanged. Approval freezes the selected identifiers. An incomplete index blocks confirmation. A partial failure reports confirmed progress so you can sync and retry.

![Read confirmation](mark-read.png)

## How the connections differ

- [Google](../google-setup.md) uses your Desktop OAuth client for Gmail, Calendar and optional Contacts. [Large Gmail inboxes](../sync-and-reading.md#first-sync-and-large-accounts) open while older messages are still indexing.
- [Microsoft](../outlook.md) uses a desktop public client with PKCE and delegated Microsoft Graph access. Mail, contacts and calendar requests use the account’s token. Calendar windows include occurrences returned by Microsoft. Outlook folders are single locations.
- **Fastmail** connects mail only. Its browser authorization does not grant access to calendars or contacts.
- [Proton Mail](../proton.md) uses Proton Mail Bridge on this computer. It requires a paid Proton Mail plan and a Bridge password. The calendar stays on this device and Proton Contacts are not synced.
- [Other mailbox](../custom-mail.md) uses IMAP to sync folders and flags or [POP3](../custom-mail.md#how-pop3-works) to download inbox mail and organize it locally. Both send through SMTP and require a mail password or app password. Only IMAP can sync server drafts and Sent copies, depending on server support. OAuth-only services should use their dedicated connection.
- For either custom connection, enter optional HTTPS collection URLs for a CalDAV calendar and a CardDAV address book. CalDAV supports simple personal events. Manage guest invitations, series and exceptions in the calendar provider. On-device calendars need persistent account storage.
- The same composer builds the optional open-tracking image for each provider. A load does not prove that a person read a message. The client does not treat arbitrary server headers as trusted Google authentication results. Features requiring that evidence, including verified billing and authenticated one-click unsubscribe, may be unavailable.
- The mail index covers saved folders. Live incremental updates on the new connections focus on Inbox. Changes to other folders made in a different client may need a re-index.

The screenshots use disposable data from [the desktop integration test](../../tests/harness/desktop/mixed_accounts.blood). See [testing](../testing.md) for reproduction steps.
