import assert from "node:assert/strict"
import { execFileSync } from "node:child_process"
import { mkdirSync, readFileSync, writeFileSync } from "node:fs"
import { join } from "node:path"
import { test } from "node:test"
import { temp, remove, stageFixture } from "./desktop.mjs"

test("a confirmed parked reminder survives a failed first OUTBOX update", t => {
  const work = temp()
  t.after(() => remove(work))
  const cwd = stageFixture(work)
  const env = { ...process.env, BLOODMAIL_HOME: join(work, "home") }
  mkdirSync(env.BLOODMAIL_HOME, { mode: 0o700 })
  const native = join(cwd, "native/system.c")
  const source = readFileSync(native, "utf8")
  const patched = source.replace("int32_t bm_save(int32_t slot, SLICE(data)) {", `$&
    static int writes;
    if (slot == 3 && ++writes == 2) return 0;`)
  assert.notEqual(patched, source)
  writeFileSync(native, patched)
  mkdirSync(join(cwd, "tests"), { recursive: true })
  writeFileSync(join(cwd, "tests/parked.blood"), `namespace bloodmail

priv fn missing_fixture() { assert false }

test "parked reminder survives an unwritable outbox" {
    provide { Platform } {
        let storage = random_key() ?? return missing_fixture()
        assert open_storage(storage)
        let login = Credential { client: Client {}, account: "parked@example.test", refresh: "", storage }
        let item = AccountProfile { login, directory: "" }
        let s = App { sample: false, seconds: 1800000000, store: Store { account: item.login.account.clone() } }
        s.prefs.signature = "keep"
        assert save_slot(SETTINGS, std.json.encode(s.prefs))
        let draft = Draft { reminder: ReminderPlan { at: s.seconds + 1000 } }
        s.queue.push(Queued { id: "local", when: s.seconds, held: true, draft })
        assert store_queue(s)
        let box = PassiveMailbox {}
        assert !finish_parked(item, s.seconds * 1000, "local", "confirmed", "proofs", mut box)
        let fresh = passive_outbox(item, s.seconds * 1000) ?? return missing_fixture()
        assert fresh.queue.len() == 1 && fresh.queue[0].held && next_outgoing(fresh.queue) == 0
        assert fresh.prefs.signature == "keep" && fresh.prefs.reminders.len() == 1
        assert fresh.prefs.reminders[0].id == "confirmed" && fresh.prefs.reminders[0].thread == "proofs"
        assert fresh.prefs.reminders[0].plan.at == s.seconds + 1000
    }
}
`)
  execFileSync("blood", ["pkg", "fetch"], { cwd, env })
  execFileSync("blood", ["test", "-k", "parked reminder survives"], { cwd, env, stdio: "inherit" })
})
