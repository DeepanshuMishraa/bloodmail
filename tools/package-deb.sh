#!/usr/bin/env bash
set -euo pipefail
umask 022
cd "$(dirname "$0")/.."
test "$(dpkg --print-architecture)" = amd64
source /etc/os-release
case "$ID:$VERSION_ID" in
    debian:13) file=bloodmail_amd64.deb; jpeg=libjpeg62-turbo ;;
    ubuntu:24.04) file=bloodmail_ubuntu24.04_amd64.deb; jpeg=libjpeg-turbo8 ;;
    *) echo 'Build on Debian 13 or Ubuntu 24.04 amd64.' >&2; exit 1 ;;
esac

app="$PWD/dist/Bloodmail"
version=$(tools/release version)
test "$("$app/bloodmail" --version)" = "$version"
desktop-file-validate "$app/bloodmail.desktop"
mkdir -p build/releases
output="$PWD/build/releases/$file"
stage=$(mktemp -d "$PWD/build/.deb.XXXXXXXX")
trap 'rm -rf "$stage"' EXIT
root="$stage/debian/bloodmail"
doc="$root/usr/share/doc/bloodmail"
install -Dm755 "$app/bloodmail" "$root/usr/bin/bloodmail"
install -Dm644 "$app/bloodmail.desktop" "$root/usr/share/applications/bloodmail.desktop"
for size in 16 24 32 48 64 128; do
    install -Dm644 "assets/bloodmail-$size.png" "$root/usr/share/icons/hicolor/${size}x${size}/apps/bloodmail.png"
done
install -Dm644 "$app/bloodmail.png" "$root/usr/share/icons/hicolor/256x256/apps/bloodmail.png"
install -Dm644 packaging/debian/control "$stage/debian/control"
mkdir -p "$doc"
{
    printf 'Bloodmail by Deepanshu Mishra\nhttps://bloodmail.dipxsy.app/terms\n'
    for notice in "$app"/*-LICENSE "$app"/*-OFL.txt assets/senders/LICENSE-lobe; do
        printf '\n%s\n\n' "${notice##*/}"
        cat "$notice"
    done
} > "$doc/copyright"
gzip -n -9 -c changelog.markdown > "$doc/changelog.gz"
clang++ -std=c++17 tools/build-support.cpp -o "$stage/package-support"
"$stage/package-support" --check-size "$root"

cd "$stage"
export LC_ALL=C
maintainer=$(grep '^Maintainer: ' debian/control)
cat > debian/changelog <<EOF
bloodmail ($version) $VERSION_CODENAME; urgency=medium

  * New upstream release.

 -- ${maintainer#Maintainer: }  $(date -R)
EOF
mkdir debian/bloodmail/DEBIAN
dpkg-shlibdeps debian/bloodmail/usr/bin/bloodmail
dpkg-gencontrol -Pdebian/bloodmail -Vbloodmail:jpeg="$jpeg"
(cd "$root" && find usr -type f -print0 | sort -z | xargs -0 md5sum > DEBIAN/md5sums)
dpkg-deb --root-owner-group -Zxz --build "$root" "$file"
mv "$file" "$output"
