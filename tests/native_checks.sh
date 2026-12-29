#!/usr/bin/env bash
# Standalone native regression tests for Linux. No credentials or display needed.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
compiler=( "${CC:-clang}" -std=c23 -D_GNU_SOURCE -pthread -Inative )
"${compiler[@]}" tests/account_channels.c native/{photo,system,agents,private,attachments,download}.c \
    -o "$work/channels" -lsodium -ldl
"$work/channels"
"${compiler[@]}" tests/haptics.c -o "$work/haptics"
"$work/haptics"
"${compiler[@]}" tests/live_resize.c -o "$work/live-resize"
"$work/live-resize"
"${compiler[@]}" tests/liquid.c native/photo.c -O2 -ldl -lm -o "$work/liquid"
"$work/liquid"
