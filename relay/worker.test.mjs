import assert from 'node:assert/strict'
import {createHmac, randomBytes} from 'node:crypto'
import test from 'node:test'
import worker from './worker.mjs'

const stamp = () => Math.floor(Date.now() / 1000)
const random = () => randomBytes(32).toString('base64url')
const key = random()
const mac = text => createHmac('sha256', Buffer.from(key, 'base64url')).update(text).digest('base64url')
const url = (id, time = stamp()) => `/o/${time}.${id}.${mac(`open/${time}/${id}`)}.gif`
const origin = 'https://receipts.test'

function fixture() {
  const values = new Map(), writes = [], reads = []
  const OPENS = {
    async get(ids) {
      reads.push(ids)
      if (Array.isArray(ids)) return new Map(ids.map(id => [id, values.get(id) ?? null]))
      return values.get(ids) ?? null
    },
    async put(id, value, options) {
      writes.push({id, value, options})
      values.set(id, value)
    }
  }
  async function send(path, options) {
    const work = []
    const reply = await worker.fetch(new Request(origin + path, options), {RECEIPT_KEY: key, OPENS}, {waitUntil(job) { work.push(job) }})
    await Promise.all(work)
    return reply
  }
  function check(query, signature = mac(query)) {
    return send('/v1/check', {method: 'POST', headers: {'Content-Type': 'application/json; charset=utf-8'},
      body: JSON.stringify({query, mac: signature})})
  }
  return {send, check, writes, reads}
}

test('verification works before sending, lookup is ordered and only one approximate time is retained', async () => {
  const {send, check, writes, reads} = fixture()
  const setup = `check/${stamp()}/${random()}/`
  assert.deepEqual(await (await check(setup)).json(), {times: '', proof: mac(`result/${setup}/`)})
  assert.equal(reads.length, 0)
  const id = random(), start = stamp() - 86400
  const path = url(id, start)
  const first = await send(path)
  assert.equal(first.status, 200)
  assert.equal(first.headers.get('Content-Type'), 'image/gif')
  assert.match(first.headers.get('Cache-Control'), /no-store/)
  assert.equal(first.headers.get('Set-Cookie'), null)
  const bytes = Buffer.from(await first.arrayBuffer())
  assert.equal(bytes.subarray(0, 6).toString(), 'GIF89a')
  assert.equal(bytes.readUInt16LE(6), 1)
  assert.equal(bytes.readUInt16LE(8), 1)
  await send(path)
  assert.equal(writes.length, 1)
  const when = writes[0].value
  assert.ok(Math.abs(Number(when) - stamp()) <= 2)
  assert.deepEqual(writes, [{id, value: when, options: {expiration: start + 30 * 86400}}])
  const query = `check/${stamp()}/${random()}/${random()},${id}`
  const times = `0,${when}`
  assert.deepEqual(await (await check(query)).json(), {times, proof: mac(`result/${query}/${times}`)})
})

test('HEAD, malformed, tampered, future and expired GETs never touch storage', async () => {
  const {send, reads} = fixture()
  const id = random(), path = url(id)
  const head = await send(path, {method: 'HEAD'})
  assert.equal(head.status, 200)
  assert.equal((await head.arrayBuffer()).byteLength, 0)
  for (const bad of [path.replace(id, random()), path + '?bypass=1', '/o/invalid.gif', url(id, stamp() + 600),
      url(id, stamp() - 30 * 86400)]) {
    const answer = await send(bad)
    assert.equal(answer.status, 200)
    assert.equal(answer.headers.get('Content-Type'), 'image/gif')
  }
  assert.equal(reads.length, 0)
})

test('a recipient cannot query status with the public image signature', async () => {
  const {check, send, reads} = fixture()
  const id = random(), now = stamp(), query = `check/${now}/${random()}/${id}`
  assert.equal((await check(query, mac(`open/${now}/${id}`))).status, 403)
  assert.equal((await check(query, random())).status, 403)
  for (const bad of [query + ',' + id, query.replace(now, now - 900), query.replace('check', 'open'),
      query.replace(id, '<bad>'), query + ',' + Array.from({length: 32}, random).join(','), 'x'.repeat(2500)]) {
    assert.equal((await check(bad)).status, 403)
  }
  assert.equal((await send('/v1/check')).status, 404)
  assert.equal(reads.length, 0)
})
