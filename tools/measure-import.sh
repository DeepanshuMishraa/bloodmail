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
# Blood grants std.sys.Host only to a literal main or test. Keep the
# desktop functions in scope while replacing just the entry in this copy.
sed '/^pub fn main()/,/^}/d' src/main.blood > "$work/src/main.blood"
cp tools/measure_import.blood "$work/src/"
(
    cd "$work"
    blood pkg fetch
    blood build --release --opt z -o measure-import
    mkdir mailbox
    export BLOODMAIL_HOME="$PWD/mailbox"
    ./measure-import
    du -sh mailbox
)
