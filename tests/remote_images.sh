#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
"${CXX:-clang++}" -std=c++17 tools/build-support.cpp -o "$work/support"
"$work/support" --stage "$work/app"
mkdir "$work/app/tests" "$work/home"
cp tests/remote_image_transport.blood.in "$work/app/tests/remote_image_transport.blood"
cp tests/remote_image_transport.c "$work/app/native/https.c"
export BM_IMAGE_LOG="$work/requests" BLOODMAIL_HOME="$work/home" BLOOD_NO_VERDICT_CACHE=1
cd "$work/app"
blood pkg fetch
xvfb-run -a blood test "$@"
diff -u - "$BM_IMAGE_LOG" <<'EXPECTED'
https://images.test/cover.jpg?token=abc&v=3
https://images.test/cover.jpg?token=abc&v=3
https://images.test/cover.jpg?token=abc&v=3
https://images.test/wf/open?upn=abc
https://images.test/cover.jpg?token=abc&v=3
https://images.test/invisible
https://images.test/pixel.gif?uid=123
EXPECTED
