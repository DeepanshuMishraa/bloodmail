#!/bin/sh
set -eu
cd "$(dirname "$0")"
if ! blood --version | grep -q '^blood 0\.0\.28 '; then
    echo "Build the website with Blood 0.0.28. See site/README.md." >&2
    exit 1
fi
mkdir -p build
blood pkg fetch
blood build liquid.bw_call -o build/liquid.wasm --emit cdylib \
    --target wasm32-unknown-unknown --opt z --lto full
blood build downloads.resolve -o build/downloads.wasm --emit cdylib \
    --target wasm32-unknown-unknown --opt z --lto full
blood build lookup.bw_call -o build/lookup.wasm --emit cdylib \
    --target wasm32-unknown-unknown --opt z --lto full
blood build pages.main --dev -o build/pages
./build/pages
blood run verify.main
