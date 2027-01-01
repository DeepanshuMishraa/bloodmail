#!/bin/sh
set -eu
cd "$(dirname "$0")/worker"
mkdir -p ../build
blood pkg fetch
blood build relay.bw_worker_call --target wasm32-unknown-unknown --emit cdylib \
    --opt z --lto full -o ../build/relay.wasm

cd ../build
rev=7fa7b4e35525c610d31d289cbc2b05f0baa4982f
digest=b059668e3c893199af894e9d7e2c14308b93d12079a5bd2afeeef9b4ba653330
verify() {
    [ -f "$1" ] && [ "$(openssl dgst -sha256 -r "$1" | cut -d' ' -f1)" = "$digest" ]
}
if ! verify blood-worker.mjs; then
    tmp=$(mktemp ./worker.XXXXXXXX)
    trap 'rm -f "$tmp"' EXIT
    curl -fsSL --proto '=https' --proto-redir '=https' --retry 3 \
        "https://raw.githubusercontent.com/anomalyco/blood-web/$rev/js/blood-worker.min.js" -o "$tmp"
    verify "$tmp" || { echo 'Unexpected blood-web Worker runtime checksum' >&2; exit 1; }
    mv "$tmp" blood-worker.mjs
fi
