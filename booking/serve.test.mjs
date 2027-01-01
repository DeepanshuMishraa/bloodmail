import { test } from "node:test"
import assert from "node:assert/strict"
import { randomBytes, createHash } from "node:crypto"
import { once } from "node:events"
import { mkdtemp, readFile, readdir, rename, rm, writeFile } from "node:fs/promises"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { setTimeout as wait } from "node:timers/promises"
import { bookingServer } from "./serve.mjs"

const origin = "https://book.example.test"
const token = randomBytes(32).toString("base64url")

async function fixture(t, timeout) {
  const directory = await mkdtemp(join(tmpdir(), "booking-test-"))
  const server = bookingServer(directory, origin, timeout)
  server.listen(0, "127.0.0.1")
  await once(server, "listening")
  t.after(async () => {
    server.close()
    await rm(directory, { recursive: true, force: true })
  })
  const url = `http://127.0.0.1:${server.address().port}`
  const post = (path, body, from = origin) => fetch(url + path, {
    method: "POST", headers: { "Content-Type": "application/json", origin: from }, body: JSON.stringify(body),
  })
  return { directory, url, post }
}

test("only the dedicated HTTPS origin can submit bounded requests; GET never books", async t => {
  for (const invalid of ["http://book.example.test", origin + "/page", origin + "?q", "https://user@book.example.test"]) {
    assert.throws(() => bookingServer("", invalid))
  }
  const { directory, url, post } = await fixture(t)
  const page = await fetch(url)
  assert.equal(page.headers.get("cache-control"), "no-store")
  assert.equal(page.headers.get("referrer-policy"), "no-referrer")
  assert.match(page.headers.get("content-security-policy"), /frame-ancestors 'none'/)
  assert.equal((await fetch(url + "/reserve")).status, 404)
  assert.equal((await post("/slots", { token }, "https://other.example.test")).status, 403)
  assert.equal((await post("/slots", { token: "bad" })).status, 400)
  assert.equal((await post("/reserve", { token, start: 0, email: "one@example.test" })).status, 400)
  assert.equal((await post("/reserve", { token, start: 90, email: "two\r\n@example.test" })).status, 400)
  assert.equal((await post("/slots", { token, extra: "x".repeat(1100) })).status, 413)
  assert.deepEqual(await readdir(directory), [])
})

test("no offline queue; an unanswered request expires and cannot produce success", async t => {
  const { directory, post } = await fixture(t, 120)
  assert.equal((await post("/slots", { token })).status, 503)
  assert.equal((await post("/reserve", { token, start: 1, email: "one@example.test" })).status, 502)
  assert.deepEqual(await readdir(directory), [])
})

test("private handoff strips tokens and extras; stale replies and calendar details never reach visitors", async t => {
  const { directory, post } = await fixture(t, 6000)
  const path = name => join(directory, name)
  await writeFile(path("reply"), JSON.stringify({ id: "stale", status: 201 }))
  const pending = post("/slots", { token, email: "ignore@example.test", raw: "not an IPC command" })
  for (let i = 0; i < 100 && !(await readdir(directory)).includes("request"); i++) await wait(20)
  const request = JSON.parse(await readFile(path("request")))
  assert.deepEqual(request, {
    id: request.id, deadline: request.deadline, start: 0, email: "",
    digest: createHash("sha256").update(token).digest("base64url"),
  })
  assert.equal((await post("/slots", { token })).status, 503)
  for (let i = 0; i < 100 && (await readdir(directory)).includes("reply"); i++) await wait(20)
  const slots = [1902345600]
  await writeFile(path("tmp"), JSON.stringify({ id: request.id, status: 200, minutes: 15, slots, title: "Private" }))
  await rename(path("tmp"), path("reply"))
  assert.deepEqual(await (await pending).json(), { minutes: 15, slots })
})
