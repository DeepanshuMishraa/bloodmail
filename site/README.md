# Bloodmail website

The [homepage](https://bloodmail.dipxsy.app/), [Privacy Policy](https://bloodmail.dipxsy.app/privacy) and [Terms of Service](https://bloodmail.dipxsy.app/terms) are static files. They use the same local fonts and Ruby mark as the desktop app. The homepage fits one viewport. The policies scroll normally. There is no sign-in, API, analytics script or tracking relay on this site.

## Deploy

Use Node 22 or later, Wrangler 4 and a Cloudflare login for the account that owns `dipxsy.app`. From this directory run the following commands.

```sh
node verify.mjs
wrangler deploy --dry-run
wrangler deploy
node verify.mjs --live
```

Wrangler uploads only `public/` to `bloodmail-site`. The [direct Cloudflare URL](https://bloodmail-site.d4deepanshu723.workers.dev/) serves the same files if a DNS resolver still has a cached negative answer. Use the custom domain in [Google Auth Platform](../docs/google-setup.md#bloodmails-google-auth-platform-branding). The live check requests both addresses over HTTPS, rejects redirects and compares the served pages, assets and missing-page response with the checkout.

## Before publishing changes

- The inbox image ends at row 546, just below the fifth CodeRabbit email. Keep the original mailbox screenshot out of the repository. Review the exported file itself, since CSS clipping alone leaves the original pixels downloadable.
- Keep the data and contact disclosures current. If a link changes, update the canonical addresses, navigation, Google branding, desktop onboarding and link tests together.
- Allo and Geist Mono are web-compressed versions of the [bundled faces](../assets/fonts/README.md). Their licenses ship in `public/fonts/`.
