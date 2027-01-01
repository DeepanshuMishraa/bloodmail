# Connect a custom mail server

Choose **Other mailbox** on the welcome screen or under **Avatar → Add account**. Leave **IMAP** selected to sync folders and flags across devices. Choose **POP3** to download inbox mail and organize it on this device. Both use SMTP to send. Use a device-specific app password if available.

## Mail

1. Enter your complete email address and app password.
2. Choose **Find servers** to look up published settings for the selected protocol and SMTP over HTTPS. Only your email domain is needed. Check both server names before connecting. Enter your host’s actual settings if they differ. Include the port after the hostname.
3. Open **Advanced settings** if the incoming or outgoing username differs from the email address. Enter a separate outgoing password if needed. Leave it empty to use the same password for both services.
4. Choose **Connect account**. Bloodmail verifies both incoming and outgoing authentication. It does not send a test email.

| Service | Example with immediate TLS | Alternative with required STARTTLS |
| --- | --- | --- |
| Incoming IMAP | `imap.example.com:993` | `imap.example.com:143` |
| Incoming POP3 | `pop.example.com:995` | `pop.example.com:110` (STLS) |
| Outgoing SMTP | `smtp.example.com:465` | `smtp.example.com:587` |

For custom ports, use immediate TLS. The operating system must trust the certificate and it must match the server name. Fix the certificate or server name if validation fails. See [encrypted email submission and access](https://www.rfc-editor.org/rfc/rfc8314.html).

### How POP3 works

- Enable POP access at your provider. Bloodmail checks for new mail periodically, not through IMAP IDLE. It requires `USER`/`PASS` over verified TLS and a unique, stable `UIDL` for every message. Bloodmail checks the list against the server’s `STAT` count and stops if IDs are missing or ambiguous. Try IMAP if your server cannot supply stable IDs.
- Bloodmail uses `TOP` for headers when available. Otherwise it streams the message with `RETR` and keeps only the headers during indexing. This can use more bandwidth, especially for large attachments.
- Bloodmail never issues `DELE`. Read, star, archive, spam and trash changes are local. Your provider or another client can still expire server copies. Already downloaded mail stays in your local cache, but missing bodies and attachments can’t be retrieved once the originals are gone. Keep server copies, and save important attachments separately.
- Only the inbox is available over POP3. Search uses locally loaded mail. SMTP sends directly; Bloodmail can’t file a copy in a remote Sent folder or sync server drafts. **Save draft** saves recovery data on this device when storage is unlocked. Keep that draft tab open.
- Reconnect with the same incoming server and username to change a password. A POP3 account is separate from an IMAP account. Clearing the local cache or rebuilding the index can lose local flags and mail that’s no longer on the server.

### Nightmail

Use **SMTP & IMAP → Inbox IMAP & SMTP** to generate an app password with both protocols for a permanent mailbox. Review [Nightmail’s password and retention rules](https://github.com/anomalyco/nightmail/blob/HEAD/docs/keys.md) before generating the first password. Hosted Nightmail uses `imap.nightmail.dev:993` and `smtp.nightmail.dev:465` with the full mailbox address. A self-hosted installation needs its gateway enabled. Use its own published hosts. Send-only API credentials cannot sync an inbox.

### Free Custom Domain Email

Open [Free Custom Domain Email](https://freecustomdomain.email/) and use **Mail apps → Set up a mail app** in the dashboard to generate a password for the mailbox. In Bloodmail, choose **Other mailbox → IMAP** and enter the full mailbox address and generated app password. Set incoming to `mail.freecustomdomain.email:993` and outgoing to `mail.freecustomdomain.email:465` for immediate TLS. Port `587` is also available for SMTP with required STARTTLS.

## Calendars and contacts

Enter the full HTTPS URL of a calendar collection (CalDAV) or address book collection (CardDAV) under **Advanced settings**. Use only services you trust with this mailbox’s username and password. A server homepage or an exported ICS file is not a collection URL.

- A calendar might use `https://dav.example.com/calendars/alex/personal/`.
- An address book might use `https://dav.example.com/addressbooks/alex/contacts/`.
- If you leave CalDAV blank, **On this device** stores personal appointments locally while account caching is enabled. Sign-out or clearing local data can erase these events. A local calendar cannot send invitations.

## Troubleshooting

If incoming mail works but outgoing mail fails, check SMTP authorization, the port and the SMTP username. If the server requires OAuth, choose the dedicated Google or Microsoft option where available. To reconnect with an updated password, open account settings and manage the connection.

[Switch between accounts](accounts.md) · [Microsoft setup](outlook.md)
