# Bloodmail

A local-first desktop client for Gmail, Outlook, Microsoft 365 and custom IMAP/SMTP mailboxes. Connect with your own OAuth client or mail server. Built with [Blood](https://github.com/anomalyco/blood) for application logic, layout, mail, calendar, and search, with native AppKit, Win32, and X11 hosts.

<p align="center">
  <a href="https://bloodmail.dipxsy.app/">Website</a> ·
  <a href="docs/getting-started.md">Getting Started</a> ·
  <a href="docs/google-setup.md">Google OAuth Setup</a> ·
  <a href="docs/outlook.md">Outlook Setup</a> ·
  <a href="docs/custom-mail.md">Custom Mail Setup</a> ·
  <a href="docs/workflows.md">Workflows & Shortcuts</a> ·
  <a href="docs/README.md">Full Documentation</a> ·
  <a href="docs/building.md">Building</a>
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/bloodmail-welcome.png">
  <img src="docs/bloodmail-welcome-light.png" alt="The Bloodmail welcome screen with Ruby, four liquid corners and Use your own OAuth client">
</picture>

## Why Bloodmail

- **Private by design** — Bring your own Google Desktop OAuth client (no shared credentials ship with the app). Mail indexes, drafts, and caches stay encrypted locally in your OS credential vault.
- **Fast, local-first mail & calendar** — Unlocks your inbox on the first page while older mail indexes in the background over IMAP and Gmail API. Keep Google, Outlook and custom accounts signed in and switch instantly with **⌘1–9**.
- **Native desktop craft** — Built for macOS vibrancy, Liquid Glass, trackpad haptics, Ruido interaction sounds, custom fonts, and full keyboard navigation, with native Linux and Windows builds.
- **Opt-in intelligence & MCP agents** — Nothing leaves your device by default. Optionally connect Apple Intelligence, OpenAI, Gemini, Anthropic, or local MCP clients (Claude Code, Codex, Grok Build, Prime Agent, Pi) with explicit local approval before any send or change.

![Bloodmail inbox in the offline demo](docs/bloodmail-home.png)

## Quick start (macOS)

On Apple silicon with macOS 15 or later, [download Bloodmail](https://bloodmail.dipxsy.app/). Open the disk image or extract the archive, drag **Bloodmail** to **Applications**, and launch it there. The v1.0.0 download supports Google accounts only. For Microsoft or custom IMAP/SMTP mailboxes, build the [multi-provider branch](https://github.com/DeepanshuMishraa/bloodmail/tree/feat/universal-inbox) below.

Building from source on a supported Mac requires a current [Rust toolchain](https://rustup.rs/), [Homebrew](https://brew.sh), and Xcode command line tools (`xcode-select --install`).

```sh
git clone --branch feat/universal-inbox https://github.com/DeepanshuMishraa/bloodmail.git
cd bloodmail
./tools/run-macos.sh --setup
```

1. **First launch:** In the v1.0.0 download, choose **Use your own OAuth client** and follow the [Google setup guide](docs/google-setup.md). In a source build, choose **Google** ([guide](docs/google-setup.md)), **Microsoft** ([guide](docs/outlook.md)), or **Other mailbox** ([guide](docs/custom-mail.md)). Review the [Privacy Policy](https://bloodmail.dipxsy.app/privacy) and [Terms of Service](https://bloodmail.dipxsy.app/terms) under **Privacy & permissions**.
2. **Try without an account:** Quit the normal app and launch the isolated offline demo with `./tools/run-macos.sh --demo`.
3. **Updates** — Open **Settings → General → Check for updates** for [packaged releases](docs/releases.md). To update a source build, quit Bloodmail, run `git pull --ff-only` and rebuild with `./tools/run-macos.sh`.

> Running on Linux or Windows, or configuring macOS code signing? See [Getting started](docs/getting-started.md) and [Building & verification](docs/building.md).

## Documentation

Bloodmail's documentation is split into focused guides inside [`docs/`](docs/README.md):

### Setup & Accounts

| Guide | Summary |
| --- | --- |
| [Getting started](docs/getting-started.md) | macOS `--setup`, Keychain signing identity across updates, offline demo, and macOS polish |
| [Google OAuth setup](docs/google-setup.md) | Personal Desktop OAuth client, JSON import, all 8 OAuth scopes, and Auth Platform branding |
| [Accounts & local storage](docs/accounts.md) | Multiple Google accounts, switcher shortcuts, sign-out behavior, and macOS disk usage |

### Using Bloodmail

| Guide | Summary |
| --- | --- |
| [Workflows & shortcuts](docs/workflows.md) | Inbox, conversations, compose & attachments, Calendar, Deliveries, Subscriptions, appearance, and shortcuts |
| [Events from Gmail](docs/events-from-gmail.md) | Local calendar events from verified invitations, bookings, and dated Google Meet links |
| [Interaction sounds](docs/interaction-sounds.md) | Ruido audio feedback bank, platform playback, and regenerating sound assets |

### Sync, Privacy & Reader

| Guide | Summary |
| --- | --- |
| [Sync, offline cache & reader](docs/sync-and-reading.md) | Threading, large-mailbox indexing, resume/recovery, native HTML reader, code/diffs, and attachment previews |
| [Live Gmail updates](docs/live-mail.md) | Automatic IMAP IDLE listener, multi-account polling, desktop notifications, and optional Pub/Sub |
| [Profile photos](docs/profile-photos.md) | Google Contacts, public sender lookups, company logos, and encrypted thumbnail caching |

### Intelligence & Integrations

| Guide | Summary |
| --- | --- |
| [Intelligence](docs/intelligence.md) | Ask Bloodmail (**⌘J**), Draft for me (**⌘D**), automatic labeling, Apple Intelligence, and data sharing |
| [Integrations & privacy](docs/integrations.md) | Parcel deliveries & Shippo, sent receipt timelines, mail safety, and local MCP agent clients |
| [Open-tracking relay](relay/README.md) | Automatic self-hosted Cloudflare Worker relay for optional open tracking |

### Building & Verification

| Guide | Summary |
| --- | --- |
| [Building & verification](docs/building.md) | Direct `blood` checks, packaging for macOS, Linux (with PGO), and Windows, and asset hygiene |
| [Performance requirements](docs/performance.md) | CPU, memory, background pacing, and the 10 MB bundle budget |
| [Desktop releases](docs/releases.md) | Check for updates, restart later, sign packages and publish from a version tag |
| [Testing this build](docs/testing.md) | Smoke tests, large-mailbox replay, interaction latency, and release checks |

## Notes

- **Local scheduling:** Scheduled mail, snoozes, reminders, and background checks run locally on your device—keep Bloodmail open and your computer awake for timed sends. Missed sends wait for review.
- **Test first:** Try a test Google account before relying on a build for critical mail.
