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
    provide { std.sys.Host, Platform } {
        if std.os.args().contains("--bulk") { return measure_bulk() }
        return measure_import()
    }
}
ENTRY
(
    cd "$work"
    blood pkg fetch
    blood build --release --opt z -o measure-import
    mkdir mailbox
    export BLOODMAIL_HOME="$PWD/mailbox"
    ./measure-import "$@"
    du -sh mailbox
)
