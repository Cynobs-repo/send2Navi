#!/bin/sh
set -eu
cd "$(dirname "$0")"
version=$(/usr/bin/python3 -B start.py --version)
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
base=$root/usr/share/send2navi
mkdir -p "$root/DEBIAN" "$base/send2navi/locales" "$root/usr/bin" "$root/usr/share/doc/send2navi" dist
cat >"$root/DEBIAN/control" <<CONTROL
Package: send2navi
Version: $version
Section: utils
Priority: optional
Architecture: all
Maintainer: ${SEND2NAVI_MAINTAINER:-Simon <send2navi@users.invalid>}
Depends: python3 (>= 3.10), python3-tk, tkdnd, python3-dbus, python3-gi, gir1.2-glib-2.0, bluez
Description: Bluetooth file, GPX route and destination transfer for Garmin devices
 Desktop application and command line client sharing a per-user service.
CONTROL
install -m644 start.py "$base/"
install -m644 send2navi/*.py "$base/send2navi/"
install -m644 send2navi/locales/*.json "$base/send2navi/locales/"
install -Dm644 send2navi/assets/send2navi.png "$base/send2navi/assets/send2navi.png"
install -Dm644 packaging/icons/send2navi.svg "$root/usr/share/icons/hicolor/scalable/apps/send2navi.svg"
for n in 16 24 32 48 64 128 256; do
    install -Dm644 "packaging/icons/send2navi-$n.png" "$root/usr/share/icons/hicolor/${n}x${n}/apps/send2navi.png"
done
install -Dm644 packaging/send2navi.desktop "$root/usr/share/applications/send2navi.desktop"
install -m644 LICENSE "$root/usr/share/doc/send2navi/copyright"
install -m644 README.md README.de.md "$root/usr/share/doc/send2navi/"
install -Dm644 packaging/icons/send2navi-128.png "$root/usr/share/doc/send2navi/packaging/icons/send2navi-128.png"
cat >"$root/usr/bin/send2navi" <<'LAUNCH'
#!/bin/sh
exec /usr/bin/python3 -EsB /usr/share/send2navi/start.py "$@"
LAUNCH
chmod 755 "$root/usr/bin/send2navi"
find "$root" -type d -exec chmod 755 {} +
dpkg-deb --root-owner-group -Zxz --build "$root" "dist/send2navi_${version}_all.deb"
