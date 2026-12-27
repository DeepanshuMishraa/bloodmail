#!/bin/sh
# Replay Gmail responses against a fresh encrypted library without loading
# the desktop profile, OAuth credentials or a real Gmail access token.
set -eu
cd "$(dirname "$0")/.."
umask 077
work=$(mktemp -d "${TMPDIR:-/tmp}/bloodmail-import.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
trap 'exit 1' HUP INT TERM
cp -R package.blood package.lock assets native src "$work/"
# Only main may provide host services. Swap the entry point exclusively
# in the temporary package, keeping the desktop entry in the checkout.
sed '/^pub fn main()/,/^}/d' src/main.blood > "$work/src/main.blood"
cp tools/measure_import.blood tools/measure_bulk.blood "$work/src/"
cat >> "$work/src/main.blood" <<'ENTRY'
pub fn main() -> u8 {
    provide { std.sys.Host, Platform, Network, Replay } {
        let wire = std.os.args().contains("--wire")
        if wire || std.os.args().contains("--bulk") { return measure_bulk(wire) }
        return measure_import()
    }
}
ENTRY
# Compile the timer only into the isolated benchmark.
cat >> "$work/native/network.c" <<'TIMER'

void bm_replay_wait(int32_t ms) { usleep((useconds_t)ms * 1000); }
TIMER
if [ "${1:-}" = --wire ]; then
    node tests/imap_replay.mjs "$work"
    exit
fi
(
    cd "$work"
    blood pkg fetch
    blood build --release --opt z -o measure-import
    mkdir mailbox
    export BLOODMAIL_HOME="$PWD/mailbox"
    ./measure-import "$@"
    du -sh mailbox
)
