# Bloodmail

A local-first desktop client for Gmail, Outlook, Microsoft 365, Fastmail, Proton Mail via Bridge and custom IMAP or POP3 mailboxes with SMTP. Built with [Blood](https://github.com/anomalyco/blood) for application logic, layout, mail, calendar, and search, with native AppKit, Win32, and X11 hosts.

<p align="center">
  <a href="https://bloodmail.dipxsy.app/">Website</a> ·
  <a href="docs/getting-started.md">Getting Started</a> ·
  <a href="docs/google-setup.md">Google OAuth Setup</a> ·
  <a href="docs/outlook.md">Outlook Setup</a> ·
  <a href="docs/proton.md">Proton Mail Setup</a> ·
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

- **Private by design** — Bring your own Google Desktop OAuth client. Your OS credential vault protects the keys for encrypted local mail, drafts and caches. Bloodmail [blocks remote images and filters likely tracking pixels](docs/remote-images.md) by default.
- **Local-first mail & calendar** — Read the first page while older mail indexes. Keep Google, Outlook, [Fastmail](docs/mailboxes/README.md#fastmail-sign-in), [Proton Mail](docs/proton.md) and custom accounts signed in. Switch with **⌘1–9** on Mac or **Ctrl+1–9** on Windows and Linux.
- **Native desktop craft** — Built for macOS vibrancy, Liquid Glass, trackpad haptics, Ruido interaction sounds, custom fonts, and full keyboard navigation, with native Linux and Windows builds.
- **Opt-in intelligence & MCP agents** — Connect Apple Intelligence, OpenAI, Gemini, Anthropic, any OpenAI-compatible endpoint, or local MCP clients (Claude Code, Codex, Grok Build, Prime Agent, Pi). MCP is off by default. Connected agents need your approval for changes unless you enable **Settings → Agents → Run without review**.

![Bloodmail inbox in the offline demo](docs/bloodmail-home.png)

## Quick start (macOS)

On Apple silicon with macOS 15 or later, [download Bloodmail](https://bloodmail.dipxsy.app/). Open the disk image or extract the archive, drag **Bloodmail** to **Applications**, and launch it there.

Building from source on a supported Mac requires [Homebrew](https://brew.sh), and Xcode command line tools (`xcode-select --install`).

```sh
git clone https://github.com/DeepanshuMishraa/bloodmail.git
cd bloodmail
./tools/run-macos.sh --setup
```

1. **First launch:** [Choose your provider](docs/getting-started.md#first-launch) and follow its sign-in guide. Review the [Privacy Policy](https://bloodmail.dipxsy.app/privacy) and [Terms of Service](https://bloodmail.dipxsy.app/terms) before connecting.
2. **Try without an account:** Choose **Try demo** on the welcome screen to explore a sample inbox offline. **Exit demo** discards demo changes and returns to setup.
3. **Updates:** Open **Settings → General** to [check for updates](docs/releases.md) or read [What’s new](changelog.markdown) offline. To update a source build, quit Bloodmail, run `git pull --ff-only` and rebuild with `./tools/run-macos.sh`.

> Running on Linux or Windows, or configuring macOS code signing? See [Getting started](docs/getting-started.md) and [Building & verification](docs/building.md).

## Documentation

Bloodmail's documentation is split into focused guides inside [`docs/`](docs/README.md):

### Setup & Accounts

| Guide | Summary |
| --- | --- |
| [Getting started](docs/getting-started.md) | Mac, Windows and Linux installation, first sync and the offline demo |
| [Google OAuth setup](docs/google-setup.md) | Personal Desktop OAuth client, JSON import, all 8 OAuth scopes, and Auth Platform branding |
| [Proton Mail setup](docs/proton.md) | Connect through Proton Mail Bridge, verify its certificate and troubleshoot local ports |
| [Custom mail setup](docs/custom-mail.md) | Choose IMAP or POP3, configure SMTP, and add optional CalDAV and CardDAV |
| [Accounts & local storage](docs/accounts.md) | Multiple mailboxes, switcher shortcuts, sign-out behavior, and macOS disk usage |

### Using Bloodmail

| Guide | Summary |
| --- | --- |
| [Workflows & shortcuts](docs/workflows.md) | Saved inbox views, Quick Find commands, snippets, scheduled sends and follow-up reminders |
| [Team notes](docs/team-chat.md) | Create a local team and tag people in notes on selected conversations. Notes are not shared. |
| [Booking links](booking/README.md) | Self-host a booking bridge to share single-use invitations |
| [Events from Gmail](docs/events-from-gmail.md) | Local calendar events from verified invitations, bookings, and dated Google Meet links |
| [Interaction sounds](docs/interaction-sounds.md) | Ruido audio feedback bank, platform playback, and regenerating sound assets |

### Sync, Privacy & Reader

| Guide | Summary |
| --- | --- |
| [Sync, offline cache & reader](docs/sync-and-reading.md) | Threading, large-mailbox indexing, resume/recovery, native HTML reader, code/diffs, and attachment previews |
| [Remote images & tracking pixels](docs/remote-images.md) | Load ordinary pictures while skipping likely trackers, or block all remote images until you ask |
| [Background mail and notifications](docs/live-mail.md) | Keep syncing after closing the window, manage alerts and configure Gmail push updates |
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

- **Local scheduling:** Keep Bloodmail running and your computer awake for timed sends. [Run in background](docs/live-mail.md#run-in-background) lets you close the window without quitting. Missed sends wait for review.
- **Test first:** Try a test Google account before relying on a build for critical mail.
