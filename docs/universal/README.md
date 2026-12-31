# All Inboxes

Open the avatar in the title bar and choose **Add account**. Connect [Google](../google-setup.md), [Microsoft](../outlook.md) or [a custom mail server](../custom-mail.md). With two or more mailboxes, **All Inboxes** appears in the sidebar. Use the arrow keys to navigate, Return to read a message and Escape to leave the view. Each row has an address and provider icon. Replies, file downloads, local drafts and tracking checks stay with the original account.

![All Inboxes with three synthetic accounts](all-inboxes.png)

## Marking messages as read

Select the checkmark above the message list. The confirmation uses individual unread messages across all pages in the selected inbox or the combined view. You can include archived mail. Messages in Drafts, Spam and Trash stay unchanged. Approval freezes the selected identifiers. An incomplete index blocks confirmation. A partial failure reports confirmed progress so you can sync and retry.

![Read confirmation](mark-read.png)

## How the connections differ

- Gmail retains its existing labels, accelerated import, and verification checks.
- Microsoft uses a desktop public client with PKCE and delegated Microsoft Graph access. Mail, contacts and calendar requests use the account’s token. Calendar windows include occurrences returned by Microsoft. Outlook folders are single locations.
- Other mailbox uses IMAP for folders and mail, SMTP for submission, and optional HTTPS collection URLs for a CalDAV calendar and a CardDAV address book. Server capabilities affect moves, saved Sent copies, draft handling and live notifications. A mail password or app password is required. OAuth-only services should use their dedicated connection.
- CalDAV supports simple personal events. Manage guest invitations, series and exceptions in the calendar provider. On-device calendars need persistent account storage.
- The same composer builds the optional open-tracking image for each provider. A load does not prove that a person read a message. The client does not treat arbitrary server headers as trusted Google authentication results. Features requiring that evidence, including verified billing and authenticated one-click unsubscribe, may be unavailable.
- The mail index covers saved folders. Live incremental updates on the new connections focus on Inbox. Changes to other folders made in a different client may need a re-index. Only mail headers from participating accounts enter the combined page. Body rendering happens after switching to the owning account.

The screenshots use disposable data from [the desktop integration test](../../tests/universal.test.mjs). See [testing](../testing.md) for reproduction steps.
