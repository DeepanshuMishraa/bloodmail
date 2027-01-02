# Bloodmail Documentation

These guides follow `main`. See [What’s new](../changelog.markdown) for versioned notes and [GitHub Releases](https://github.com/DeepanshuMishraa/bloodmail/releases/latest) for the latest desktop download.

## Setup & Accounts

| Guide | What it covers |
| --- | --- |
| [Getting started](getting-started.md) | Install on Mac, Windows or Linux, connect your first mailbox or try the offline demo |
| [Fastmail and switching accounts](mailboxes/README.md) | Fastmail browser sign-in, app passwords and how the providers differ |
| [Microsoft setup](outlook.md) | Outlook, Microsoft 365 and delegated Graph permissions |
| [Proton Mail setup](proton.md) | Connect to Proton Mail Bridge, trust its certificate and troubleshoot local ports |
| [Custom mail setup](custom-mail.md) | IMAP, POP3, SMTP, Nightmail, CalDAV and CardDAV |
| [Google OAuth setup](google-setup.md) | Creating your Desktop OAuth client, importing JSON, all 8 OAuth scopes, and Auth Platform branding |
| [Accounts & local storage](accounts.md) | Add and switch mailboxes, manage saved sign-ins and check disk usage on Mac |

## Using Bloodmail

| Guide | What it covers |
| --- | --- |
| [Workflows & shortcuts](workflows.md) | Saved views, Quick Find commands, snippets, recipient time zones, follow-up reminders and shortcuts |
| [Team chat under emails](team-chat.md) | Private discussions with teammates under a conversation, with mentions and people management |
| [Booking links](../booking/README.md) | Share and revoke single-use links with a self-hosted booking bridge |
| [Events from Gmail](events-from-gmail.md) | Automatic local events from invitations, confirmed bookings, and dated Meet links |
| [Interaction sounds](interaction-sounds.md) | Ruido audio feedback bank, platform playback, and regenerating sound assets |

## Sync, Privacy & Reader

| Guide | What it covers |
| --- | --- |
| [Sync, offline cache & reader](sync-and-reading.md) | Check progress on large Gmail inboxes, [resume a sync paused at 35 messages](sync-and-reading.md#gmail-sync-pauses-at-35-messages) and read cached mail |
| [Remote images & tracking pixels](remote-images.md) | Load ordinary pictures while skipping likely trackers, or block all remote images until you ask |
| [Background mail and notifications](live-mail.md) | Keep syncing after closing the window, choose per-account alerts and set up optional Gmail push updates |
| [Profile photos](profile-photos.md) | Google Contacts, public sender lookups, encrypted thumbnail cache, and local storage |

## Intelligence & Integrations

| Guide | What it covers |
| --- | --- |
| [Intelligence](intelligence.md) | Ask Bloodmail, suggested replies, background reply drafts, automatic labels and data sharing |
| [Integrations & privacy](integrations.md) | Parcel deliveries & Shippo, sent receipt timelines, mail safety, and connecting local MCP agents |
| [Open-tracking relay](../relay/README.md) | Self-hosted Cloudflare Worker relay for optional open tracking |

## Building & Verification

| Guide | What it covers |
| --- | --- |
| [Building & verification](building.md) | Build architecture, `blood` checks, and packaging for macOS, Linux (with PGO), and Windows |
| [Performance requirements](performance.md) | CPU, memory, background pacing, and the 10 MB bundle budget |
| [Desktop releases and updates](releases.md) | Automatic checks, installation, signing and the three-platform release workflow |
| [Testing this build](testing.md) | Smoke tests, multi-account & large-mailbox replay, latency benchmarks, and release checks |
