#!/bin/bash
# Write a boot logo (LK's LOGO partition, card offset 0x5800000, 3 MiB) onto a y2-sdboot card.
#   sudo tools/flash_logo.sh /dev/sdX logo.bin       (make one with tools/mklogo.py)
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/lib.sh"
DEV=${1:?usage: $0 /dev/sdX logo.bin}; LOGO=${2:?usage: $0 /dev/sdX logo.bin}
need_root; check_disk "$DEV" 3
has_v1_preloader "$DEV" || die "$DEV has no y2-sdboot boot region (SD-LK PRELOADER v1 marker missing)"
[ "$(dd if="$DEV" bs=1 skip=$((0x5800000 + 8)) count=4 status=none)" = LOGO ] || die "no LOGO partition at 0x5800000 on $DEV"
python3 -I "$HERE/mklogo.py" --check "$LOGO"
[ "$(stat -c %s "$LOGO")" -le $((0x300000)) ] || die "$LOGO is larger than 3 MiB"
write_at "$LOGO" "$DEV" $((0x5800000 / 512))
echo "done: the new logo shows at the next power-on"
