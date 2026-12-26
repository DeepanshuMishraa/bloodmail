# Bloodmail

A small native desktop client for Gmail and Google Calendar. The shared application is written in [Blood](https://github.com/anomalyco/blood) and targets macOS first, with Linux and Windows hosts.

## Development

Use Blood 0.0.23 and Clang 16 or newer. The compiler version is pinned in [package.blood](package.blood). Run `blood test` from the root of this checkout. See the [Blood skill](https://github.com/anomalyco/blood/blob/v0.0.23/skills/blood/SKILL.md) for the language and standard library.

The [Glyphwork Solid drawings](assets/glyphwork) are private. Keep original assets and any compiled copies inside the private project. Use synthetic messages for tests. Never commit mailbox exports, tokens, or OAuth client files.
