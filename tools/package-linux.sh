#!/bin/sh
# Build a relocatable private directory. Nothing is installed system-wide.
set -eu
cd "$(dirname "$0")/.."
test "$(uname -s)" = Linux
case "$*" in
    ""|--portable) ;;
    *) echo 'Usage: tools/package-linux.sh [--portable]' >&2; exit 1 ;;
esac
root=$PWD
mkdir -p build dist
# Keep staged sources out of Blood's scan of the working checkout.
stage=$(mktemp -d "$PWD/build/.Bloodmail.XXXXXXXX")
trap 'rm -rf "$stage"' EXIT
work="$stage/source"
clang++ -std=c++17 tools/build-support.cpp -o "$stage/package-support"
"$stage/package-support" --stage "$work"
tools/compact-http.sh "$work"
tools/compact-fonts.sh "$work"
tools/compact-icons.sh "$work"
if [ "${1:-}" = --portable ]; then
    for lib in sodium mbedcrypto; do
        archive=$("${BLOOD_CC:-clang}" -print-file-name="lib$lib.a")
        test -f "$archive" || { echo "Missing static library: lib$lib.a" >&2; exit 1; }
        cp "$archive" "$work/vendor/"
    done
    {
        printf '\nAdditional libraries linked into Bloodmail\n\n'
        cat /usr/share/doc/libsodium-dev/copyright /usr/share/common-licenses/CC0-1.0 \
            /usr/share/doc/libmbedtls-dev/copyright /usr/share/common-licenses/Apache-2.0
    } >> "$work/vendor/curl-LICENSE"
fi
app="$work/Bloodmail"
mkdir -p "$app"
(
    cd "$work"
    blood pkg fetch
    mode=${BLOODMAIL_PGO:-auto}
    case "$mode" in
        auto|off|required) ;;
        *) echo "Use auto, off or required for BLOODMAIL_PGO." >&2; exit 1 ;;
    esac
    if [ "$mode" != off ] && sh "$root/tools/profile-linux.sh" "$app/bloodmail"; then
        echo "Optimized the release using a private offline replay."
    else
        if [ "$mode" = required ]; then
            echo "Profile optimization failed. Check compiler-rt, llvm-profdata and the private display tools." >&2
            exit 1
        fi
        echo "Using the standard size-optimized release."
        blood build --release --strip-blame --opt z --lto full -o "$app/bloodmail"
    fi
    strip "$app/bloodmail"
    if [ "${1:-}" = --portable ]; then
        LC_ALL=C readelf -d "$app/bloodmail" > "$stage/dynamic"
        if grep -E 'NEEDED.*lib(sodium|mbedcrypto|mbedtls|mbedx509)\.so' "$stage/dynamic"; then
            echo 'Portable releases cannot depend on system libsodium or mbedTLS.' >&2
            exit 1
        fi
    fi
    cp vendor/*-LICENSE assets/fonts/*-OFL.txt assets/bloodmail.png "$app/"
)
cp packaging/bloodmail.desktop "$app/"
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' |
    "$app/bloodmail" --mcp --demo | grep -q '"mail_search"'
"$stage/package-support" --check-size "$app"
if [ -e dist/Bloodmail ]; then
    test -f dist/Bloodmail/bloodmail
    mv dist/Bloodmail "$work/previous"
fi
mv "$app" dist/Bloodmail
wc -c dist/Bloodmail/bloodmail
du -sh dist/Bloodmail
