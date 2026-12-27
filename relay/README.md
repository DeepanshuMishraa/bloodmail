# Automatic open tracking

This optional Cloudflare Worker is for **one sender**. Use a separate deployment and secret per owner. The desktop client never needs Cloudflare credentials. Sending mail, processing delivery reports and matching replies work without the Worker. Bloodmail never asks recipients to acknowledge mail.

## Connect

Use Wrangler 4 with your own Cloudflare account. These commands create a public HTTPS endpoint and a private KV namespace on that account. The provider may charge for usage. Run them in this directory.

```sh
cp wrangler.example.toml wrangler.toml
npx wrangler@4 login
npx wrangler@4 kv namespace create bloodmail-opens --binding OPENS --update-config
npx wrangler@4 deploy
```

Save the generated HTTPS origin. On macOS, the following puts a new random key on the clipboard and sends it to Wrangler through standard input. Keep a copy in a password manager.

```sh
key="$(openssl rand -base64 32 | tr '+/' '-_' | tr -d '=\n')"
printf '%s' "$key" | pbcopy
printf '%s' "$key" | npx wrangler@4 secret put RECEIPT_KEY
unset key
```

On other systems, replace `pbcopy` with your clipboard utility. The key must be 32 random bytes encoded as unpadded base64url, giving 43 characters. The Worker returns no tracking data until the secret is installed.

In **Settings → Privacy → Open tracking**, paste the HTTPS origin and the key. Test the connection and clear the clipboard. Bloodmail verifies a signed response before saving. New sends include an open signal automatically after you connect. A message with several recipients has one shared signal. Disconnecting disables tracking for future sends. Never put this key in your app bundle, Google credentials, a message or the repository.

## What the signal means

Bloodmail appends a visible explanation and a single transparent image to the HTML version. Requesting the image can register a load. An image proxy, forwarding or automated scanner can cause that signal, even before a person sees the message. Blocking images can hide an actual open. The signal cannot establish reading, identity, location or inbox placement. Use it only with appropriate permission. [Apple Mail Privacy Protection](https://support.apple.com/en-asia/guide/mail/mlhlp1205/mac) and [Gmail's image settings](https://support.google.com/mail/answer/145919?hl=en) affect what senders can observe.

The image URL contains a send timestamp, a random identifier and a signature. The Worker stores a timestamp under the random identifier, expiring 30 days after the send. It stores no recipient, message content, fingerprint, IP address or user agent. As with other HTTPS requests, the hosting provider handles network metadata. Keep request logging disabled. Concurrent loads can race between data centers and [KV visibility can take a minute or more](https://developers.cloudflare.com/kv/api/write-key-value-pairs/). Treat the timestamp as approximate.

The desktop polls only while viewing relevant Sent mail. Signed lookups use per-request nonces, a short validity window and a distinct signature from the public image. The key stays with the sender and their Worker. The local app and relay clocks should agree within five minutes. Disconnecting stops lookups. To stop previously sent image URLs working, rotate the Worker secret or delete the Worker. Expired entries leave KV automatically. Delete the namespace separately if retiring the deployment early.

## Verify offline

```sh
node --test worker.test.mjs
npx wrangler@4 deploy --dry-run
```

Tests use Node 22's built-in Web Crypto and an in-memory KV binding. No third-party packages are needed for the tests. See [Wrangler KV commands](https://developers.cloudflare.com/kv/reference/kv-commands/) and [Worker secrets](https://developers.cloudflare.com/workers/configuration/secrets/) for deployment details.
