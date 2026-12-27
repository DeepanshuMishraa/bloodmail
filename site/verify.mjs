// Run from the checkout before and after a Wrangler deploy. No Google account is required.
import assert from "node:assert/strict";
import { readFile, readdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { join } from "node:path";

const root = fileURLToPath(new URL("public/", import.meta.url));
const canonical = "https://bloodmail.dipxsy.app";
const paths = new Map([
  ["/", "index.html"], ["/privacy", "privacy.html"], ["/terms", "terms.html"],
  ["/missing-bloodmail-page", "404.html"],
]);
const files = [
  "site.css", "icon.png", "ruby.png", "inbox.png", "fonts/Allo-Regular.woff2",
  "fonts/Allo-SemiBold.woff2", "fonts/GeistMono-Regular.woff2",
  "fonts/Allo-OFL.txt", "fonts/GeistMono-OFL.txt",
];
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
  if (!file.endsWith(".html")) continue;
  const html = local.toString();
  for (const link of ["/", "/privacy", "/terms"]) {
    assert(html.includes(`href="${link}"`), `${file} must link to ${link}`);
  }
  if (file !== "404.html") assert(html.includes(`rel="canonical" href="${canonical}${url}"`));
  assert.doesNotMatch(html, /<(?:script|iframe|form)\b/i);
}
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
      assert.match(response.headers.get("content-security-policy") || "", /script-src 'none'/, address);
      assert(!response.headers.has("set-cookie"), address);
      assert(local.equals(Buffer.from(await response.arrayBuffer())), `Unexpected content at ${address}`);
      console.log(response.status, address);
    }
  }
}
