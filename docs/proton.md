# Connect Proton Mail

Bloodmail connects through [Proton Mail Bridge](https://proton.me/mail/bridge) on macOS, Windows and Linux. Bridge requires a **paid Proton Mail plan**. Keep Bridge running on the same computer as Bloodmail. Bridge supports IMAP and SMTP, not POP3.

## Set up Bridge

1. [Install Bridge](https://proton.me/support/protonmail-bridge-install) and sign in **inside Bridge**. Select the mailbox you want to connect. If you use split addresses, select the address you want to add.
2. In Bridge’s mailbox details, find the username, generated password, ports and connection modes. **Never enter your Proton account password in Bloodmail.**
3. If your system does not trust the local Bridge certificate, open [Bridge settings](https://proton.me/support/comprehensive-guide-to-bridge-settings) and choose **Export TLS certificates**. Export into a private folder. Use only the public certificate (`cert.pem`) in Bloodmail. Do not import or share the private key (`key.pem`). Delete the exported copies when finished; leave Bridge’s own files alone.

## Add the mailbox

1. On the welcome screen or under **Avatar → Add account**, choose **Proton Mail**.
2. Enter the full email address shown as the username and the **Bridge password**. Use the ports and modes shown in Bridge, even if they differ from these defaults:

| Service | Local address | Default port | Default security |
| --- | --- | --- | --- |
| Incoming IMAP | `127.0.0.1` | `1143` | STARTTLS |
| Outgoing SMTP | `127.0.0.1` | `1025` | STARTTLS |

3. If Bridge shows **SSL**, use immediate TLS for that service. If you exported `cert.pem`, select it as the Bridge certificate. Otherwise Bloodmail uses system certificate verification. Bridge settings cannot point to another computer.
4. Choose **Connect account**. Bloodmail authenticates both connections without sending a test message.

Bridge handles encryption and decryption for Proton. Bloodmail reads and organizes mail over IMAP and sends it over SMTP. This is a mail connection, not a Proton Calendar or Contacts integration. Bloodmail can keep a separate encrypted offline cache. Features that share mail with third parties, such as an AI provider you enable, operate on the decrypted content. Review [privacy settings](https://bloodmail.dipxsy.app/privacy) before enabling them.

## If the connection fails

To update a saved mailbox, switch to that account and open **Settings → Privacy → Proton Mail → Manage**. Enter the current Bridge password and update the ports, security modes or certificate there.

- **Cannot reach Bridge:** Open Bridge and make sure the mailbox is signed in. Another program may have taken a port. Match both ports and security modes to Bridge’s current settings.
- **Certificate error:** Check the connection modes first. If Bridge regenerated its certificate, export a new `cert.pem` directly from Bridge and replace the saved certificate. Bloodmail does not silently accept a changed certificate or install it system-wide.
- **macOS certificate prompt:** Complete Bridge’s own certificate setup on your Mac. macOS can reject long-lived certificates that haven’t been trusted through the system, even if you selected the public certificate in Bloodmail.
- **Login rejected:** Copy the generated password for the selected address from Bridge, not the password you use on the web. Reconnect the existing mailbox with the same address if a password or port changed.

[Proton’s IMAP and SMTP guide](https://proton.me/support/imap-smtp-and-pop3-setup) · [Switch accounts](accounts.md)
