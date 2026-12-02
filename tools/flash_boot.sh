#!/bin/bash
# Write a boot image into the card's BOOTIMG slot (SD offset 0x3180000, 16 MiB) and verify it.
# This is how you switch ROMs on a card that holds the partitions of several (docs/adding-a-rom.md).
#   sudo tools/flash_boot.sh /dev/sdX boot.img
set -euo pipefail
. "$(dirname "$0")/lib.sh"
DEV=${1:?usage: $0 /dev/sdX boot.img}; IMG=${2:?usage: $0 /dev/sdX boot.img}
need_root; check_disk "$DEV" 3
has_v1_preloader "$DEV" || die "$DEV has no y2-sdboot boot region (SD-LK PRELOADER v1 marker missing)"
[ "$(head -c 8 "$IMG")" = 'ANDROID!' ] || die "$IMG is not a boot image"
[ "$(stat -c %s "$IMG")" -le $((16 * 1048576)) ] || die "$IMG is larger than 16 MiB"
write_at "$IMG" "$DEV" $((0x3180000 / 512))
echo "done: put the card in the Y2 and press reset"
