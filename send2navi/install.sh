#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ "$(id -u)" = 0 ]; then
    echo "Ohne sudo starten / Run as a regular user" >&2
    exit 1
fi
sh build-deb.sh
version=$(/usr/bin/python3 -B start.py --version)
sudo apt install --no-install-recommends "./dist/send2navi_${version}_all.deb"
exec /usr/bin/send2navi
