#!/bin/sh
# Apple Silicon local build. This script never uploads or notarizes anything.
set -eu
cd "$(dirname "$0")/.."
. ./tools/mac-toolchain.sh
prepare_macos check
cargo build --manifest-path providers/Cargo.toml --release --locked
command -v codesign >/dev/null
. ./tools/mac-signing.sh
test "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' packaging/Info.plist)" = "$bloodmail_id"
select_bloodmail_identity "${1:-check}"
mkdir -p build dist
stage=$(mktemp -d "$PWD/build/.Bloodmail.XXXXXXXX")
trap 'rm -rf "$stage"' EXIT
xcrun clang++ -std=c++17 tools/build-support.cpp -o "$stage/package-support"
"$stage/package-support" --stage "$stage/source"
tools/compact-icons.sh "$stage/source"
app="$stage/Bloodmail.app"
contents="$app/Contents"
execfile="$contents/MacOS/bloodmail"
mkdir -p "$contents/MacOS" "$contents/Resources" "$contents/Frameworks"
cp packaging/Info.plist "$contents/Info.plist"
cp assets/Bloodmail.icns "$contents/Resources/"
"$stage/package-support" --notifications "$contents/Resources"
plutil -lint "$contents/Info.plist"
(
    cd "$stage/source"
    # Verify the locked dependency in the workspace that actually compiles it.
    blood pkg fetch
    blood build --release --strip-blame --opt z -o "$execfile"
)
# Copy only the non-system dependency and resolve it relative to the bundle.
sodium=$(otool -L "$execfile" | awk '/libsodium.*dylib/ { print $1; exit }')
if [ -n "$sodium" ]; then
    lib="$contents/Frameworks/libsodium.dylib"
    source_lib=$sodium
    case "$source_lib" in
        @*) source_lib="/opt/homebrew/opt/libsodium/lib/$(basename "$sodium")" ;;
    esac
    cp -L "$source_lib" "$lib"
    chmod u+w "$lib"
    install_name_tool -id @rpath/libsodium.dylib "$lib"
    install_name_tool -change "$sodium" @executable_path/../Frameworks/libsodium.dylib "$execfile"
    sign_bloodmail "$bloodmail_id.sodium" "$lib"
    license=/opt/homebrew/opt/libsodium/LICENSE
    if [ -f "$license" ]; then cp "$license" "$contents/Resources/libsodium-LICENSE"; fi
fi
# Keep the optional framework out of the main process. SDKs before macOS
# 26 can still build and run the complete local rules path.
if [ "$(xcrun --sdk macosx --show-sdk-version | cut -d. -f1)" -ge 26 ] && xcrun --find swiftc >/dev/null 2>&1; then
    mkdir -p "$contents/Helpers"
    helper="$contents/Helpers/BloodmailIntelligence"
    if xcrun --sdk macosx swiftc -Osize -parse-as-library -target arm64-apple-macosx26.0 \
        native/apple_intelligence.swift -o "$helper"; then
        sign_bloodmail "$bloodmail_id.intelligence" "$helper"
    else
        rm -f "$helper"
        echo "Apple Intelligence bridge unavailable. Bloodmail will use local rules." >&2
    fi
fi
strip -x "$execfile"
sign_bloodmail "$bloodmail_id" "$app"
verify_bloodmail "$app"
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' |
    "$execfile" --mcp --demo | grep -q '"mail_search"'
"$stage/package-support" --check-size "$app"
# Replace only the bundle previously created by this packaging command.
if [ -e dist/Bloodmail.app ]; then
    test -f dist/Bloodmail.app/Contents/MacOS/bloodmail
    mv dist/Bloodmail.app "$stage/previous.app"
fi
mv "$app" dist/Bloodmail.app
wc -c dist/Bloodmail.app/Contents/MacOS/bloodmail
du -sh dist/Bloodmail.app
