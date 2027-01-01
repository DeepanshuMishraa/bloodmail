import assert from "node:assert/strict"
import { execFileSync, spawn, spawnSync } from "node:child_process"
import { once } from "node:events"
import { existsSync, readFileSync } from "node:fs"
import { join } from "node:path"
import { createInterface } from "node:readline"
import { after, before, test } from "node:test"
import { setTimeout as wait } from "node:timers/promises"
import { Desktop, buildFixture, remove, root, temp } from "./desktop.mjs"
import { Fixture, address } from "./provider.mjs"

const work = temp()
let exe
before(() => { exe = buildFixture(work) })
after(() => remove(work))

async function connected(t, env = {}) {
  const ui = new Desktop({ exe, provider: new Fixture(), env })
  t.after(() => ui.close())
  await ui.launch("--dark")
  await ui.click(570, 395)
  await ui.authorize(address)
  return ui
}

const visible = ui => spawnSync("xdotool", ["search", "--onlyvisible", "--name", "^Bloodmail$"],
  { env: ui.env, encoding: "utf8" }).stdout.trim() === ui.wid

async function settings(ui, width = 1140, height = 684) {
  await ui.xdo("windowsize", ui.wid, width, height)
  const down = width === 560 ? ["Page_Down", "Page_Down", "Down"] : Array(12).fill("Down")
  await ui.key("ctrl+comma", "Home", ...down)
  await ui.xdo("mousemove", 1, 1)
  await wait(220)
}

async function capture(ui, name) {
  if (!process.env.BM_CAPTURE_DIR) return
  await wait(300)
  execFileSync("import", ["-window", ui.wid, join(process.env.BM_CAPTURE_DIR, name + ".png")], { env: ui.env })
}

test("close exits by default, Run in background is keyboard accessible and persists across Quit", async t => {
  const ui = await connected(t)
  const pref = join(ui.home, "run-in-background")
  assert(!existsSync(pref))
  await ui.click(1119, 25)
  assert.deepEqual(await ui.closed, [0, null])
  await ui.launch("--light")
  await settings(ui)
  await capture(ui, "background-off")
  await ui.key(...Array(13).fill("Tab"), "space")
  await ui.until(() => existsSync(pref) && readFileSync(pref, "utf8") === "on", "saved opt-in")
  await ui.key("Escape", "ctrl+n")
  await ui.xdo("type", "draft@example.test")
  await ui.key("ctrl+shift+w")
  await ui.until(() => !visible(ui), "hidden editor")
  const recovery = readFileSync(join(ui.home, "draft.bm"))
  assert(recovery.length && !recovery.includes("draft@example.test"))
  execFileSync(exe, [], { env: ui.env, timeout: 4000 })
  await ui.until(() => visible(ui), "same editor reopened")
  assert.equal(await ui.xdo("getwindowfocus"), ui.wid)
  assert.equal(await ui.xdo("search", "--name", "^Bloodmail$"), ui.wid)
  await ui.quit()
  await ui.launch("--light")
  await ui.click(1119, 25)
  await ui.until(() => !visible(ui), "persisted opt-in")
  execFileSync(exe, [], { env: ui.env, timeout: 4000 })
  await ui.until(() => visible(ui), "application reactivated")
  await settings(ui, 560, 568)
  await ui.click(503, 237)
  await ui.until(() => !existsSync(pref), "saved opt-out")
  await ui.key("ctrl+shift+w")
  assert.deepEqual(await ui.closed, [0, null])
  assert(!ui.provider.uploads.length)
})

test("hidden IDLE posts one redacted native alert and its action reopens the same window", async t => {
  if (spawnSync("dbus-run-session", ["--", "/usr/bin/python3", "-c", "import dbus, gi"]).status !== 0)
    return t.skip("Requires dbus-run-session, python3-dbus and python3-gi")
  const bus = spawn("dbus-run-session", ["--", "/usr/bin/python3", "-u", join(root, "tests/notification_service.py")],
    { stdio: ["pipe", "pipe", "inherit"] })
  t.after(() => bus.stdin.end())
  const lines = createInterface({ input: bus.stdout })
  const [session] = await once(lines, "line", { signal: AbortSignal.timeout(5000) })
  const alerts = []
  lines.on("line", line => alerts.push(JSON.parse(line)))
  const ui = await connected(t, { DBUS_SESSION_BUS_ADDRESS: session })
  const source = ui.provider
  const message = source.message.bind(source)
  source.message = (...args) => ({ ...message(...args), internalDate: String(Date.now()) })
  await settings(ui)
  await ui.click(995, 353)
  await ui.xdo("mousemove", 1, 1)
  await capture(ui, "background-on")
  await settings(ui, 560, 568)
  await capture(ui, "background-compact")
  await ui.xdo("windowsize", ui.wid, 1140, 684)
  await ui.click(192, 347)
  await ui.click(999, 223)
  await ui.click(1119, 25)
  await ui.until(() => !visible(ui), "closed window")
  source.history = 1
  source.idle.write("*")
  await ui.until(() => alerts.length, "desktop notification")
  assert(!visible(ui))
  assert.deepEqual(alerts, [["Bloodmail", "New mail", "Open your new message"]])
  bus.stdin.write("open\n")
  await ui.until(() => visible(ui) && source.seen(address, "/messages/h0/modify"), "opening the notified email")
  assert.equal(alerts.length, 1)
  await ui.key("ctrl+shift+w")
  await ui.until(() => !visible(ui), "hidden reader")
  ui.app.kill("SIGTERM")
  assert.deepEqual(await ui.closed, [0, null])
  await ui.launch("--dark")
  await ui.quit()
})
