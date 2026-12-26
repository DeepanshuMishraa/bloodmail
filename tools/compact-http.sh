#!/bin/sh
# Prepare an isolated source copy for the Linux package or the HTTPS replay.
# libcurl ships inside the app. Security updates to the OS TLS, CA, HTTP/2
# and zlib packages continue to apply without replacing the executable.
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
target=${1:?Pass a disposable Bloodmail source tree}
test -f "$target/package.blood"
test "$(cd "$target" && pwd -P)" != "$(cd "$root" && pwd -P)"
version=8.24.0
sha=fc2186817a3966cc99567da5d7284bcd5ed0538d654a634f666ebeeeebe4b174
base="$root/build/curl-$version-$(uname -m)"
archive="$base.tar.xz"
# The pinned archive was verified against Daniel Stenberg's release signature
# 27EDEAF22F3ABCEB50DB9A125CC908FDB71E12C2. Verify again when upgrading.
mkdir -p "$root/build" "$target/vendor"
if [ ! -f "$archive" ]; then
    curl -fsSL --proto '=https' "https://curl.se/download/curl-$version.tar.xz" -o "$archive.tmp.$$"
    mv "$archive.tmp.$$" "$archive"
fi
printf '%s  %s\n' "$sha" "$archive" | sha256sum --check --status
test -r /etc/ssl/certs/ca-certificates.crt
pkg-config --exists mbedtls libnghttp2 zlib
if [ ! -f "$base/libcurl.a" ] || [ "$root/tools/compact-http.sh" -nt "$base/libcurl.a" ]; then
    work=$(mktemp -d "$root/build/curl-build.XXXXXXXX")
    trap 'rm -rf "$work"' EXIT
    tar -xf "$archive" --strip-components=1 -C "$work"
    (
        cd "$work"
        export CC=clang CFLAGS="-Oz -ffunction-sections -fdata-sections"
        ./configure --enable-static --disable-shared --with-pic --with-mbedtls --with-nghttp2 \
    --with-zlib --without-brotli --without-zstd --without-libpsl --without-libidn2 \
    --without-libssh2 --disable-ftp --disable-file --disable-ipfs --disable-ldap \
    --disable-ldaps --disable-rtsp --disable-dict --disable-telnet --disable-tftp \
    --disable-pop3 --disable-imap --disable-smtp --disable-gopher --disable-mqtt \
    --disable-manual --disable-docs --disable-verbose --disable-cookies --disable-doh \
    --disable-unix-sockets --disable-aws --disable-httpsig --disable-digest-auth \
    --disable-kerberos-auth --disable-negotiate-auth --disable-mime --disable-form-api \
    --disable-alt-svc --disable-hsts --disable-websockets --disable-progress-meter \
    --without-nghttp3 --without-ngtcp2 --with-ca-bundle=/etc/ssl/certs/ca-certificates.crt \
    --without-ca-path > configure.log 2>&1 || { tail -25 configure.log >&2; exit 1; }
        make -s -j "${JOBS:-6}" -C lib > make.log 2>&1 || { tail -25 make.log >&2; exit 1; }
    )
    mkdir -p "$base"
    cp "$work/COPYING" "$base/curl-LICENSE"
    cp "$work/lib/.libs/libcurl.a" "$base/libcurl.a.$$"
    mv "$base/libcurl.a.$$" "$base/libcurl.a"
fi
cp "$base/libcurl.a" "$target/vendor/libbloodmail_http.a"
cp "$base/curl-LICENSE" "$target/vendor/curl-LICENSE"
python3 - "$target/package.blood" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
begin = s.index("        linux: Link")
end = s.index("        macos: Link", begin)
linux = s[begin:end]
linux = linux.replace('c_flags: [', 'c_flags: ["-DBM_LINKED_CURL", ')
linux = linux.replace('libs: [', 'libs: ["bloodmail_http", "mbedtls", "mbedx509", "mbedcrypto", "nghttp2", "z", ')
linux = linux.replace('ld_flags: [', 'ld_flags: ["-Lvendor", ')
p.write_text(s[:begin] + linux + s[end:])
PY
