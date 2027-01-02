#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
zip=$(realpath build/releases/Bloodmail-linux-x86_64.zip)
docker run --rm -i --mount "type=bind,src=$zip,dst=/release.zip,readonly" archlinux:latest bash -seu <<'ARCH'
pacman -Syu --noconfirm --needed unzip libx11 libxrender libxext libxrandr libxi libxft fontconfig harfbuzz \
    libnghttp2 zlib openssl-3 xorg-server-xvfb xorg-xauth xdotool ttf-dejavu
test ! -e /usr/lib/libsodium.so.23
test ! -e /usr/lib/libmbedcrypto.so.7
install -o nobody -m 400 /release.zip /tmp/app.zip
runuser -u nobody -- bash -seu <<'USER'
umask 077
export HOME=$(mktemp -d)
export BLOODMAIL_HOME="$HOME/Private profile"
mkdir "$BLOODMAIL_HOME" "$HOME/My apps"
cd "$HOME/My apps"
unzip -q /tmp/app.zip
./Bloodmail/bloodmail --version
timeout 20 xvfb-run -a bash -eu -c '
    ./Bloodmail/bloodmail --demo &
    pid=$!
    win=$(xdotool search --onlyvisible --sync --name "^Bloodmail$" | head -1)
    test "$(readlink "/proc/$pid/exe")" = "$PWD/Bloodmail/bloodmail"
    xdotool windowfocus "$win" key ctrl+q
    wait "$pid"
'
echo 'Passed: portable ZIP on Arch Linux'
USER
ARCH
