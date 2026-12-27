# Live Gmail updates

Bloodmail works with a Google Desktop OAuth client and no push infrastructure. While you use the inbox it checks a small [Gmail history feed](https://developers.google.com/workspace/gmail/api/guides/sync), starting at eight seconds and slowing to a minute when nothing changes. Background windows check every three minutes. Returning after at least five seconds requests a catch-up. Manual refresh also reloads the folder, labels and calendars. Failed requests back off.

## New mail notifications

When Bloodmail is active, click the new mail banner or press **⌘⇧O** on macOS or **Ctrl+Shift+O** on Windows and Linux. Escape dismisses the banner. With the window minimized or behind another app, use the system notification to open the original email. Bloodmail must be running. Focus, notification permissions and the desktop's notification service control how alerts appear.

Bloodmail checks the unread Inbox additions in Gmail history. Initial indexing, label changes, sent mail, drafts, muted senders, suspected junk, snoozed messages and mail older than ten minutes stay quiet. Opening an alert uses the normal reader and marks that message as read. Dismissing an alert leaves it unread. In **Settings → Notifications**, switch off **Show previews** to hide all sender and message text or turn off **New mail** to stop mail alerts. Calendar reminders are independent.

Select any of the six positions to see a sample banner. **Preview** plays it again without opening or reading mail. Hover over an incoming banner to keep it on screen. **Reduce motion** disables both transitions. System notifications follow your desktop’s placement settings.

On macOS, allow notifications for the installed Bloodmail app when prompted. Windows uses the taskbar notification area. A Linux desktop with a session bus, libsystemd or libelogind and a notification service supporting actions can open messages from system alerts. If native alerts are unavailable, Bloodmail can show a banner when you return.

## Optional Google Cloud setup

For near-real-time delivery, use a dedicated Cloud Pub/Sub pull subscription. The desktop connects straight to Google. There is no Bloodmail relay, webhook server or service account key. This sends your Gmail address and history IDs to the configured project. Use a project you control. Check its topic access, retention and [Pub/Sub pricing](https://cloud.google.com/pubsub/pricing) before enabling it.

1. In the **same Google Cloud project as the desktop OAuth client**, enable the Pub/Sub API and create a topic. For this release choose names starting with a letter, using only letters, digits, hyphens and underscores.
2. On that topic grant the **Pub/Sub Publisher** role to `gmail-api-push@system.gserviceaccount.com`. Follow [Google’s Gmail push guide](https://developers.google.com/workspace/gmail/api/guides/push).
3. Create a pull subscription for that topic. Grant your signed-in Google account the **Pub/Sub Subscriber** role on the subscription. The [pull and acknowledge operations](https://docs.cloud.google.com/pubsub/docs/access-control) require `pubsub.subscriptions.consume`. Use a subscription dedicated to this mailbox and desktop so that consumers cannot acknowledge one another’s messages.
4. Configure the additional `https://www.googleapis.com/auth/pubsub` OAuth scope in the project. Set both variables before launching the desktop. Replace the example names with your own.

```sh
export BLOODMAIL_PUBSUB_TOPIC=projects/my-mail-project/topics/gmail-notices
export BLOODMAIL_PUBSUB_SUBSCRIPTION=projects/my-mail-project/subscriptions/my-desktop
./dist/Bloodmail/bloodmail
```

5. Sign in through Google. For an existing session, use the account menu and choose **Enable live updates**. The account menu shows **Gmail · Live** after the first successful subscription exchange. A missing grant, rejected watch or failed pull keeps the history checks available.

The standard Gmail and Calendar sign-in requests no Pub/Sub scope. With both settings present the grant also allows Pub/Sub operations that your Google Cloud identity has permission to perform. Bloodmail limits that channel to [pull](https://docs.cloud.google.com/pubsub/docs/reference/rest/v1/projects.subscriptions/pull) and [acknowledge](https://docs.cloud.google.com/pubsub/docs/reference/rest/v1/projects.subscriptions/acknowledge) on the configured subscription. Grant the account only the permissions it needs.

## Delivery and recovery

The client registers [users.watch](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users/watch) and renews it daily while running. The pull runs separately from interactive requests. A valid notice for the signed-in address prompts a history fetch from the **last completed** checkpoint. The notice itself cannot move that checkpoint. The inbox also reconciles every five minutes during a healthy subscription because [Gmail can delay or drop notifications](https://developers.google.com/workspace/gmail/api/guides/push). Delivery speed depends on Google and the network.

Signing out cancels the subscription worker and makes one best-effort [users.stop](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users/stop) request. Quitting the app leaves the watch active until expiration. To disable the integration, sign out, remove both variables and reconnect. If the stop request could not reach Google, revoke the topic publisher grant or delete the dedicated topic and subscription to terminate delivery at the project. Remove the app’s access from your Google account to revoke its OAuth grant.

## Local verification

`python3 tests/provider.py -k opt_in` uses an isolated desktop, synthetic credentials and two local socket pairs. It holds a subscription pull open, reads an email, delivers a notice, checks the cursor and acknowledgment, opens the new message, restores the session and signs out. No Gmail account or Google Cloud subscription is touched.
