#!/bin/bash
# Update Y2 Reborn (Y2Linux) on a card made by install.sh, keeping music, settings and pairing.
# Reborn's own Software Update cannot run from the card (docs/roms/reborn-update.md).
#
#   sudo roms/reborn/update.sh /dev/sdX --package DIR --factory FILE [--backup DIR]
#   sudo roms/reborn/update.sh /dev/sdX --restore DIR
#
#   --package  the unpacked Y2Linux release (BOOTIMG.img, Y2ROOT.img, manifest.json, ...)
#   --factory  y2-factory-sd built for that release (roms/reborn/factory/build.sh --package DIR)
#   --backup   where the card's current boot image and Y2ROOT are saved first
#              (default /var/tmp/y2sd-backup-<old version>-<date>; about 530 MB)
#   --restore  write such a backup back: the previous version returns
#
# Written: the boot image at 0x3180000 (patched like install.sh does) and p3 Y2ROOT, then
# y2-factory-sd into it. Not touched: boot chain, logo, p1, p2, Y2MEDIA (p5), Y2DATA (p6).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); TOP=$(cd "$HERE/../.." && pwd)
. "$TOP/tools/lib.sh"
. "$HERE/common.sh"

DEV=${1:-}; [ -n "$DEV" ] && shift || die "usage: $0 /dev/sdX --package DIR --factory FILE [--backup DIR] | --restore DIR"
PKG= FACTORY= BACKUP= RESTORE=
while [ $# -gt 0 ]; do
    case $1 in
    --package) PKG=$2; shift 2 ;; --factory) FACTORY=$2; shift 2 ;;
    --backup) BACKUP=$2; shift 2 ;; --restore) RESTORE=$2; shift 2 ;;
    *) die "unknown option $1" ;;
    esac
done
need_root
if [ -n "$RESTORE" ]; then
    [ -z "$PKG$FACTORY$BACKUP" ] || die "--restore takes no other option"
else
    [ -n "$PKG" ] && [ -n "$FACTORY" ] || die "--package and --factory are required (without y2-factory-sd, Wi-Fi and Bluetooth stay off)"
fi

BOOT=$((0x3180000 / 512)) BOOTN=$((0x1000000 / 512))   # the boot image's 16 MiB slot
P3S=2490368
check_disk "$DEV" 14
# A card from install.sh: SD boot area, Reborn's boot image, and the partitions it relies on
[ "$(dd if="$DEV" bs=1 count=10 status=none)" = SDMMC_BOOT ] || die "$DEV has no SD boot area: not a card made by install.sh"
has_v1_preloader "$DEV" || die "$DEV has no SD preloader: not a card made by install.sh"
[ "$(dd if="$DEV" bs=512 skip=$BOOT count=1 status=none | head -c 8)" = 'ANDROID!' ] || die "no boot image at 0x3180000 on $DEV"
want() {  # partition label uuid [start size]
    local p; p=$(part "$DEV" $1)
    [ -b "$p" ] && [ "$(blkid -p -s LABEL -o value "$p") $(blkid -p -s UUID -o value "$p")" = "$2 $3" ] ||
        die "$p is not $2 ($3): not a Reborn card made by install.sh"
    [ -z "${4:-}" ] || [ "$(cat "/sys/class/block/$(basename "$p")/start") $(cat "/sys/class/block/$(basename "$p")/size")" = "$4 $5" ] ||
        die "$p is not at sector $4 with $5 sectors"
}
want 3 Y2ROOT 79324c69-6e75-4801-8000-000000000101 $P3S $Y2ROOT_SECTORS
want 5 Y2MEDIA 79324c69-6e75-4801-8000-000000000103
want 6 Y2DATA 79324c69-6e75-4801-8000-000000000102
P3=$(part "$DEV" 3)
OLD=$(debugfs -R 'cat /etc/y2linux/versions.json' "$P3" 2>/dev/null | sed -n 's/.*"release_version": *"\([^"]*\)".*/\1/p' | head -1)
OLD=${OLD:-unknown}

W=$(mktemp -d /var/tmp/y2sd-update.XXXXXX); trap 'umount -q "$W/m" 2>/dev/null || :; rm -rf "$W"' EXIT
mkdir -p "$W/m"

if [ -n "$RESTORE" ]; then
    for f in boot.img Y2ROOT.img version; do [ -f "$RESTORE/$f" ] || die "missing $RESTORE/$f"; done
    (cd "$RESTORE" && sha256sum -c --quiet SHA256SUMS) || die "$RESTORE does not match its SHA256SUMS"
    [ "$(stat -c %s "$RESTORE/Y2ROOT.img")" = $((Y2ROOT_SECTORS * 512)) ] || die "$RESTORE/Y2ROOT.img is not 512 MiB"
    cat <<EOP
Restore on $DEV: Y2Linux $OLD -> $(cat "$RESTORE/version") (from $RESTORE)
  boot image at 0x3180000, p3 Y2ROOT. Music (Y2MEDIA) and settings (Y2DATA) are not touched.
EOP
    confirm "Restore $DEV?"
    write_at "$RESTORE/Y2ROOT.img" "$DEV" $P3S
    write_at "$RESTORE/boot.img" "$DEV" $BOOT
    rc=0; e2fsck -f -n "$P3" >/dev/null 2>&1 || rc=$?; [ $rc = 0 ] || die "e2fsck -n $P3 returned $rc"
    echo "done: $(cat "$RESTORE/version") is back. Put the card in the Y2 and press reset."
    exit 0
fi

check_package "$PKG" "$FACTORY"
echo "== Reborn boot image $VER (SD patches)"
Y2_LOGLEVEL=8 python3 -I "$HERE/patch_bootimg.py" "$PKG/BOOTIMG.img" "$W/boot.img"
BACKUP=${BACKUP:-/var/tmp/y2sd-backup-$OLD-$(date +%Y%m%d-%H%M%S)}
[ ! -e "$BACKUP/Y2ROOT.img" ] || die "$BACKUP already holds a backup; give another --backup"
need=$(( (BOOTN + Y2ROOT_SECTORS) * 512 / 1024 + 10240 ))
mkdir -p "$BACKUP"; [ "$(df -k --output=avail "$BACKUP" | tail -1)" -ge $need ] || die "not enough space for the backup in $BACKUP (needs $((need / 1024)) MiB)"

lsblk -o NAME,START,SIZE,FSTYPE,LABEL "$DEV"
cat <<EOP
Update on $DEV: Y2Linux $OLD -> $VER
  backup first to $BACKUP (boot image + Y2ROOT, about $((need / 1024)) MiB)
  then write: Y2ROOT (p3) with y2-factory-sd, the boot image at 0x3180000
  not touched: boot chain, logo, Y2MEDIA (music), Y2DATA (settings, pairing, SSH key, Wi-Fi)
EOP
confirm "Update $DEV?"

echo "== backup to $BACKUP"
dd if="$DEV" of="$BACKUP/boot.img" bs=4M skip=$((BOOT * 512)) iflag=skip_bytes,count_bytes count=$((BOOTN * 512)) status=none
dd if="$P3" of="$BACKUP/Y2ROOT.img" bs=4M conv=sparse status=progress
echo "$OLD" > "$BACKUP/version"
(cd "$BACKUP" && sha256sum boot.img Y2ROOT.img version > SHA256SUMS)
cmp "$BACKUP/Y2ROOT.img" "$P3" || die "backup of Y2ROOT differs from the card"
echo "  saved; to go back: sudo $0 $DEV --restore $BACKUP"

echo "== Y2ROOT $VER"
write_at "$PKG/Y2ROOT.img" "$DEV" $P3S
install_factory "$P3" "$FACTORY" "$W/m"
echo "== boot image $VER"
write_at "$W/boot.img" "$DEV" $BOOT

echo "== check"
rc=0; e2fsck -f -n "$P3" >/dev/null 2>&1 || rc=$?; [ $rc = 0 ] || die "e2fsck -n $P3 returned $rc"
NEW=$(debugfs -R 'cat /etc/y2linux/versions.json' "$P3" 2>/dev/null | sed -n 's/.*"release_version": *"\([^"]*\)".*/\1/p' | head -1)
[ "$NEW" = "$VER" ] || die "Y2ROOT reports $NEW, expected $VER"
cmp -s "$FACTORY" <(debugfs -R 'cat /usr/sbin/y2-factory' "$P3" 2>/dev/null) || die "y2-factory on the card is not $FACTORY"
echo "done: $OLD -> $VER. Put the card in the Y2 and press reset; see docs/roms/reborn-update.md for the first boot."
echo "backup: $BACKUP (sudo $0 $DEV --restore $BACKUP)"
