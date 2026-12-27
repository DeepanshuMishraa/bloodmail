# Labels and highlights

Choose a source in **Settings → Intelligence**. The category appears beside the subject and in the reader. Click it to find similar messages. Expand **Highlights** to see a generated summary with the model's name and locally selected source sentences. Select a sentence to jump to it.

## What changes in Gmail

These categories live on this device. Bloodmail does not create Google labels, send messages, unsubscribe, change a meeting or move mail based on generated text. The model can suggest Priority, Needs reply, Receipts, Notifications or Subscriptions. Explicit sender rules, spam checks, verification codes, recognized invitations and orders take precedence. Choose **Local rules** for built-in filters and sentence extraction alone.

## Automatic on macOS

The default **Automatic** option checks [Apple’s on-device language model](https://developer.apple.com/documentation/foundationmodels/systemlanguagemodel) on supported Macs. With Apple Intelligence enabled and the model ready, a separate signed helper creates labels and summaries using [guided generation](https://developer.apple.com/documentation/foundationmodels/generating-swift-data-structures-with-guided-generation). It reads one request from a private pipe, returns a category and sentence and exits. On a disabled or unsupported device, during a model download or if generation fails, local rules still work. No cloud provider is selected automatically.

Build the app with a macOS 26 or newer SDK and the Swift compiler to include the helper. Open **Settings → Intelligence** to check availability. If you enable Apple Intelligence after opening the app, revisit this screen after 30 seconds or reopen Bloodmail.

## Using an API key

1. In a connected account with secure storage, choose **Connect** beside OpenAI or Anthropic on macOS, Linux or Windows. **Get API key** opens the [OpenAI](https://platform.openai.com/api-keys) or [Claude](https://platform.claude.com/keys/api-keys) console in your browser. Paste your key and choose a model ID compatible with the response format below. The eye button reveals a key for up to 15 seconds. The key hides again if you leave the field, switch apps or start the test.
2. Select **Test & use**. The first request classifies a fictional email. A failed test leaves your current source and saved key unchanged. Provider usage can cost money, including the test.
3. **Manage** lets you replace a key, change models, reconnect or **Remove key**. Saved keys open masked. Confirm removal to clear the device copy. Removing the active provider returns the app to its default. To revoke the key itself, use your provider dashboard.

OpenAI uses the [Responses API with structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs) and `store: false`. Anthropic uses the [Messages API with JSON outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs). Only the selected provider receives the request. Its terms and data retention rules apply.

## Data sent for each request

After a successful opt-in, eligible arrivals from Gmail history supply the sender display name or domain, subject and a short preview. Opening a message can supply up to 2 KiB of plain body text for a summary. Opening old mail also counts. The initial import and background downloads do not send the archive to a model. The filters skip recognized sign-in codes, risky messages, junk, outgoing mail and drafts. Bloodmail strips email addresses and web links it recognizes. These checks cannot find every sensitive detail. Use local rules for confidential accounts.

A separate worker handles requests. A slow or unreachable provider leaves local categories in place. During bursts, up to 256 messages wait in memory, with the open reader first. Overflow relies on local rules. Bloodmail never retries a failed paid request automatically for that arrival. Reopening a message can request a new summary. With caching enabled, up to 512 recent annotations survive a restart. Switching providers clears them. API keys are encrypted separately from the mailbox cache. Signing out clears both.

The [local MCP interface](integrations.md#connect-a-local-mcp-client) has separate permissions. Receiving a prompt for classification grants no permission to browse your mailbox.
