#!/usr/bin/env bash
set -euo pipefail
deb=${1:?path to the package}
version=${2:?expected version}
test -f /.dockerenv
test ! -e /usr/bin/bloodmail
test "$(dpkg-deb -f "$deb" Package)" = bloodmail
test "$(dpkg-deb -f "$deb" Architecture)" = amd64
test "$(dpkg-deb -f "$deb" Version)" = "$version"
apt-get -o Acquire::Retries=3 update -qq
apt-get install -y --no-install-recommends "$deb"
test "$(command -v bloodmail)" = /usr/bin/bloodmail
test "$(LD_BIND_NOW=1 bloodmail --version)" = "$version"
desktop=/usr/share/applications/bloodmail.desktop
icon=/usr/share/icons/hicolor/256x256/apps/bloodmail.png
cmp packaging/bloodmail.desktop "$desktop"
grep -Fxq 'Exec=bloodmail %u' "$desktop"
grep -Fxq 'MimeType=x-scheme-handler/mailto;' "$desktop"
grep -Fxq 'Actions=new-message;' "$desktop"
grep -Fxq '[Desktop Action new-message]' "$desktop"
grep -Fxq 'Exec=bloodmail mailto:' "$desktop"
grep -Fxq 'Icon=bloodmail' "$desktop"
cmp assets/bloodmail.png "$icon"
for size in 16 24 32 48 64 128; do
    cmp "assets/bloodmail-$size.png" "/usr/share/icons/hicolor/${size}x${size}/apps/bloodmail.png"
done
test -s /usr/share/doc/bloodmail/copyright
for tool in secret-tool xdg-open zenity gdbus; do command -v "$tool"; done

apt-get install -y --no-install-recommends xvfb xauth xdotool
home=$(mktemp -d)
chown nobody "$home"
runuser -u nobody -- env HOME="$home" BLOODMAIL_HOME="$home/profile" \
    timeout 20 xvfb-run -a bash -e <<'DEMO'
bloodmail --demo &
pid=$!
win=$(xdotool search --sync --onlyvisible --class '^Bloodmail$')
xdotool windowfocus "$win" key ctrl+q
wait "$pid"
DEMO
apt-get purge -y bloodmail
for file in /usr/bin/bloodmail "$desktop" "$icon"; do test ! -e "$file"; done
