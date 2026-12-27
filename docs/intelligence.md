# Labels and highlights

Choose a source in **Settings → Intelligence**. The category appears beside the subject and in the reader. Click it to find similar messages. Expand **Highlights** to see a generated summary with the model's name and locally selected source sentences. Select a sentence to jump to it.

## What changes in Gmail

These categories live on this device. Bloodmail does not create Google labels, send messages, unsubscribe, change a meeting or move mail based on generated text. The model can suggest Priority, Needs reply, Receipts, Notifications or Subscriptions. Explicit sender rules, spam checks, verification codes, recognized invitations and orders take precedence. Choose **Local rules** for built-in filters and sentence extraction alone.

## Automatic on macOS

The default **Automatic** option checks [Apple’s on-device language model](https://developer.apple.com/documentation/foundationmodels/systemlanguagemodel) on supported Macs. With Apple Intelligence enabled and the model ready, a separate signed helper creates labels and summaries using [guided generation](https://developer.apple.com/documentation/foundationmodels/generating-swift-data-structures-with-guided-generation). It reads one request from a private pipe, returns a category and sentence and exits. On a disabled or unsupported device, during a model download or if generation fails, local rules still work. No cloud provider is selected automatically.

Build the app with a macOS 26 or newer SDK and the Swift compiler to include the helper. Open **Settings → Intelligence** to check availability. If you enable Apple Intelligence after opening the app, revisit this screen after 30 seconds or reopen Bloodmail.

## Using an API key

1. Go to **Settings → Intelligence** on macOS, Linux or Windows. With a connected mailbox and secure storage, choose **Connect** beside OpenAI, Google or Anthropic.
2. **Get API key** opens the [OpenAI](https://platform.openai.com/api-keys), [Google AI Studio](https://aistudio.google.com/apikey) or [Claude](https://platform.claude.com/keys/api-keys) console. Paste the key and pick a model from the dropdown. Keys are separate for each provider. Google sign-in for Gmail and Calendar cannot be used for Gemini.
3. The eye reveals the key for up to 15 seconds. The key hides again if you leave the field, switch apps or start the test.
4. Select **Test & use**. The first request classifies a fictional email. A failed test leaves your current source and saved key unchanged. Provider usage can cost money, including the test.
5. **Manage** lets you replace a key, change models, reconnect or **Remove key**. Saved keys open masked. Confirm removal to clear the device copy. Removing the active provider returns the app to its default. To revoke the key itself, use your provider dashboard.

The model menus work offline. Bloodmail starts with GPT-6 Luna from the [OpenAI catalog](https://developers.openai.com/api/docs/models), Gemini Helium from the [Gemini catalog](https://aistudio.google.com/docs/models) or Claude Haiku 5.5 from the [Claude catalog](https://platform.claude.com/docs/en/about-claude/models/overview). Pick a different model if your account has access. The choices ship with the app and do not depend on a startup request.

OpenAI uses the [Responses API with structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs) and Google uses the [Gemini Interactions API](https://aistudio.google.com/docs/interactions). Both request `store: false`. Anthropic uses the [Messages API with JSON outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs). Only the selected provider receives the request. Its terms and data retention rules apply.

## Using an installed agent

In **Settings → Intelligence → Desktop agents**, pick [Claude Code](https://code.claude.com/docs/en/cli-reference), [Codex](https://developers.openai.com/codex/noninteractive/), [Grok Build](https://docs.grok.com/build/cli/headless-scripting) or [Pi](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/cli.md). Install and sign in to that program first. Choose **Test & use**. The first job uses the same fictional email as the API key test. **Stop using** returns to the platform default. An agent can use a cloud model, retain requests or incur charges under its own settings.

Bloodmail launches the program directly with a fixed set of arguments, a limited environment and the prompt on standard input. It requests restricted, non-interactive sessions, disables unneeded tools and rejects requests for permissions or file access. Grok uses a new ACP session and cached login. No mailbox key or provider key from Bloodmail is passed to the process. Select only installed programs you trust. Desktop software runs with your user permissions. On Windows this requires native executables. If a client version does not support these controls, update it or use another source.

[Prime Agent](https://github.com/PrimeIntellect-ai/prime-agent) can connect to the mailbox tools in **Settings → Agents**. Its [print runtime](https://github.com/PrimeIntellect-ai/prime-agent/blob/main/crates/pa-cli/src/print_runtime.rs) includes a code execution tool. Bloodmail keeps that runtime out of unattended mail processing.

## Using a local MCP tool

Choose **Local MCP**, browse to a trusted executable and enter its tool name. The default name is `classify_mail`. The process starts with no arguments. A launcher you manage can supply any required arguments. The tool must accept a single string named `prompt` or `text`. It receives an instruction and the limited message fields described below.

Return one JSON object as `structuredContent` or a single text item. For example, a reply request can produce the following result.

```json
{"category":"reply","summary":"Confirm the print proofs by Friday."}
```

Allowed categories are `priority`, `reply`, `receipt`, `notification` and `subscription`. This client supports [modern and initialization-based MCP](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning) over stdio. It discovers tools without sending mail, checks the selected tool's input schema, and invokes that tool once per job. It accepts no server-initiated actions. Unsupported results, failures, or a timeout leave local rules in effect.

## Data sent for each request

After a successful opt-in, eligible arrivals from Gmail history supply the sender display name or domain, subject and a short preview. Opening a message can supply up to 2 KiB of plain body text for a summary. Opening old mail also counts. The initial import and background downloads do not send the archive to a model. The filters skip recognized sign-in codes, risky messages, junk, outgoing mail and drafts. Bloodmail strips email addresses and web links it recognizes. These checks cannot find every sensitive detail. Use local rules for confidential accounts.

A separate worker handles requests. A slow or unreachable provider leaves local categories in place. During bursts, up to 256 messages wait in memory, with the open reader first. Overflow relies on local rules. Bloodmail never retries a failed paid request automatically for that arrival. Reopening a message can request a new summary. With caching enabled, up to 512 recent annotations survive a restart. Switching providers clears them. API keys are encrypted separately from the mailbox cache. Signing out clears both.

The [local MCP interface](integrations.md#connect-a-local-mcp-client) has separate permissions. Receiving a prompt for classification grants no permission to browse your mailbox.
