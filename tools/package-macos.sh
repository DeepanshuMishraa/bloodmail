#!/bin/sh
# Build the app from a checkout on Apple Silicon. An ad hoc signature is
# sufficient for local use. This script never uploads or notarizes anything.
set -eu
cd "$(dirname "$0")/.."
if [ "$(uname -s)" != Darwin ] || [ "$(uname -m)" != arm64 ]; then
    echo "Build this bundle on a Mac with Apple Silicon." >&2
    exit 1
fi
command -v blood >/dev/null
command -v codesign >/dev/null
if [ ! -f /opt/homebrew/include/sodium.h ]; then
    echo "Install libsodium with brew install libsodium." >&2
    exit 1
fi
mkdir -p build dist
stage=$(mktemp -d "$PWD/build/Bloodmail.XXXXXXXX")
trap 'rm -rf "$stage"' EXIT
app="$stage/Bloodmail.app"
contents="$app/Contents"
execfile="$contents/MacOS/bloodmail"
mkdir -p "$contents/MacOS" "$contents/Resources" "$contents/Frameworks"
cp packaging/Info.plist "$contents/Info.plist"
cp assets/Bloodmail.icns "$contents/Resources/"
plutil -lint "$contents/Info.plist"
blood build --release --opt z -o "$execfile"
# Copy only the non-system dependency and resolve it relative to the bundle.
sodium=$(otool -L "$execfile" | awk '/libsodium.*dylib/ { print $1; exit }')
if [ -n "$sodium" ]; then
    lib="$contents/Frameworks/libsodium.dylib"
    cp -L "$sodium" "$lib"
    chmod u+w "$lib"
    install_name_tool -id @rpath/libsodium.dylib "$lib"
    install_name_tool -change "$sodium" @executable_path/../Frameworks/libsodium.dylib "$execfile"
    codesign --force --sign - "$lib"
    license=/opt/homebrew/opt/libsodium/LICENSE
    if [ -f "$license" ]; then cp "$license" "$contents/Resources/libsodium-LICENSE"; fi
fi
strip -x "$execfile"
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' |
    "$execfile" --mcp --demo | grep -q '"mail_search"'
# Replace only the bundle previously created by this packaging command.
if [ -e dist/Bloodmail.app ]; then
    test -f dist/Bloodmail.app/Contents/MacOS/bloodmail
    mv dist/Bloodmail.app "$stage/previous.app"
fi
mv "$app" dist/Bloodmail.app
wc -c dist/Bloodmail.app/Contents/MacOS/bloodmail
du -sh dist/Bloodmail.app
