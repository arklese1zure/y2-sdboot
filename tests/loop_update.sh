#!/bin/bash
# Rehearse roms/reborn/update.sh and its --restore on a loop device (a sparse fake card):
# install.sh makes the card with the --from package, files are put on Y2MEDIA and Y2DATA,
# update.sh moves it to the --package release, then --restore goes back. Checks that music and
# settings survive, the new system and y2-factory-sd are in place and the restore is exact.
#   sudo tests/loop_update.sh --dumps DIR --from DIR --package DIR --factory FILE [--from-factory FILE] [--gib 32]
# --from may be the same release as --package (the mechanics are the same).
set -euo pipefail
TOP=$(cd "$(dirname "$0")/.." && pwd); . "$TOP/tools/lib.sh"
need_root
GIB=32 WD=/var/tmp DUMPS= FROM= PKG= FACTORY= FROMF=
while [ $# -gt 0 ]; do
    case $1 in
    --gib) GIB=$2; shift 2 ;; --workdir) WD=$2; shift 2 ;; --dumps) DUMPS=$2; shift 2 ;;
    --from) FROM=$2; shift 2 ;; --package) PKG=$2; shift 2 ;; --factory) FACTORY=$2; shift 2 ;;
    --from-factory) FROMF=$2; shift 2 ;; *) die "unknown option $1" ;;
    esac
done
[ -n "$DUMPS" ] && [ -n "$FROM" ] && [ -n "$PKG" ] && [ -n "$FACTORY" ] || die "--dumps, --from, --package and --factory are required"
F=$(mktemp "$WD/y2sd-fakecard.XXXXXX.img"); truncate -s $((GIB * 1000 * 1000 * 1000 / 512 * 512)) "$F"
L=$(losetup -fP --show "$F"); M=$(mktemp -d); B=$(mktemp -d "$WD/y2sd-loopbackup.XXXXXX"); rmdir "$B"
trap 'umount -q "$M"/* 2>/dev/null || :; losetup -d "$L"; rm -rf "$M" "$F" "$B"' EXIT
echo "fake card: $L ($GIB GB, $F)"
echo YES | "$TOP/roms/reborn/install.sh" "$L" --dumps "$DUMPS" --package "$FROM" ${FROMF:+--factory "$FROMF"}

mkdir -p "$M/media" "$M/data"
mount "$(part "$L" 5)" "$M/media"; mount "$(part "$L" 6)" "$M/data"
head -c 1M /dev/urandom > "$M/media/song.flac"; echo kept > "$M/data/y2sd-test-marker"
S1=$(sha256sum < "$M/media/song.flac"); umount "$M/media" "$M/data"
dd if="$L" bs=1M count=$((0x3180000 / 1048576)) status=none | sha256sum > "$M/head.sum"   # boot chain + eMMC copy
before_boot=$(dd if="$L" bs=512 skip=$((0x3180000 / 512)) count=32768 status=none | sha256sum)
before_root=$(sha256sum < "$(part "$L" 3)")

echo YES | "$TOP/roms/reborn/update.sh" "$L" --package "$PKG" --factory "$FACTORY" --backup "$B"

echo "== checks after update"
fail=0; ok() { echo "  ok   $*"; }; bad() { echo "  FAIL $*"; fail=1; }
cmp -s "$M/head.sum" <(dd if="$L" bs=1M count=$((0x3180000 / 1048576)) status=none | sha256sum) && ok "boot chain untouched" || bad "boot chain changed"
mount -o ro "$(part "$L" 5)" "$M/media"; mount -o ro "$(part "$L" 6)" "$M/data"
[ "$(sha256sum < "$M/media/song.flac")" = "$S1" ] && ok "Y2MEDIA file kept" || bad "Y2MEDIA file"
[ "$(cat "$M/data/y2sd-test-marker")" = kept ] && ok "Y2DATA file kept" || bad "Y2DATA file"
umount "$M/media" "$M/data"
VER=$(sed -n 's/.*"release_version": *"\([^"]*\)".*/\1/p' "$PKG/manifest.json" | head -1)
debugfs -R 'cat /etc/y2linux/versions.json' "$(part "$L" 3)" 2>/dev/null | grep -q "\"release_version\": *\"$VER\"" && ok "Y2ROOT is $VER" || bad "Y2ROOT version"
cmp -s "$FACTORY" <(debugfs -R 'cat /usr/sbin/y2-factory' "$(part "$L" 3)" 2>/dev/null) && ok "y2-factory-sd installed" || bad "y2-factory"
Y2_LOGLEVEL=8 python3 -I "$TOP/roms/reborn/patch_bootimg.py" "$PKG/BOOTIMG.img" "$M/expect.img" >/dev/null
cmp -s "$M/expect.img" <(dd if="$L" bs=512 skip=$((0x3180000 / 512)) iflag=count_bytes count="$(stat -c %s "$M/expect.img")" status=none) \
    && ok "boot image is $VER's, patched" || bad "boot image"

echo YES | "$TOP/roms/reborn/update.sh" "$L" --restore "$B"
echo "== checks after restore"
[ "$(dd if="$L" bs=512 skip=$((0x3180000 / 512)) count=32768 status=none | sha256sum)" = "$before_boot" ] && ok "boot image slot restored" || bad "boot image slot"
[ "$(sha256sum < "$(part "$L" 3)")" = "$before_root" ] && ok "Y2ROOT restored" || bad "Y2ROOT"
[ $fail = 0 ] && echo "LOOP UPDATE OK" || { echo "LOOP UPDATE FAILED"; exit 1; }
