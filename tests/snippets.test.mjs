import assert from "node:assert/strict"
import { execFileSync } from "node:child_process"
import { generateKeyPairSync } from "node:crypto"
import { test } from "node:test"
import { setTimeout as wait } from "node:timers/promises"
import { buildFixture, Desktop, remove, temp } from "./desktop.mjs"
import { address, Fixture } from "./provider.mjs"

test("snippets with the same name stay local to each mailbox across switches and restarts", async t => {
  const work = temp()
  t.after(() => remove(work))
  const { publicKey } = generateKeyPairSync("rsa", { modulusLength: 3072 })
  const exe = buildFixture(work, { updates: publicKey })
  const provider = new Fixture()
  const ui = new Desktop({ exe, provider, env: { BLOODMAIL_TEST_RELEASE: work } })
  t.after(() => ui.close())

  async function create(body) {
    await ui.key("ctrl+n", "ctrl+t", "ctrl+n")
    await ui.xdo("type", "Greeting")
    await ui.key("Tab")
    await ui.xdo("type", body)
    await ui.key("ctrl+s", "Escape", "Escape")
    await wait(300)
  }
  async function copied(expected) {
    await ui.key("ctrl+c")
    await ui.until(() => {
      try {
        return execFileSync("xclip", ["-selection", "clipboard", "-o"],
          { env: ui.env, encoding: "utf8", timeout: 2000 }) === expected
      } catch { return false }
    }, "selected snippet text")
  }
  async function verify(body) {
    await ui.key("ctrl+n", "ctrl+t", "ctrl+e")
    await copied("Greeting")
    await ui.key("Tab", "ctrl+a")
    await copied(body)
    await ui.key("Escape", "Escape", "Escape")
    await wait(300)
  }

  await ui.launch("--light")
  await ui.click(570, 395)
  await ui.authorize(address)
  await create("Hello from Alex")
  await ui.quit()
  await ui.launch("--light")
  await wait(800)
  await verify("Hello from Alex")
  await ui.click(27, 25)
  await wait(240)
  await ui.click(250, 73)
  await wait(240)
  const geometry = await ui.xdo("getwindowgeometry", "--shell", ui.wid)
  const height = Number(geometry.match(/HEIGHT=(\d+)/)[1])
  await ui.click(570, Math.floor(height / 2) - 66)
  await ui.authorize("maya@example.test")
  await create("Hello from Maya")
  await ui.key("ctrl+1")
  await wait(650)
  await verify("Hello from Alex")
  await ui.key("ctrl+2")
  await wait(650)
  await verify("Hello from Maya")
  await ui.quit()
  await ui.launch("--dark")
  await wait(800)
  await verify("Hello from Maya")
  await ui.quit()
  assert.equal(provider.uploads.length, 0)
  assert(!provider.requests.some(r => r.path.endsWith("/send")))
})
