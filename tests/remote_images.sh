#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
"${CXX:-clang++}" -std=c++17 tools/build-support.cpp -o "$work/support"
"$work/support" --stage "$work/app"
mkdir -m 700 "$work/app/tests" "$work/home"
cp tests/remote_image_transport.blood.in "$work/app/tests/remote_image_transport.blood"
cp tests/remote_image_transport.c "$work/app/native/https.c"
export BM_IMAGE_LOG="$work/requests" BM_PHOTO_LOG="$work/photos" BLOODMAIL_HOME="$work/home" BLOOD_NO_VERDICT_CACHE=1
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
diff -u - "$BM_PHOTO_LOG" <<'EXPECTED'
https://gravatar.com/avatar/e0d016582c004a99024d9fc9b5f2a606bf1f4fae2123a020e6dba4fec23aa7fa?s=64&d=404&r=g
https://a.favicon.im/examplestudio.org?larger=true&throw-error-on-404=true
https://img.logo.dev/examplestudio.org?token=pk_fixture_only&size=64&format=jpg&fallback=404
EXPECTED
