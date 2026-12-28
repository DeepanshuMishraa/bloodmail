# Live Gmail updates

Bloodmail listens to Gmail while the app is running. With New mail enabled and the usual Gmail permission, the desktop opens the Inbox read-only using [IMAP IDLE](https://www.rfc-editor.org/rfc/rfc2177.html) after the bulk header pass. It uses the existing Google sign-in. No additional service, credentials or subscription are required.

The connection wakes the app on a mailbox change. Only the [Gmail history feed](https://developers.google.com/workspace/gmail/api/guides/sync) identifies new messages. Bloodmail reconciles after connecting, on return and every five minutes during a healthy connection. It renews the listener after 25 minutes and stops it when you disable mail notifications or sign out.

If IMAP is still indexing, unavailable or blocked, automatic history checks continue. With mail alerts enabled, a background window checks every 30 seconds. When alerts are off it checks every three minutes. The active inbox starts at eight seconds and slows to a minute while quiet. Returning after at least five seconds requests a catch-up. Manual refresh also reloads the folder, labels and calendars. Failed requests back off.

## Multiple accounts

The selected mailbox owns the live connection. Switching saves a local checkpoint. In-flight changes finish under the original account, even if you come back before Gmail responds. An uncertain send stays on hold in **Scheduled** for review.

The other accounts share a worker that starts checking shortly after launch. It checks Gmail history about every 20 seconds while the window is active and every 45 seconds in the background, even with alerts disabled. A slow connection, rate limits or many accounts can increase these intervals. Scheduled sends take priority.

Each inactive mailbox can hold one page of recent Inbox headers in memory. With offline caching enabled, Bloodmail also requests a few recent message bodies. It incorporates these into the selected mailbox when you switch. This check is independent of the full indexing checkpoint. If Gmail has expired the history cursor, Bloodmail looks up the latest Inbox page.

For a new arrival, Bloodmail checks the originating account’s notification preferences, muted senders and message flags. It considers up to four new messages per check and skips notification bursts on a long catch-up. In the foreground, a banner for another mailbox identifies the account without placing its message text in the current inbox. Opening an alert switches to its account first. A message ID alone is never used to open a message across accounts.

## New mail notifications

When Bloodmail is active, click the new mail banner or press **⌘⇧O** on macOS or **Ctrl+Shift+O** on Windows and Linux. Escape dismisses the banner. With the window minimized or behind another app, use the system notification to open the original email. Bloodmail must be running. Focus, notification permissions and the desktop's notification service control how alerts appear.

Bloodmail checks the unread Inbox additions in Gmail history. Initial indexing, label changes, sent mail, drafts, muted senders, suspected junk, snoozed messages and mail older than ten minutes stay quiet. Opening an alert uses the normal reader and marks that message as read. Dismissing an alert leaves it unread. In **Settings → Notifications**, switch off **Show previews** to hide all sender and message text or turn off **New mail** to stop mail alerts. Calendar reminders are independent.

Select any of the six positions to see a sample banner. **Preview** plays it again without opening or reading mail. The two-line banner stays for five seconds. Hover to keep it on screen or show its close button. With previews off, a smaller alert shows only **New mail**. **Reduce motion** disables both transitions. System notifications follow your desktop’s placement settings.

On macOS, allow notifications for the installed Bloodmail app when prompted. Windows uses the taskbar notification area. A Linux desktop with a session bus, libsystemd or libelogind and a notification service supporting actions can open messages from system alerts. If native alerts are unavailable, Bloodmail can show a banner when you return.

## Optional Google Cloud setup

You can use a dedicated Cloud Pub/Sub pull subscription in place of the automatic IMAP listener. The desktop connects straight to Google. There is no Bloodmail relay, webhook server or service account key. This sends your Gmail address and history IDs to the configured project. Use a project you control. Check its topic access, retention and [Pub/Sub pricing](https://cloud.google.com/pubsub/pricing) before enabling it.

1. In the **same Google Cloud project as the desktop OAuth client**, enable the Pub/Sub API and create a topic. For this release choose names starting with a letter, using only letters, digits, hyphens and underscores.
2. On that topic grant the **Pub/Sub Publisher** role to `gmail-api-push@system.gserviceaccount.com`. Follow [Google’s Gmail push guide](https://developers.google.com/workspace/gmail/api/guides/push).
3. Create a pull subscription for that topic. Grant your signed-in Google account the **Pub/Sub Subscriber** role on the subscription. The [pull and acknowledge operations](https://docs.cloud.google.com/pubsub/docs/access-control) require `pubsub.subscriptions.consume`. Use a subscription dedicated to this mailbox and desktop so that consumers cannot acknowledge one another’s messages.
4. Configure the additional `https://www.googleapis.com/auth/pubsub` OAuth scope in the project. Set both variables before launching the desktop. Replace the example names with your own.

```sh
export BLOODMAIL_PUBSUB_TOPIC=projects/my-mail-project/topics/gmail-notices
export BLOODMAIL_PUBSUB_SUBSCRIPTION=projects/my-mail-project/subscriptions/my-desktop
./dist/Bloodmail/bloodmail
```

5. Sign in through Google. For an existing session, use the account menu and choose **Enable live updates**. Hover over the sidebar account button to see **Gmail · Live** after the first successful subscription exchange. A missing grant, rejected watch or failed pull keeps the history checks available.

The standard Gmail and Calendar sign-in requests no Pub/Sub scope. With both settings present the grant also allows Pub/Sub operations that your Google Cloud identity has permission to perform. Bloodmail limits that channel to [pull](https://docs.cloud.google.com/pubsub/docs/reference/rest/v1/projects.subscriptions/pull) and [acknowledge](https://docs.cloud.google.com/pubsub/docs/reference/rest/v1/projects.subscriptions/acknowledge) on the configured subscription. Grant the account only the permissions it needs.

## Pub/Sub delivery and recovery

The client registers [users.watch](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users/watch) and renews it daily while running. The pull runs separately from interactive requests. A valid notice for the signed-in address prompts a history fetch from the **last completed** checkpoint. The notice itself cannot move that checkpoint. The inbox also reconciles every five minutes during a healthy subscription because [Gmail can delay or drop notifications](https://developers.google.com/workspace/gmail/api/guides/push). Delivery speed depends on Google and the network.

Signing out of the selected account cancels its subscription worker and makes one best-effort [users.stop](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users/stop) request. Quitting the app leaves the watch active until expiration. To disable the integration, sign out, remove both variables and reconnect. If the stop request could not reach Google, revoke the topic publisher grant or delete the dedicated topic and subscription to terminate delivery at the project. Remove the app’s access from your Google account to revoke its OAuth grant.

## Local verification

The native transport test in [transport.py](../tests/transport.py) uses a local TLS server to exercise capability negotiation, fragmented IDLE responses, cancellation and certificate errors. `python3 tests/provider.py -k automatic_inbox_listener` tests mail arrival without a configured Pub/Sub service and verifies that switching off alerts stops the listener.

`python3 tests/provider.py -k opt_in` uses an isolated desktop, synthetic credentials and two local socket pairs. It holds a subscription pull open, reads an email, delivers a notice, checks the cursor and acknowledgment, opens the new message, restores the session and signs out. No Gmail account or Google Cloud subscription is touched.
