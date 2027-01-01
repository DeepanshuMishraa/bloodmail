// Run from the checkout before and after a Wrangler deploy. No Google account is required.
import assert from "node:assert/strict";
import { readFile, readdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { join } from "node:path";

const root = fileURLToPath(new URL("dist/", import.meta.url));
const canonical = "https://bloodmail.dipxsy.app";
const paths = new Map([
  ["/", "index.html"], ["/setup", "setup.html"], ["/outlook", "outlook.html"], ["/custom-mail", "custom-mail.html"], ["/privacy", "privacy.html"], ["/terms", "terms.html"],
  ["/docs", "docs.html"],
  ["/docs/getting-started", "docs/getting-started.html"],
  ["/docs/google-setup", "docs/google-setup.html"],
  ["/docs/outlook", "docs/outlook.html"],
  ["/docs/custom-mail", "docs/custom-mail.html"],
  ["/docs/mailboxes", "docs/mailboxes.html"],
  ["/docs/workflows", "docs/workflows.html"],
  ["/docs/events-from-gmail", "docs/events-from-gmail.html"],
  ["/docs/booking", "docs/booking.html"],
  ["/docs/live-mail", "docs/live-mail.html"],
  ["/docs/interaction-sounds", "docs/interaction-sounds.html"],
  ["/docs/remote-images", "docs/remote-images.html"],
  ["/docs/profile-photos", "docs/profile-photos.html"],
  ["/docs/accounts", "docs/accounts.html"],
  ["/docs/sync-and-reading", "docs/sync-and-reading.html"],
  ["/docs/relay", "docs/relay.html"],
  ["/docs/intelligence", "docs/intelligence.html"],
  ["/docs/integrations", "docs/integrations.html"],
  ["/docs/overview", "docs/overview.html"],
  ["/docs/directory", "docs/directory.html"],
  ["/docs/changelog", "docs/changelog.html"],
  ["/docs/building", "docs/building.html"],
  ["/docs/testing", "docs/testing.html"],
  ["/docs/performance", "docs/performance.html"],
  ["/docs/releases", "docs/releases.html"],
  ["/docs/website", "docs/website.html"],
  ["/docs/assets", "docs/assets.html"],
  ["/docs/fonts", "docs/fonts.html"],
  ["/docs/glyphwork", "docs/glyphwork.html"],
  ["/docs/senders", "docs/senders.html"],
  ["/docs/ruido", "docs/ruido.html"],
  ["/missing-bloodmail-page", "404.html"],
]);
const files = [
  "fastmail-client.json", "robots.txt", "sitemap.xml", "bloodmail-og.png", "blood-web-LICENSE.txt", "blood.webp", "blood-small.webp",
  "icons/apple.svg", "icons/windows.svg", "icons/linux.svg", "icons/github.svg", "icons/download.svg",
  "icons/google.svg", "icons/microsoft.svg", "icons/mailbox.svg", "icons/provider-LICENSE.txt",
  "fonts/InstrumentSerif-Italic.woff2", "fonts/InstrumentSerif-OFL.txt",
  "icon.png", "ruby.png", "inbox.png", "fonts/Allo-Regular.woff2",
  "fonts/Allo-SemiBold.woff2", "fonts/GeistMono-Regular.woff2",
  "fonts/Allo-OFL.txt", "fonts/GeistMono-OFL.txt",
  "docs/search.txt", "docs/bloodmail-welcome.png", "docs/bloodmail-home.png",
  "docs/bloodmail-google-client.png", "docs/bloodmail-compose.png", "docs/bloodmail-reply.png",
  "docs/bloodmail-calendar.png", "docs/bloodmail-event-card.png", "docs/bloodmail-event.png",
  "docs/bloodmail-subscriptions.png", "docs/bloodmail-mailing-lists.png", "docs/bloodmail-status.png",
  "docs/mailboxes/accounts.png", "docs/mailboxes/google-inbox.png", "docs/mailboxes/outlook-inbox.png",
  "docs/mailboxes/imap-inbox.png", "docs/mailboxes/mark-read.png",
];
// blood-web fingerprints each compiled asset. No unreviewed output, source
// files, source maps, configuration or mailbox data may enter the upload.
const compiled = await readdir(join(root, "assets"));
const names = ["site.css", "platform.js", "blood-gpu.js", "blood-host.js",
  "lookup.wasm",
  "blood-motion.js", "blood-net.js", "blood-boot.js", "liquid.wasm"];
assert.deepEqual(compiled.map(f => f.replace(/\.[a-f0-9]{12}\./, ".")).sort(), names.sort());
for (const file of compiled) {
  assert.match(file, /^[a-z-]+\.[a-f0-9]{12}\.(js|wasm|css)$/);
  files.push("assets/" + file);
}
for (const file of files) paths.set("/" + file, file);

// An extra screenshot or a settings file must never ship with the static assets.
const entries = await readdir(root, { recursive: true, withFileTypes: true });
const relative = entries.filter(e => !e.isDirectory())
  .map(e => join(e.parentPath, e.name).slice(root.length).replaceAll("\\", "/"));
assert.deepEqual(relative.sort(), [...paths.values(), "_headers"].sort());
assert(!entries.some(entry => entry.isSymbolicLink()));

const assets = new Map();
for (const [url, file] of paths) {
  const local = await readFile(join(root, file));
  assets.set(url, local);
  if (file === "fastmail-client.json") {
    const client = JSON.parse(local);
    assert.equal(client.client_id, canonical + url);
    assert.deepEqual(client.redirect_uris, ["http://127.0.0.1/fastmail"]);
    assert.equal(client.token_endpoint_auth_method, "none");
    assert.equal(client.scope, "urn:ietf:params:oauth:scope:mail offline_access");
  }
  if (!file.endsWith(".html")) continue;
  const html = local.toString();
  for (const link of ["/", "/privacy", "/terms"]) {
    assert(html.includes(`href="${link}"`), `${file} must link to ${link}`);
  }
  if (file !== "404.html") {
    assert(html.includes(`rel="canonical" href="${canonical}${url}"`));
    assert(html.includes(`property="og:url" content="${canonical}${url}"`));
    for (const tag of ['property="og:image"', 'name="twitter:image"'])
      assert(html.includes(`${tag} content="${canonical}/bloodmail-og.png"`));
    assert.match(html, /name="twitter:card" content="summary_large_image"/);
    assert.match(html, /property="og:image:width" content="1200"/);
    assert.match(html, /property="og:image:height" content="630"/);
  }
  assert.doesNotMatch(html, /<(?:iframe|form|button)\b|coming soon/i);
  if (file !== "setup.html") assert.doesNotMatch(html, /<details\b/i);
  assert.match(html, /<canvas id="liquid"/);
  const scripts = [...html.matchAll(/<script\b[^>]*>[\s\S]*?<\/script>/gi)];
  assert.equal(scripts.length, file === "index.html" ? 3 : 2);
  for (const [script] of scripts) {
    assert.match(script, /^<script type="module" src="\/assets\/(?:blood-boot|blood-gpu|platform)\.[a-f0-9]{12}\.js"><\/script>$/);
  }
  for (const [, ref] of html.matchAll(/(?:src|href)="(\/[^"]*)"/g)) assert(paths.has(ref), ref);
  if (["setup.html", "outlook.html", "custom-mail.html", "privacy.html", "terms.html"].includes(file)) {
    const content = await readFile(new URL("content/" + file, import.meta.url), "utf8");
    assert(html.includes(content.trim()), "Missing page content in " + file);
  }
}
const home = assets.get("/").toString();
assert.match(home, /Gmail, Outlook and IMAP/);
assert.doesNotMatch(home, /source preview/i);
for (const path of ["/outlook", "/custom-mail"]) {
  const page = assets.get(path).toString();
  assert.doesNotMatch(page, /v1\.0\.0|source build|source preview/i);
}
for (const path of ["/setup", "/outlook", "/custom-mail"]) {
  const page = assets.get(path).toString();
  assert.match(page, /Swipe left or right over the sidebar/);
  assert(page.includes('href="' + path + '" aria-current="page"'));
  for (const other of ["/setup", "/outlook", "/custom-mail"]) assert(page.includes('href="' + other + '"'));
}
assert.match(assets.get("/outlook").toString(), /Calendars.ReadWrite/);
assert.match(assets.get("/custom-mail").toString(), /STARTTLS/);
assert.match(home, /<canvas id="ichor"/);
assert.equal((home.match(/class="download"/g) || []).length, 1);
assert.match(home, /class="download" href="https:\/\/github\.com\/DeepanshuMishraa\/bloodmail\/releases\/latest"/);
assert.match(home, /class="guide" href="\/setup"/);
assert.doesNotMatch(home, /docs\/google-setup\.md/);
assert(assets.get("/sitemap.xml").toString().includes(`<loc>${canonical}/setup</loc>`));
const guide = assets.get("/setup").toString();
assert.match(guide, /Desktop app/);
for (const path of ["flows/enableapi", "auth/overview", "auth/audience", "auth/scopes", "auth/clients"])
  assert(guide.includes("https://console.cloud.google.com/" + path), path);
const oauth = await readFile(new URL("../docs/google-setup.md", import.meta.url), "utf8");
const scopes = oauth.match(/```text\n([\s\S]+?)\n```/)?.[1];
assert(scopes, "Missing default scope list in Google setup docs");
assert(guide.includes(scopes), "Setup scopes differ from the documented desktop defaults");
const wasm = assets.get("/assets/" + compiled.find(f => f.endsWith(".wasm")));
const module = await WebAssembly.compile(wasm);
assert.equal(WebAssembly.Module.imports(module).length, 0);
assert(WebAssembly.Module.exports(module).some(e => e.name === "bw_call"));
const social = assets.get("/bloodmail-og.png");
assert.equal(social.readUInt32BE(16), 1200);
assert.equal(social.readUInt32BE(20), 630);
const preview = assets.get("/inbox.png");
assert.equal(preview.readUInt32BE(16), 2000);
assert.equal(preview.readUInt32BE(20), 546, "Only the first five CodeRabbit rows can be published");
console.log("Public files, navigation and screenshot bounds verified.");

if (process.argv.includes("--live")) {
  for (const host of [canonical, "https://bloodmail-site.d4deepanshu723.workers.dev"]) {
    for (const [url, local] of assets) {
      const address = host + url;
      const response = await fetch(address, { redirect: "manual", signal: AbortSignal.timeout(15000) });
      const expected = paths.get(url) === "404.html" ? 404 : 200;
      assert.equal(response.status, expected, address);
      assert.match(response.headers.get("content-security-policy") || "", /script-src 'self' 'wasm-unsafe-eval'/, address);
      assert(!response.headers.has("set-cookie"));
      if (url.endsWith(".json")) assert(response.headers.get("content-type")?.startsWith("application/json"));
      if (url.endsWith(".png")) assert.match(response.headers.get("content-type"), /^image\/png/);
      if (url.endsWith(".wasm")) assert.match(response.headers.get("content-type"), /^application\/wasm/);
      if (url.endsWith(".js")) assert.match(response.headers.get("content-type"), /javascript/);
      let served = Buffer.from(await response.arrayBuffer());
      // Cloudflare adds a marked crawler policy on the custom domain.
      // Compare our original rules and sitemap verbatim after that prefix.
      if (host === canonical && url === "/robots.txt") {
        const text = served.toString();
        const managed = /^(?:#[^\n]*\n|\n)*?# BEGIN Cloudflare Managed Content\n[\s\S]*?\n# END Cloudflare Managed Content\n\n/i;
        served = Buffer.from(text.replace(managed, ""));
      }
      assert(local.equals(served), `Unexpected content at ${address}`);
      console.log(response.status, address);
    }
  }
}
