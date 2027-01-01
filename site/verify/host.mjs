import { readFile } from "node:fs/promises"

const module = await WebAssembly.compile(await readFile(process.argv[2]))
console.log(JSON.stringify({
  imports: WebAssembly.Module.imports(module).map(i => i.name),
  exports: WebAssembly.Module.exports(module).map(e => e.name),
}))
