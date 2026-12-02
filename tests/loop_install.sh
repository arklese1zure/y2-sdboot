#!/bin/bash
# Rehearse roms/reborn/install.sh on a loop device (a sparse fake card), then check the result
# the way the Y2 sees it. Nothing is written to a real disk except the sparse file.
#   sudo tests/loop_install.sh --dumps DIR --package DIR [--gib 32] [--workdir DIR] [more install.sh options]
set -euo pipefail
TOP=$(cd "$(dirname "$0")/.." && pwd); . "$TOP/tools/lib.sh"
need_root
GIB=32 WD=/var/tmp ARGS=()
while [ $# -gt 0 ]; do
    case $1 in --gib) GIB=$2; shift 2 ;; --workdir) WD=$2; shift 2 ;; *) ARGS+=("$1"); shift ;; esac
done
F=$(mktemp "$WD/y2sd-fakecard.XXXXXX.img"); truncate -s $((GIB * 1000 * 1000 * 1000 / 512 * 512)) "$F"
L=$(losetup -fP --show "$F"); M=$(mktemp -d)
trap 'umount -q "$M"/* 2>/dev/null || :; losetup -d "$L"; rm -rf "$M" "$F"' EXIT
echo "fake card: $L ($GIB GB, $F)"
echo YES | "$TOP/roms/reborn/install.sh" "$L" "${ARGS[@]}"

echo "== checks"
fail=0; ok() { echo "  ok   $*"; }; bad() { echo "  FAIL $*"; fail=1; }
[ "$(dd if="$L" bs=1 count=10 status=none)" = SDMMC_BOOT ] && ok "SDMMC_BOOT header" || bad "SDMMC_BOOT header"
has_v1_preloader "$L" && ok "preloader v1 marker" || bad "preloader v1 marker"
[ "$(dd if="$L" bs=512 skip=$((0x3120000 / 512)) count=1000 status=none | grep -ac 'SD-LK v3 ok' || :)" -ge 1 ] && ok "LK v3 at 0x3120000" || bad "LK v3"
[ "$(dd if="$L" bs=512 skip=$((0x3180000 / 512)) count=1 status=none | head -c 8)" = 'ANDROID!' ] && ok "boot image at 0x3180000" || bad "boot image"
N=$(basename "$L")
for want in "3 Y2ROOT 79324c69-6e75-4801-8000-000000000101" "5 Y2MEDIA 79324c69-6e75-4801-8000-000000000103" "6 Y2DATA 79324c69-6e75-4801-8000-000000000102"; do
    set -- $want; p=$(part "$L" $1)
    [ "$(blkid -p -s LABEL -o value "$p") $(blkid -p -s UUID -o value "$p")" = "$2 $3" ] && ok "p$1 $2" || bad "p$1 $2"
done
[ "$(cat /sys/block/$N/${N}p5/start)" = 3742720 ] && ok "Y2MEDIA starts at 3742720" || bad "Y2MEDIA start"
s5=$(cat /sys/block/$N/${N}p5/size); [ ${#s5} = 8 ] && ok "Y2MEDIA size $s5 (8 digits)" || bad "Y2MEDIA size $s5"
mkdir -p "$M/data" "$M/root"; mount -o ro "$(part "$L" 6)" "$M/data"; mount -o ro "$(part "$L" 3)" "$M/root"
[ "$(cat "$M/data/.y2data-schema" 2>/dev/null)" = 1 ] && ok "Y2DATA schema 1" || bad "Y2DATA schema"
[ "$(cat "$M/root/etc/y2linux/layout-version" 2>/dev/null)" = 1 ] && ok "Y2ROOT layout 1" || bad "Y2ROOT layout"
df -h "$M/data" | tail -1
[ $fail = 0 ] && echo "LOOP INSTALL OK" || { echo "LOOP INSTALL FAILED"; exit 1; }
