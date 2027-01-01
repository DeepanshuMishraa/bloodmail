import {readFileSync} from 'node:fs'
import {createInterface} from 'node:readline'
import {relay} from '../adapter.mjs'

const worker = relay(readFileSync(new URL('../build/relay.wasm', import.meta.url)))
const kv = new Map(), cache = new Map()
const state = {reads: 0, writes: [], ttl: []}
const OPENS = {
  async get(ids) {
    state.reads++
    return Array.isArray(ids) ? new Map(ids.map(id => [id, kv.get(id) ?? null])) : kv.get(ids) ?? null
  },
  async put(id, value, options) {
    state.writes.push({id, value, options})
    kv.set(id, value)
  }
}

let pending, matched
async function send({url, options, settings}) {
  const {receipt, managed, pairing, tracking, edge} = settings
  const limit = success => ({limit: async () => ({success})})
  const env = {RECEIPT_KEY: receipt, MANAGED_KEY: managed, PAIR_LIMIT: limit(pairing), RELAY_LIMIT: limit(tracking), OPENS}
  if (edge) globalThis.caches = {default: {
    async match(url) {
      if (edge === 'down') throw Error('unavailable')
      const result = cache.has(url) ? new Response(cache.get(url)) : undefined
      matched?.()
      return result
    },
    async put(url, response) {
      if (edge === 'down') throw Error('unavailable')
      state.ttl.push(response.headers.get('Cache-Control'))
      cache.set(url, await response.text())
    }
  }}
  const work = []
  const reply = await worker.fetch(new Request(url, options), env, {waitUntil(job) { work.push(job) }})
  await Promise.all(work)
  return {status: reply.status, headers: Object.fromEntries(reply.headers), body: [...new Uint8Array(await reply.arrayBuffer())]}
}

for await (const line of createInterface({input: process.stdin})) {
  const cmd = JSON.parse(line)
  let reply
  if (cmd.mode === 'start') {
    const started = Promise.withResolvers()
    matched = () => started.resolve({matched: true})
    pending = send(cmd)
    reply = await Promise.race([started.promise, pending])
    matched = undefined
  } else reply = await (cmd.mode === 'join' ? pending : send(cmd))
  console.log(JSON.stringify({reply, state: {...state, cache: Object.fromEntries(cache)}}))
}
