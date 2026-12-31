#!/bin/sh
# Build a relocatable private directory. Nothing is installed system-wide.
set -eu
cd "$(dirname "$0")/.."
test "$(uname -s)" = Linux
root=$PWD
cargo build --manifest-path providers/Cargo.toml --release --locked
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
