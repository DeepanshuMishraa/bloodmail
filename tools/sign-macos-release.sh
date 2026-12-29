#!/bin/bash
# CI only. Sign the finished bundle in a disposable keychain. No changes
# to the user's keychain, trust settings or local development identity.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
app="$PWD/dist/Bloodmail.app"
cert="$PWD/assets/macos-release.cer"
: "${BLOODMAIL_MACOS_SIGNING_IDENTITY:?Missing the repository macOS signing identity}"
identity=$BLOODMAIL_MACOS_SIGNING_IDENTITY
unset BLOODMAIL_MACOS_SIGNING_IDENTITY
work=$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/bloodmail-identity.XXXXXXXX")
chain="$work/signing.keychain-db"
clean() {
    security delete-keychain "$chain" >/dev/null 2>&1 || true
    rm -rf "$work"
}
trap clean EXIT
trap 'exit 1' HUP INT TERM
printf '%s\n' "$identity" > "$work/identity.pem"
unset identity
openssl x509 -in "$work/identity.pem" -outform DER -out "$work/signer.cer"
cmp -s "$cert" "$work/signer.cer" || { echo "Incorrect macOS signing identity" >&2; exit 1; }
openssl x509 -in "$work/identity.pem" -noout -checkend 0 >/dev/null
# codesign's -s takes the Keychain identity by its 40-character label.
signer=$(openssl x509 -inform DER -in "$cert" -noout -fingerprint -sha1 | cut -d= -f2 | tr -d ':')
[[ $signer =~ ^[[:xdigit:]]{40}$ ]] || exit 1
password=$(openssl rand -hex 32)
security create-keychain -p "$password" "$chain"
security set-keychain-settings -lut 900 "$chain"
security unlock-keychain -p "$password" "$chain"
security import "$work/identity.pem" -k "$chain" -f pemseq -x -T /usr/bin/codesign >/dev/null
rm -f "$work/identity.pem"
security set-key-partition-list -S apple-tool:,apple:,codesign: -s -k "$password" "$chain" >/dev/null
unset password

sign_component() {
    codesign --force --keychain "$chain" --timestamp=none --sign "$signer" --identifier "$1" "$2"
    codesign --verify --strict "-R=identifier \"$1\" and certificate leaf = H\"$signer\"" "$2"
}

id=com.bloodmail.desktop
lib="$app/Contents/Frameworks/libsodium.dylib"
helper="$app/Contents/Helpers/BloodmailIntelligence"
if [[ -f $lib ]]; then sign_component "$id.sodium" "$lib"; fi
if [[ -f $helper ]]; then sign_component "$id.intelligence" "$helper"; fi
sign_component "$id" "$app"
codesign --verify --deep --strict "$app"
echo "Verified the Bloodmail release identity and nested signatures."
