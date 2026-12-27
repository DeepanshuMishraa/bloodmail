// Exercise a deployed relay with random, short-lived test identifiers.
// Read the key from a pipe or private file. Never put it in argv or logs.
import assert from 'node:assert/strict'
import {createHmac, randomBytes} from 'node:crypto'
import {readFileSync} from 'node:fs'
import {setTimeout as delay} from 'node:timers/promises'

const origin = process.argv[2]
if (!origin || !origin.startsWith('https://') || new URL(origin).origin !== origin || process.stdin.isTTY) {
  throw Error('Usage: node verify.mjs https://your-relay.example < /path/to/private-key')
}
const encoded = readFileSync(0, 'utf8').trim()
const key = Buffer.from(encoded, 'base64url')
if (key.length !== 32 || key.toString('base64url') !== encoded) throw Error('Invalid relay key format')
const now = () => Math.floor(Date.now() / 1000)
const random = () => randomBytes(32).toString('base64url')
const mac = text => createHmac('sha256', key).update(text).digest('base64url')
const request = (path, options) => fetch(origin + path, {redirect: 'error', signal: AbortSignal.timeout(12000), ...options})

async function check(ids, authorized = true) {
  const query = `check/${now()}/${random()}/${ids.join(',')}`
  const response = await request('/v1/check', {
    method: 'POST', headers: {'Content-Type': 'application/json; charset=utf-8'},
    body: JSON.stringify({query, mac: authorized ? mac(query) : random()})
  })
  if (!authorized) {
    assert.equal(response.status, 403, 'Invalid signatures must be rejected')
    return
  }
  assert.equal(response.status, 200, 'Signed check failed. Verify the origin, key and system time.')
  const {times, proof} = await response.json()
  assert.ok(proof === mac(`result/${query}/${times}`), 'Unexpected response signature')
  const stamps = times === '' ? [] : times.split(',').map(Number)
  assert.equal(stamps.length, ids.length)
  return stamps
}

await check([], false)
await check([])
console.log('Connected. The relay verified the sender and rejected an invalid signature.')

const id = random(), control = random()
const start = now()
// Expire the one synthetic record after ten minutes, not thirty days.
const stamp = start - 30 * 86400 + 600
const path = token => `/o/${stamp}.${token}.${mac(`open/${stamp}/${token}`)}.gif`
assert.equal((await request(path(control), {method: 'HEAD'})).status, 200)
assert.deepEqual(await check([control, id]), [0, 0])
const image = await request(path(id))
assert.equal(image.status, 200)
assert.equal(image.headers.get('Content-Type'), 'image/gif')
assert.match(image.headers.get('Cache-Control') || '', /no-store/)
const gif = Buffer.from(await image.arrayBuffer())
assert.equal(gif.subarray(0, 6).toString(), 'GIF89a')
assert.equal(gif.readUInt16LE(6), 1)
assert.equal(gif.readUInt16LE(8), 1)

// Allow for KV propagation between edges. A HEAD must never record an open.
let opened = 0
for (const seconds of [1, 2, 4, 8, 15, 30, 15]) {
  await delay(seconds * 1000)
  const [unopened, loaded] = await check([control, id])
  assert.equal(unopened, 0)
  if (loaded) { opened = loaded; break }
}
assert.ok(Number.isInteger(opened) && opened >= start - 300 && opened <= now() + 300, 'No valid open recorded')
console.log('One synthetic image load appeared in the signed status check. The HEAD-only control stayed unopened.')
