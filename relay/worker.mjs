// Optional, single-owner Workers KV relay. The desktop never registers a
// message or uploads a recipient, mailbox identifier, subject or body.
const encoder = new TextEncoder()
const day = 86400
const lifetime = 30 * day
const opaque = /^[\w-]{43}$/
const pixel = Uint8Array.from(atob('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'), c => c.charCodeAt(0))
const headers = {
  'Cache-Control': 'private, no-store, max-age=0',
  'Referrer-Policy': 'no-referrer',
  'X-Content-Type-Options': 'nosniff'
}

function encode(bytes) {
  return btoa(String.fromCharCode(...new Uint8Array(bytes))).replaceAll('+', '-').replaceAll('/', '_').replace(/=+$/, '')
}

function decode(value) {
  if (typeof value !== 'string' || !opaque.test(value)) throw new Error('Invalid value')
  const bytes = Uint8Array.from(atob(value.replaceAll('-', '+').replaceAll('_', '/') + '='), c => c.charCodeAt(0))
  if (encode(bytes) !== value) throw new Error('Invalid encoding')
  return bytes
}

async function secret(env) {
  return crypto.subtle.importKey('raw', decode(env.RECEIPT_KEY), {name: 'HMAC', hash: 'SHA-256'}, false, ['sign', 'verify'])
}

async function verify(key, text, mac) {
  return crypto.subtle.verify('HMAC', key, decode(mac), encoder.encode(text))
}

async function record(env, path, now) {
  const match = /^\/o\/(\d{10})\.([\w-]{43})\.([\w-]{43})\.gif$/.exec(path)
  if (!match) return
  const [, stamp, id, mac] = match
  const expires = Number(stamp) + lifetime
  // KV expirations must be at least one minute in the future.
  if (Number(stamp) > now + 300 || expires <= now + 65) return
  const key = await secret(env)
  if (!await verify(key, `open/${stamp}/${id}`, mac)) return
  if (await env.OPENS.get(id) === null) {
    await env.OPENS.put(id, String(now), {expiration: expires})
  }
}

function denied() {
  return new Response(null, {status: 403, headers})
}

async function check(request, env, now) {
  // A bounded reader also caps untrusted chunked bodies with no length.
  if (!request.body || !/^application\/json(?:;|$)/i.test(request.headers.get('Content-Type') || '')) return denied()
  const reader = request.body.getReader()
  const bytes = new Uint8Array(2048)
  let length = 0
  for (;;) {
    const {value, done} = await reader.read()
    if (done) break
    if (length + value.length > bytes.length) {
      await reader.cancel()
      return denied()
    }
    bytes.set(value, length)
    length += value.length
  }
  const {query, mac} = JSON.parse(new TextDecoder().decode(bytes.subarray(0, length)))
  if (typeof query !== 'string') return denied()
  const parts = query.split('/')
  const [scope, stamp, nonce, list] = parts
  if (parts.length !== 4 || scope !== 'check' || !/^\d{10}$/.test(stamp) ||
      Math.abs(now - Number(stamp)) > 300 || !opaque.test(nonce)) return denied()
  const ids = list === '' ? [] : list.split(',')
  if (ids.length > 32 || !ids.every(id => opaque.test(id)) || new Set(ids).size !== ids.length) return denied()
  const key = await secret(env)
  if (!await verify(key, query, mac)) return denied()
  const results = ids.length ? await env.OPENS.get(ids) : new Map()
  const times = ids.map(id => results.get(id) || '0').join(',')
  const proof = encode(await crypto.subtle.sign('HMAC', key, encoder.encode(`result/${query}/${times}`)))
  return Response.json({times, proof}, {headers})
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url)
    const now = Math.floor(Date.now() / 1000)
    if (url.pathname === '/v1/check' && request.method === 'POST' && !url.search) {
      try { return await check(request, env, now) } catch { return denied() }
    }
    if (url.pathname.startsWith('/o/') && (request.method === 'GET' || request.method === 'HEAD')) {
      // Valid, expired, malformed and repeated loads all look identical.
      if (request.method === 'GET' && !url.search) ctx.waitUntil(record(env, url.pathname, now).catch(() => {}))
      return new Response(request.method === 'GET' ? pixel : null,
        {headers: {...headers, 'Content-Type': 'image/gif', 'Content-Length': String(pixel.length)}})
    }
    return new Response(null, {status: 404, headers})
  }
}
