import { readFile } from "node:fs/promises"

const [operation, path, redirect, timeout] = process.argv.slice(2)
if (operation === "wasm") {
  const module = await WebAssembly.compile(await readFile(path))
  console.log(JSON.stringify({
    imports: WebAssembly.Module.imports(module).map(i => i.name),
    exports: WebAssembly.Module.exports(module).map(e => e.name),
  }))
} else if (operation === "fetch") {
  const response = await fetch(path, { redirect, signal: AbortSignal.timeout(Number(timeout)) })
  console.log(JSON.stringify({
    status: response.status, headers: Object.fromEntries(response.headers),
    body: Buffer.from(await response.arrayBuffer()).toString("base64"),
  }))
} else throw new Error("Unknown host operation")
