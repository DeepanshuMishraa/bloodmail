async function setup(link) {
  const response = await fetch(link.dataset.module)
  const { instance } = await WebAssembly.instantiate(await response.arrayBuffer())
  const wasm = instance.exports
  wasm.__wasm_call_ctors?.()
  function resolve(release, input) {
    const bytes = new TextEncoder().encode(JSON.stringify(input))
    const size = bytes.length + 1024
    const ptr = wasm.blood_alloc(size, 16) >>> 0
    if (!ptr) throw new Error("WebAssembly allocation failed")
    try {
      new Uint8Array(wasm.memory.buffer, ptr, bytes.length).set(bytes)
      const out = ptr + bytes.length
      const n = wasm.resolve(release, ptr, bytes.length, out, size - bytes.length)
      return JSON.parse(new TextDecoder().decode(new Uint8Array(wasm.memory.buffer, out, n)))
    } finally { wasm.blood_free(ptr, size) }
  }

  const { userAgentData: hints, platform, userAgent: agent, maxTouchPoints: touch } = navigator
  const device = { platform, agent, touch, hint: hints?.platform, mobile: hints?.mobile }
  const build = resolve(false, device)
  if (!build) return
  const label = link.querySelector("span")
  const icon = link.querySelector("img")
  const generic = label.textContent
  const defaultIcon = icon.src
  link.dataset.target = build.target
  icon.src = build.icon
  label.textContent = build.label
  link.title = build.title
  hints?.getHighEntropyValues?.(["architecture", "bitness", "wow64"]).then(({ architecture, bitness, wow64 }) => {
    if (resolve(false, { ...device, architecture, bitness, wow64 })) return
    delete link.dataset.target
    link.removeAttribute("title")
    icon.src = defaultIcon
    label.textContent = generic
  }).catch(() => {})
  link.addEventListener("click", async e => {
    if (!link.dataset.target || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return
    e.preventDefault()
    if (link.hasAttribute("aria-busy")) return
    link.setAttribute("aria-busy", "true")
    const timer = new AbortController()
    const timeout = setTimeout(() => timer.abort(), build.timeout)
    let url = link.href
    try {
      const result = await fetch(build.api, {
        credentials: build.credentials, referrerPolicy: build.referrer, signal: timer.signal,
      }).catch(() => null)
      const body = result?.ok ? await result.text().catch(() => "") : ""
      url = resolve(true, { target: build.target, status: result?.status ?? 0, body })
    } finally {
      clearTimeout(timeout)
      link.removeAttribute("aria-busy")
      location.assign(link.dataset.target ? url : link.href)
    }
  })
}

const link = document.querySelector(".download")
if (link) setup(link).catch(() => {})
