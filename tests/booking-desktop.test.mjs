import { test } from "node:test"
import assert from "node:assert/strict"
import { execFileSync, spawn } from "node:child_process"
import { once } from "node:events"
import { copyFileSync, existsSync, mkdirSync } from "node:fs"
import { join } from "node:path"
import { setTimeout as wait } from "node:timers/promises"
import { Desktop, buildFixture, temp, remove, root } from "./desktop.mjs"
import { Fixture, address } from "./provider.mjs"

class CalendarFixture extends Fixture {
  conflicts = []
  writes = []
  reply(call) {
    if (call.path.endsWith("/calendarList")) return [200, { items: [
      { id: address, primary: true, accessRole: "owner", summary: "Personal", timeZone: "Etc/UTC" },
      { id: "studio", selected: true, accessRole: "writer", summary: "Studio", timeZone: "Etc/UTC" },
    ] }]
    if (call.path.endsWith("/events")) {
      if (call.method === "POST") {
        assert(call.path.endsWith("/studio/events"))
        assert.equal(call.email, address)
        const item = JSON.parse(call.body)
        assert.equal(item.attendees, undefined)
        assert.equal(item.summary, "Booking · jamie@studio.test")
        this.writes.push(item)
        if (this.unconfirmed) return [200, {}]
        if (this.holdWrite) return new Promise(resolve => { this.refuse = () => resolve([403, {}]) })
        if (this.writeError) return [this.writeError, {}]
        return [201, { id: "new-event", ...item }]
      }
      if (this.offline) return [503, ""]
      if (this.hold) return new Promise(resolve => { this.release = () => resolve([200, { items: [] }]) })
      return [200, { items: call.path.endsWith("/studio/events") ? [] : this.conflicts }]
    }
    return super.reply(call)
  }
}

test("composer to visitor: fresh cross-calendar conflicts, single-use writes and revocation", async t => {
  const work = temp()
  t.after(() => remove(work))
  const origin = "https://book.example.test"
  const cwd = join(root, "booking")
  const exe = join(work, "serve")
  execFileSync("blood", ["pkg", "fetch"], { cwd })
  execFileSync("blood", ["build", "--dev", "-o", exe], { cwd })
  for (const name of ["index.html", "visitor.js"]) copyFileSync(join(cwd, name), join(work, name))
  const server = spawn(exe, [process.execPath, "-e", "console.log(process.env.BLOODMAIL_BOOKING_DIR); process.stdin.resume()"],
    { env: { ...process.env, BLOODMAIL_BOOKING_ORIGIN: origin }, stdio: ["pipe", "pipe", "inherit"] })
  const closed = once(server, "exit")
  let directory
  t.after(async () => {
    server.stdin.end()
    assert.deepEqual(await closed, [0, null])
    if (directory) assert(!existsSync(directory))
  })
  directory = (await once(server.stdout, "data", { signal: AbortSignal.timeout(5000) }))[0].toString().trim()
  assert(existsSync(directory))
  const provider = new CalendarFixture()
  const ui = new Desktop({ exe: buildFixture(work), provider,
    env: { BLOODMAIL_BOOKING_ORIGIN: origin, BLOODMAIL_BOOKING_DIR: directory } })
  t.after(() => ui.close())
  const email = "jamie@studio.test"
  const api = (token, start) => fetch(`http://127.0.0.1:8789/${start ? "reserve" : "slots"}`, {
    method: "POST", headers: { origin, "Content-Type": "application/json" },
    body: JSON.stringify(start ? { token, start, email } : { token }),
  })
  async function capture(name) {
    const dir = process.env.BM_CAPTURE_DIR
    if (!dir) return
    mkdirSync(dir, { recursive: true })
    await ui.xdo(...ui.point(12, 110))
    await wait(300)
    execFileSync("import", ["-display", ui.env.DISPLAY, "-window", ui.wid, join(dir, name + ".png")], { env: ui.env })
  }
  await ui.launch("--light")
  await ui.click(570, 395)
  await ui.authorize(address)
  const other = "maya@example.test"
  const height = async () => Number((await ui.xdo("getwindowgeometry", "--shell", ui.wid)).match(/HEIGHT=(\d+)/)[1])
  await ui.click(27, 25)
  await wait(240)
  await ui.click(250, 73)
  await wait(240)
  await ui.click(570, Math.floor(await height() / 2) - 66)
  await ui.authorize(other)
  const seenSince = (offset, email, path) => provider.requests.slice(offset).some(r => r.email === email && r.path.endsWith(path))
  const added = provider.requests.length
  await ui.key("ctrl+1")
  await ui.until(() => seenSince(added, address, "/profile"), "booking owner selected")
  await wait(320)
  async function compose() {
    await ui.key("ctrl+n")
    await wait(220)
    for (const text of [email, "Design review"]) {
      await ui.xdo("type", "--delay", "3", text)
      await ui.key("Tab")
    }
    await ui.xdo("type", "--delay", "3", "Hi Jamie, pick a time that works for you.")
    await ui.key("Return", "Return")
    await wait(250)
  }
  async function insert(existing, theme) {
    await ui.click(749, 551)
    if (theme === "light") await capture("booking-menu")
    await ui.key(...Array(existing + 1).fill("Up"), "Return")
    await wait(250)
    await ui.click(760, 244)
    await ui.click(661, 385)
    if (theme) {
      await capture(`booking-${theme}`)
      await ui.xdo("windowsize", ui.wid, 560, 420)
      await ui.key("Tab")
      await capture(`booking-${theme}-compact`)
      await ui.xdo("windowsize", ui.wid, 1140, 708)
      await wait(250)
    }
    await ui.click(716, 525)
    await ui.key("ctrl+a", "ctrl+c")
    const text = execFileSync("xclip", ["-o", "-selection", "clipboard"], { env: ui.env, encoding: "utf8" })
    const token = text.match(/https:\/\/book\.example\.test\/#([\w-]{43})/)?.[1]
    assert(token, "Expected an opaque link in the draft")
    await ui.key("BackSpace")
    return token
  }
  await compose()
  const one = await insert(0, "light")
  const two = await insert(1)
  const three = await insert(2)
  assert.equal(new Set([one, two, three]).size, 3)
  const response = await api(one)
  assert.equal(response.status, 200)
  const { minutes, slots } = await response.json()
  assert.equal(minutes, 45)
  assert.equal(slots.length, 10)
  assert.equal(slots[1] - slots[0], 45 * 60)
  provider.conflicts = [{ id: "new-conflict", summary: "Private event",
    start: { dateTime: new Date(slots[0] * 1000).toISOString() },
    end: { dateTime: new Date(slots[1] * 1000).toISOString() } }]
  assert.equal((await api(one, slots[0])).status, 409)
  assert.equal((await api(one, slots[1] + 60)).status, 409)
  assert.equal(provider.writes.length, 0)
  const concurrent = await Promise.all([api(one, slots[1]), api(two, slots[1])])
  assert.deepEqual(concurrent.map(r => r.status).sort(), [201, 503])
  const [used, unused] = concurrent[0].status === 201 ? [one, two] : [two, one]
  assert.equal((await api(used, slots[2])).status, 410)
  assert.equal((await api(unused, slots[1])).status, 409)
  assert.equal(provider.writes.length, 1)
  assert.equal(provider.writes[0].start.timeZone, "UTC")
  assert.equal(provider.writes[0].end.timeZone, "UTC")
  assert.equal(Date.parse(provider.writes[0].start.dateTime + "Z") / 1000, slots[1])
  assert.equal(Date.parse(provider.writes[0].end.dateTime + "Z") / 1000, slots[2])
  const available = await (await api(unused)).json()
  assert.deepEqual(available, { minutes, slots: slots.slice(2) })
  provider.hold = true
  const pending = api(three, slots[2])
  await ui.until(() => provider.release, "final calendar refresh")
  await ui.click(749, 551)
  await ui.key("Up", "Return")
  await wait(250)
  await capture("booking-revoke")
  await ui.click(700, 406)
  provider.hold = false
  provider.release()
  assert.equal((await pending).status, 410)
  assert.equal((await api(three)).status, 410)
  provider.offline = true
  assert.equal((await api(unused, slots[2])).status, 503)
  assert.equal(provider.writes.length, 1)
  await ui.quit()
  provider.offline = false
  provider.requests.length = 0
  ui.env.TZ = "UTC-2"
  await ui.launch("--light")
  await ui.until(() => provider.seen(address, "/events"), "calendar with a mismatched device offset")
  assert.equal((await api(unused)).status, 503)
  assert.equal((await api(unused, slots[2] - 7200)).status, 503)
  assert.equal(provider.writes.length, 1)
  await ui.quit()
  ui.env.TZ = "Etc/UTC"
  provider.requests.length = 0
  await ui.launch("--dark")
  await ui.until(() => provider.seen(address, "/events"), "reopened calendar")
  assert.equal((await api(three)).status, 410)
  assert.equal((await api(used)).status, 410)
  assert.equal((await api(unused, slots[1])).status, 409)
  await compose()
  const four = await insert(1, "dark")
  provider.unconfirmed = true
  assert.equal((await api(four, slots[2])).status, 502)
  assert.equal((await api(unused, slots[2])).status, 409)
  assert.equal(provider.writes.length, 2)
  provider.unconfirmed = false
  provider.holdWrite = true
  const refused = api(unused, slots[3])
  await ui.until(() => provider.refuse, "pending booking write")
  const writing = provider.requests.length
  await ui.key("ctrl+2")
  const y = await height() - 26
  try {
    await capture("booking-standby")
    await ui.until(async () => {
      const chrome = await ui.pixel(94, y)
      return Math.abs(await ui.pixel(125, y) - chrome) > 0x666666 && Math.abs(await ui.pixel(109, y) - chrome) < 0x666666
    }, "second account selected")
  } finally {
    provider.holdWrite = false
    provider.refuse()
  }
  assert.equal((await refused).status, 503)
  assert.equal(provider.writes.length, 3)
  await ui.until(() => seenSince(writing, other, "/profile"), "second account online")
  assert.equal((await api(unused)).status, 410)
  await ui.quit()
  const reopened = provider.requests.length
  await ui.launch("--light")
  await ui.until(() => seenSince(reopened, other, "/events"), "second account reopened")
  assert.equal((await api(unused)).status, 410)
  const switching = provider.requests.length
  await ui.key("ctrl+1")
  await ui.until(() => seenSince(switching, address, "/profile"), "original booking owner reopened")
  assert.equal((await api(four)).status, 410)
  assert.equal((await api(used)).status, 410)
  assert.deepEqual(await (await api(unused)).json(), { minutes, slots: slots.slice(3) })
  provider.writeError = 503
  assert.equal((await api(unused, slots[3])).status, 502)
  assert.equal((await api(unused, slots[3])).status, 410)
  assert.equal(provider.writes.length, 4)
  assert(!provider.requests.some(r => r.path.endsWith("/send")))
})
