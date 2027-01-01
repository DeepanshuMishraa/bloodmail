#!/usr/bin/env bash
set -euo pipefail
app=${1:?path to the Bloodmail executable}
home=$(mktemp -d)
trap 'rm -rf "$home"' EXIT
unset WAYLAND_DISPLAY AT_SPI_BUS_ADDRESS XDG_DATA_HOME XDG_CACHE_HOME
export HOME="$home" XDG_RUNTIME_DIR="$home" XDG_CONFIG_HOME="$home" BLOODMAIL_HOME="$home/mail"
export LC_ALL=C.UTF-8 XMODIFIERS=@im=fcitx
mkdir "$home/fcitx5"
cat > "$home/fcitx5/profile" <<'PROFILE'
[Groups/0]
Name=Default
Default Layout=us
DefaultIM=pinyin

[Groups/0/Items/0]
Name=keyboard-us

[Groups/0/Items/1]
Name=pinyin

[GroupOrder]
0=Default
PROFILE

timeout 30 xvfb-run -a -s '-noreset -screen 0 1280x800x24' dbus-run-session -- bash -eu -s -- "$app" <<'TEST'
fcitx5 -D 2>"$HOME/fcitx5.log" &
im=$!
stop_im() {
    fcitx5-remote -e || true
    wait "$im" || true
    im=
}
cleanup() {
    if [[ -n ${pid:-} ]]; then
        kill "$pid" 2>/dev/null || true
        wait "$pid" || true
    fi
    if [[ -n $im ]]; then stop_im; fi
}
trap cleanup EXIT
until xprop -root XIM_SERVERS | grep -q '@server=fcitx'; do
    kill -0 "$im"
    sleep 0.05
done
"$1" --demo &
pid=$!
window=$(xdotool search --sync --onlyvisible --pid "$pid" | head -1)
xdotool windowfocus --sync "$window"
until [[ $(fcitx5-remote -n) == keyboard-us ]]; do
    kill -0 "$pid"
    sleep 0.05
done
check_subject() {
    xdotool key --delay 60 ctrl+a ctrl+c
    for i in {1..100}; do
        kill -0 "$pid"
        actual=$(xclip -selection clipboard -o 2>/dev/null || true)
        if [[ $actual == "$1" ]]; then return; fi
        sleep 0.05
    done
    echo "Expected '$1' in the subject, got '$actual'" >&2
    exit 1
}
xdotool key --delay 60 ctrl+n Tab a b c Left BackSpace End
check_subject ac
xdotool key End
xdotool key --delay 60 ctrl+space n i h a o space x i Escape ctrl+space
check_subject ac你好
stop_im
xdotool key End d
check_subject ac你好d
echo "Passed: fcitx5 typing, editing, composition, cancellation and fallback"
TEST
