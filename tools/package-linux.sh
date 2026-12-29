#!/bin/sh
# Build a relocatable private directory. Nothing is installed system-wide.
set -eu
cd "$(dirname "$0")/.."
test "$(uname -s)" = Linux
mkdir -p build dist
# Keep staged sources out of Blood's scan of the working checkout.
work=$(mktemp -d "$PWD/build/.Bloodmail.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
python3 tools/stage_build.py "$work"
tools/compact-http.sh "$work"
tools/compact-fonts.sh "$work"
tools/compact-icons.sh "$work"
app="$work/Bloodmail"
mkdir -p "$app"
(
    cd "$work"
    blood pkg fetch
    blood build --release --strip-blame --opt z --lto full -o "$app/bloodmail"
    strip "$app/bloodmail"
    cp vendor/*-LICENSE assets/fonts/*-OFL.txt assets/bloodmail.png "$app/"
)
cp packaging/bloodmail.desktop "$app/"
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' |
    "$app/bloodmail" --mcp --demo | grep -q '"mail_search"'
python3 tools/stage_build.py --check-size "$app"
if [ -e dist/Bloodmail ]; then
    test -f dist/Bloodmail/bloodmail
    mv dist/Bloodmail "$work/previous"
fi
mv "$app" dist/Bloodmail
wc -c dist/Bloodmail/bloodmail
du -sh dist/Bloodmail
