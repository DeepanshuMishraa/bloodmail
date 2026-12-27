# Automatic open tracking

This optional Cloudflare Worker is for **one sender**. Use a separate deployment and secret per owner. The desktop client never needs Cloudflare credentials. Sending mail, processing delivery reports and matching replies work without the Worker. Bloodmail never asks recipients to acknowledge mail.

## Connect an existing relay

Open **Settings → Privacy → Open tracking** or choose **Track opens** in the composer. Paste the HTTPS origin without a path and your 43-character key. Choose **Test & connect**, then clear the clipboard. Bloodmail verifies a signed response before saving. The composer should show **Tracking on**. All new sends, replies and forwards use the relay automatically. A message with several recipients has one shared signal.

In **Sent**, select the status mark to see the evidence. **Opened · estimated** means the image loaded. A working relay can return a 404 at its root because it serves only signed requests. Use the connection test in Bloodmail to check it. The relay requires no additional Google scopes.

Keep the key in a password manager. Never put it in your app bundle, Google credentials, a message or the repository. Disconnecting disables tracking for future sends.

## Deploy a new relay

Skip this section if you already have an origin and key. These commands create a public HTTPS endpoint and a private KV namespace on your Cloudflare account. The provider may charge for usage. Run them in this directory with Node 22 and Wrangler 4.

```sh
cp wrangler.example.toml wrangler.toml
npx wrangler@4 login
npx wrangler@4 kv namespace create bloodmail-opens
```

Copy the namespace ID from Wrangler’s output. Append this binding to your local `wrangler.toml`, replacing the placeholder with that ID. A successful namespace creation can leave a TOML file unchanged.

```toml
[[kv_namespaces]]
binding = "OPENS"
id = "PASTE_YOUR_NAMESPACE_ID_HERE"
```

Run `npx wrangler@4 deploy --dry-run` and confirm the bindings include **env.OPENS** as a KV namespace. If the bindings are empty, fix the configuration before publishing.

On macOS, the following creates a private key file outside the repository. It stops if you already have one. The temporary JSON file supplies the key as a Worker secret on the first deployment.

```sh
(
  set -eu
  umask 077
  dir="$HOME/.config/bloodmail-relay"
  mkdir -p "$dir"
  node --input-type=module - "$dir/connection-key.txt" <<'JS'
import {randomBytes} from 'node:crypto'
import {writeFileSync} from 'node:fs'
writeFileSync(process.argv[2], randomBytes(32).toString('base64url') + '\n', {mode: 0o600, flag: 'wx'})
JS
  tmp=$(mktemp -d "$dir/.deploy.XXXXXXXX")
  trap 'rm -f "$tmp/secret.json"; rmdir "$tmp"' EXIT
  node -e "console.log(JSON.stringify({RECEIPT_KEY:require('fs').readFileSync(0,'utf8').trim()}))" \
    < "$dir/connection-key.txt" > "$tmp/secret.json"
  npx wrangler@4 deploy --secrets-file "$tmp/secret.json"
  pbcopy < "$dir/connection-key.txt"
)
```

Save the HTTPS origin that Wrangler prints. The key is on the clipboard. On other systems, replace `pbcopy` with your clipboard utility. Use the connection steps above to pair the desktop. To publish an update without changing the existing secret or namespace, run `npx wrangler@4 deploy` in the same directory with the original binding.

## Verify the deployed relay

To test without sending mail, substitute your origin and pass the key through standard input. The test checks a valid and invalid signature, an image GET and a HEAD-only control. It uses random IDs, prints no keys or image URLs, and sets the synthetic record to expire after ten minutes. Allow time for KV propagation.

```sh
node verify.mjs https://your-worker.your-subdomain.workers.dev < "$HOME/.config/bloodmail-relay/connection-key.txt"
```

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
