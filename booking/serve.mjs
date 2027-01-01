import { spawn } from "node:child_process"
import { createHash, randomBytes } from "node:crypto"
import { mkdir, mkdtemp, readFile, rename, rm, writeFile } from "node:fs/promises"
import { createServer } from "node:http"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { pathToFileURL } from "node:url"
import { setTimeout as wait } from "node:timers/promises"

const page = await readFile(new URL("index.html", import.meta.url))
const client = await readFile(new URL("visitor.js", import.meta.url))
const randomId = () => randomBytes(16).toString("base64url")

async function exchange(directory, request, timeout) {
  const file = name => join(directory, name)
  const id = randomId()
  const replyDir = file(id)
  const end = Date.now() + timeout
  const deadline = Math.floor((end - 5000) / 1000)
  await mkdir(replyDir, { mode: 0o700 })
  try {
    await writeFile(file("next"), JSON.stringify({ id, deadline, ...request }), { mode: 0o600 })
    await rename(file("next"), file("request"))
    while (Date.now() < end) {
      await wait(80)
      const raw = await readFile(join(replyDir, "reply"), "utf8").catch(error => {
        if (error.code !== "ENOENT") throw error
      })
      if (!raw) continue
      const reply = JSON.parse(raw)
      if (reply.id !== id) continue
      const { status, minutes, slots } = reply
      if (!request.start && status === 200 && [15, 30, 45, 60].includes(minutes) &&
          Array.isArray(slots) && slots.length <= 96 && slots.every(Number.isSafeInteger)) {
        return [200, { minutes, slots }]
      }
      if ((request.start && status === 201) || [400, 409, 410, 502, 503].includes(status)) return [status, {}]
      break
    }
    return [request.start ? 502 : 503, {}]
  } finally {
    try {
      await rm(file("request"), { force: true })
      await rm(file("next"), { force: true })
    } finally {
      await rm(replyDir, { recursive: true, force: true, maxRetries: 2 })
    }
  }
}

export function bookingServer(directory, origin, timeout = 20000) {
  if (!/^https:\/\/[a-z0-9-]+(?:\.[a-z0-9-]+)+$/.test(origin) || new URL(origin).origin !== origin) {
    throw new Error("Set BLOODMAIL_BOOKING_ORIGIN to a dedicated HTTPS origin without a trailing slash")
  }
  let busy = false
  return createServer({ maxHeaderSize: 8192, requestTimeout: 10000 }, async (req, res) => {
    res.setHeader("Cache-Control", "no-store")
    res.setHeader("Referrer-Policy", "no-referrer")
    res.setHeader("X-Content-Type-Options", "nosniff")
    res.setHeader("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
    const send = (status, data = {}, type = "application/json") => {
      res.writeHead(status, { "Content-Type": type })
      res.end(Buffer.isBuffer(data) ? data : JSON.stringify(data))
    }
    if (req.method === "GET" && req.url === "/") return send(200, page, "text/html; charset=utf-8")
    if (req.method === "GET" && req.url === "/visitor.js") return send(200, client, "text/javascript; charset=utf-8")
    if (req.method !== "POST" || !["/slots", "/reserve"].includes(req.url)) return send(404)
    if (req.headers.origin !== origin || req.headers["content-type"] !== "application/json") return send(403)
    if (!(Number(req.headers["content-length"]) <= 1024)) return send(413)
    const reserve = req.url === "/reserve"
    let data
    try {
      let body = ""
      for await (const chunk of req) body += chunk
      data = JSON.parse(body)
    } catch { return send(400) }
    if (typeof data?.token !== "string" || !/^[\w-]{43}$/.test(data.token)) return send(400)
    if (reserve && (!Number.isSafeInteger(data.start) || data.start <= 0 ||
        typeof data.email !== "string" || !/^[!-~]{3,254}$/.test(data.email))) return send(400)
    if (busy) return send(503)
    busy = true
    try {
      const digest = createHash("sha256").update(data.token).digest("base64url")
      send(...await exchange(directory, { digest, start: reserve ? data.start : 0, email: reserve ? data.email : "" }, timeout))
    } catch { send(reserve ? 502 : 503) }
    finally { busy = false }
  })
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [, , exe, ...args] = process.argv
  if (!exe) throw new Error("Usage: node booking/serve.mjs /path/to/bloodmail")
  const directory = await mkdtemp(join(tmpdir(), "bloodmail-booking-"))
  try {
    const server = bookingServer(directory, process.env.BLOODMAIL_BOOKING_ORIGIN)
    await new Promise((resolve, reject) => server.once("error", reject).listen(8789, "127.0.0.1", resolve))
    try {
      const app = spawn(exe, args, {
        stdio: "inherit", env: { ...process.env, BLOODMAIL_BOOKING_DIR: directory },
      })
      process.exitCode = await new Promise((resolve, reject) => app.once("error", reject).once("exit", code => resolve(code ?? 1)))
    } finally { server.close() }
  } finally { await rm(directory, { recursive: true, force: true }) }
}
