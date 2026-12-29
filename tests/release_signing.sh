#!/bin/bash
# Exercise the CI signing script with a disposable identity and recordings of
# the Keychain and codesign calls. The real verifier runs on the macOS runner.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
export RUNNER_TEMP="$root/temp" TRACE="$root/trace"
mkdir -p "$RUNNER_TEMP" "$root/bin" "$root/tools" "$root/assets" \
    "$root/dist/Bloodmail.app/Contents/Frameworks" "$root/dist/Bloodmail.app/Contents/Helpers"
touch "$root/dist/Bloodmail.app/Contents/Frameworks/libsodium.dylib" \
      "$root/dist/Bloodmail.app/Contents/Helpers/BloodmailIntelligence"
cp tools/sign-macos-release.sh "$root/tools/"
cp assets/macos-release.cer "$root/assets/"
cd "$root"
openssl x509 -in assets/macos-release.cer -inform DER -noout -checkend 0 >/dev/null
openssl x509 -in assets/macos-release.cer -inform DER -noout -text | grep 'Code Signing' >/dev/null
openssl x509 -in assets/macos-release.cer -inform DER -noout -text | grep 'CA:FALSE' >/dev/null
openssl req -x509 -nodes -days 1 -newkey rsa:2048 -subj '/CN=Disposable signing test' \
    -keyout key.pem -out new.pem 2>/dev/null
export BLOODMAIL_MACOS_SIGNING_IDENTITY
BLOODMAIL_MACOS_SIGNING_IDENTITY=$(cat new.pem key.pem)
cat >bin/security <<'SH'
#!/bin/bash
set -eu
test -z "${BLOODMAIL_MACOS_SIGNING_IDENTITY:-}"
case "$1" in
    import)
        test "$3" = -k
        openssl x509 -in "$2" -noout -pubkey >"$TRACE.cert"
        openssl pkey -in "$2" -pubout >"$TRACE.key"
        cmp "$TRACE.cert" "$TRACE.key"
        test "$5 $6 $7 $8 $9" = "-f pemseq -x -T /usr/bin/codesign"
        ;;
    create-keychain|set-keychain-settings|unlock-keychain|set-key-partition-list|delete-keychain)
        [[ ${!#} == "$RUNNER_TEMP"/bloodmail-identity.*/signing.keychain-db ]] ;;
    *) exit 2 ;;
esac
printf '%s\n' "$1" >>"$TRACE"
SH
cat >bin/codesign <<'SH'
#!/bin/bash
set -eu
test -z "${BLOODMAIL_MACOS_SIGNING_IDENTITY:-}"
test -z "$(find "$RUNNER_TEMP" -name '*.pem')"
printf '%s\n' "$*" >>"$TRACE"
if [[ $1 == --force ]]; then
    [[ $2 == --keychain && $3 == "$RUNNER_TEMP"/bloodmail-identity.*/signing.keychain-db ]]
    [[ $6 == "$EXPECTED" && $7 == --identifier && $8 == com.bloodmail.desktop* ]]
fi
if [[ -n ${SIMULATE_FAILURE:-} ]]; then exit 6; fi
SH
chmod +x bin/security bin/codesign
export PATH="$root/bin:$PATH"
# A different certificate must fail before importing a private key.
if bash tools/sign-macos-release.sh >/dev/null 2>&1; then exit 1; fi
if test -e "$TRACE" && grep -q '^import' "$TRACE"; then exit 1; fi
test -z "$(ls -A "$RUNNER_TEMP")"
openssl x509 -in new.pem -outform DER -out assets/macos-release.cer
export EXPECTED
EXPECTED=$(openssl x509 -in new.pem -noout -fingerprint -sha1 | cut -d= -f2 | tr -d :)
bash tools/sign-macos-release.sh
test "$(grep -c '^--force' "$TRACE")" -eq 3
grep -q -- '--verify --deep --strict' "$TRACE"
test "$(tail -1 "$TRACE")" = delete-keychain
test -z "$(ls -A "$RUNNER_TEMP")"
if SIMULATE_FAILURE=1 bash tools/sign-macos-release.sh >/dev/null 2>&1; then exit 1; fi
test "$(tail -1 "$TRACE")" = delete-keychain
test -z "$(ls -A "$RUNNER_TEMP")"
echo 'Release identity, component ordering and cleanup tests passed.'
