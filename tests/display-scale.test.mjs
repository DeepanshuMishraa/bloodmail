import assert from "node:assert/strict"
import { test } from "node:test"
import { Desktop } from "./desktop.mjs"

for (const [screen, override, expected] of [
  ["3440x1440", undefined, "1140x740"],
  ["3840x2160", undefined, "1140x740"],
  ["3840x2160", "1", "1140x740"],
  ["3840x2160", "2", "2280x1480"],
  ["3440x1440", "2", "2280x1328"],
]) {
  test(`X11 ${screen} at ${override ?? "default"} scale`, async t => {
    const ui = new Desktop()
    t.after(() => ui.close())
    if (override === undefined) delete ui.env.BLOODMAIL_SCALE
    else ui.env.BLOODMAIL_SCALE = override
    await ui.display(screen)
    await ui.launch("--demo")
    const geometry = await ui.xdo("getwindowgeometry", ui.wid)
    assert.equal(geometry.match(/Geometry: (\d+x\d+)/)?.[1], expected)
  })
}
