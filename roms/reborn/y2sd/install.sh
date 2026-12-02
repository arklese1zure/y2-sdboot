#!/bin/bash
# Install the music sync service on a running Y2 Reborn over SSH (needs the y2-sdboot boot image,
# which starts /data/y2sd/init.d/* at boot).
#   roms/reborn/y2sd/install.sh <ssh destination> <syncthing-linux-arm-vX.Y.Z.tar.gz>
# Download the tarball from https://github.com/syncthing/syncthing/releases and check it against
# the release's sha256sum.txt.asc first. Afterwards pair it with your computer: see README.md here.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
DST=${1:?usage: $0 user@host syncthing-linux-arm-*.tar.gz}; TGZ=${2:?usage: $0 user@host syncthing-linux-arm-*.tar.gz}
case $(basename "$TGZ") in syncthing-linux-arm-v*.tar.gz) ;; *) echo "expected syncthing-linux-arm-v*.tar.gz (32-bit ARM)"; exit 1;; esac
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
tar -xzf "$TGZ" -C "$T" --wildcards '*/syncthing' --strip-components=1
ssh "$DST" 'mkdir -p /data/y2sd/init.d /data/y2sd/sync/home && chmod 700 /data/y2sd /data/y2sd/sync/home'
scp -q "$HERE/init.d/S95y2-sync" "$DST:/data/y2sd/init.d/"
scp -q "$HERE/sync/y2-sync.sh" "$T/syncthing" "$DST:/data/y2sd/sync/"
ssh "$DST" '[ -f /data/y2sd/sync/y2-sync.conf ] && exit 0; cat > /data/y2sd/sync/y2-sync.conf' < "$HERE/sync/y2-sync.conf"
ssh "$DST" 'chmod 755 /data/y2sd/init.d/S95y2-sync /data/y2sd/sync/y2-sync.sh /data/y2sd/sync/syncthing
  cd /data/y2sd/sync && [ -f home/config.xml ] || ./syncthing generate --home=/data/y2sd/sync/home >/dev/null
  echo "device ID: $(./syncthing device-id --home=/data/y2sd/sync/home)"'
echo "installed; it starts at the next boot, or now with: ssh $DST /data/y2sd/init.d/S95y2-sync start"
