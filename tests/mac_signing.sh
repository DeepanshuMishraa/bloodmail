#!/bin/sh
# Exercise key selection, certificate properties and cleanup without modifying
# a real keychain or signing the developer's app.
set -eu
cd "$(dirname "$0")/.."
. ./tools/mac-signing.sh
root=$(mktemp -d "${TMPDIR:-/tmp}/bloodmail-test-signing.XXXXXXXX")
trap 'rm -rf "$root"' EXIT
TMPDIR=$root
export TMPDIR
unset BLOODMAIL_SIGN_IDENTITY
fp=8518F521F2B708E925488ACD87F9C2BF1F3BC362
security() {
    case "$1" in
        find-identity)
            echo "    1) $fp \"Bloodmail Local Development 2\""
            echo "    2) $fp \"$local_signer\" (CSSMERR_TP_CERT_EXPIRED)"
            if [ -e "$root/created" ]; then
                echo "    3) $fp \"$local_signer\" (CSSMERR_TP_NOT_TRUSTED)"
                echo "    1) $fp \"$local_signer\""
            fi
            if [ -e "$root/duplicate" ]; then echo "    4) F${fp#?} \"$local_signer\""; fi ;;
        import)
            test ! -f "$root/created"
            test "$3 $4 $5 $6 $7" = "-f pemseq -x -T /usr/bin/codesign"
            openssl x509 -in "$2" -noout -subject | grep -q "$local_signer"
            openssl x509 -in "$2" -noout -text | grep -q 'Code Signing'
            openssl x509 -in "$2" -noout -text | grep -q 'CA:FALSE'
            openssl x509 -in "$2" -noout -pubkey >"$root/from-cert"
            openssl pkey -in "$2" -pubout >"$root/from-key"
            cmp "$root/from-cert" "$root/from-key"
            touch "$root/created" ;;
        *) exit 1 ;;
    esac
}
codesign() { printf '%s\n' "$*" >>"$root/sign"; }
select_bloodmail_identity check 2>/dev/null
test "$signing_identity" = '-'
select_bloodmail_identity setup
test "$signing_identity" = "$fp"
test -z "$(find "$root" -name '*.pem')"
select_bloodmail_identity setup
select_bloodmail_identity check
test "$signing_identity" = "$fp"
sign_bloodmail "$bloodmail_id" Bloodmail.app
verify_bloodmail Bloodmail.app
grep -q -- "--sign $fp --identifier com.bloodmail.desktop " "$root/sign"
grep -q -- "certificate leaf = H\"$fp\"" "$root/sign"
touch "$root/duplicate"
if (select_bloodmail_identity check) 2>/dev/null; then exit 1; fi
BLOODMAIL_SIGN_IDENTITY="Apple Development: Test"
select_bloodmail_identity setup
test "$signing_identity" = "$BLOODMAIL_SIGN_IDENTITY" && test -z "$local_fingerprint"
echo "Local signing selection and certificate checks passed."
