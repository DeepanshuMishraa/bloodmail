import test from "node:test"
import assert from "node:assert/strict"
import Discussion from "./policy.js"

const owner = "studio:alex"
const guest = "studio:maya"
const now = Date.UTC(2027, 0, 1)
const message = () => ({
  sender: "Priya", sent: "11:24", text: "The proofs are ready.", selected: true,
  bcc: "private@example.test", history: "Earlier mail", providerId: "123",
  files: [{ name: "proof.txt", bytes: new Uint8Array([65]), selected: true },
          { name: "budget.csv", bytes: new Uint8Array([66]) }]
})
const open = () => new Discussion(owner, [guest, "studio:jo"], [message()], now)

test("reads expose only reviewed text and explicitly selected files, never the live thread", () => {
  const mail = [message()]
  const room = new Discussion(owner, [guest], mail, now)
  mail[0].files[0].bytes[0] = 90
  mail[0].text = "Correction"
  mail.push(message())
  const view = room.read(guest, now)
  assert.deepEqual(view.messages, [{
    sender: "Priya", sent: "11:24", text: "The proofs are ready.",
    files: [{ name: "proof.txt", bytes: new Uint8Array([65]) }]
  }])
  view.messages[0].files[0].bytes.fill(0)
  assert.equal(room.read(owner, now).messages[0].files[0].bytes[0], 65)
})

test("an empty scope, unchecked message or missing identity cannot be shared", () => {
  assert.throws(() => new Discussion(owner, [], [message()], now))
  assert.throws(() => new Discussion(owner, [guest], [], now))
  assert.throws(() => new Discussion(owner, [guest], [{ ...message(), selected: false }], now))
  assert.throws(() => new Discussion(owner, [null], [message()], now))
})

test("comments are separate from message text, files and the original mailbox", () => {
  const mail = message()
  const room = new Discussion(owner, [guest], [mail], now)
  const before = room.read(owner, now).messages
  room.post(guest, now, "Internal price: 420")
  const view = room.read(owner, now)
  assert.deepEqual(view.messages, before)
  assert.deepEqual(mail, message())
  assert.deepEqual(view.comments, [{ author: guest, at: now, text: "Internal price: 420" }])
  assert.throws(() => room.post(guest, now, "  "))
})

test("uninvited teammates, other accounts and unauthenticated callers cannot read or post", () => {
  const room = open()
  for (const actor of ["studio:paul", "other:maya", "maya@example.test", null]) {
    assert.throws(() => room.read(actor, now), /Unavailable/)
    assert.throws(() => room.post(actor, now, "test"), /Unavailable/)
  }
})

test("only the owner can remove access; stale views cannot restore it", () => {
  const room = open()
  const previous = room.read(guest, now)
  assert.throws(() => room.revoke(guest, now, "studio:jo"), /Unavailable/)
  assert.throws(() => room.close(guest, now), /Unavailable/)
  room.revoke(owner, now, guest)
  previous.members.push(guest)
  assert.throws(() => room.read(guest, now), /Unavailable/)
  assert.throws(() => room.post(guest, now, "late"), /Unavailable/)
  assert.deepEqual(room.read("studio:jo", now).members, ["studio:jo"])
  room.close(owner, now)
  for (const actor of [owner, "studio:jo", null]) assert.throws(() => room.read(actor, now), /Unavailable/)
})

test("server time limits access even for the owner and recent commenters", () => {
  const room = open()
  const end = now + 30 * 86400000
  room.post(guest, end - 1, "Last comment")
  assert.throws(() => room.read(owner, end), /Unavailable/)
  assert.throws(() => room.post(guest, end, "late"), /Unavailable/)
  assert.throws(() => room.read(guest, NaN), /Unavailable/)
})
