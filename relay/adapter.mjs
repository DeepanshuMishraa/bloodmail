import { createWorker } from './build/blood-worker.mjs'

const decoder = new TextDecoder()
const text = bytes => decoder.decode(bytes)
const cacheURL = (request, path) => new URL(request.url).origin + path

export function relay(module) {
  const worker = createWorker(module, {
    envKeys: ['MANAGED_KEY', 'RECEIPT_KEY', 'BACKGROUND'],
    actions: {
      background(_, {request, env, ctx}) {
        const bindings = Object.create(env, {BACKGROUND: {value: '1'}})
        ctx.waitUntil(worker.fetch(request, bindings, ctx).catch(() => {}))
      },
      random: () => crypto.getRandomValues(new Uint8Array(32)),
      async limit(bytes, {env}) {
        const {binding, key} = JSON.parse(text(bytes))
        return (await env[binding].limit({key})).success ? '1' : '0'
      },
      async read(bytes, {env}) {
        const {keys, single, cacheTtl} = JSON.parse(text(bytes))
        const values = await env.OPENS.get(single ? keys[0] : keys, {cacheTtl})
        return JSON.stringify(single ? values : keys.map(key => values.get(key)))
      },
      async write(bytes, {env}) {
        const {name, value, expiration} = JSON.parse(text(bytes))
        await env.OPENS.put(name, value, {expiration})
      },
      async revision(path, {request}) {
        const hit = await caches.default.match(cacheURL(request, text(path)))
        const epoch = hit ? await hit.text() : ''
        return JSON.stringify({epoch, aborted: !!request.signal?.aborted, now: Date.now()})
      },
      async notify(bytes, {request}) {
        const {path, ttl} = JSON.parse(text(bytes))
        const headers = {'Cache-Control': `max-age=${ttl}`}
        await caches.default.put(cacheURL(request, path), new Response(crypto.randomUUID(), {headers}))
      }
    }
  })
  return worker
}
