import { relay } from './adapter.mjs'
import wasm from './build/relay.wasm'

export default relay(wasm)
