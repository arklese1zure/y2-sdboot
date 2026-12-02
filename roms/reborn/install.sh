#!/bin/bash
# Install Y2 Reborn (Y2Linux) on an SD card for a Y2 whose eMMC can no longer be written.
#
#   sudo roms/reborn/install.sh /dev/sdX --dumps DIR --package DIR \
#        [--system-img FILE] [--ssh-key FILE.pub] [--factory FILE] [--logo FILE]
#
#   --dumps      boot1.bin and user96.bin from your own Y2 (docs/dumping.md)
#   --package    the unpacked Y2Linux release (BOOTIMG.img, Y2ROOT.img, Y2DATA.img, manifest.json)
#   --system-img stock Innioasis system.img: Reborn imports the Wi-Fi/Bluetooth firmware from it
#   --ssh-key    public key for root SSH over USB (Reborn's own build ships without one)
#   --factory    y2-factory-sd (roms/reborn/factory/build.sh): needed for Wi-Fi/Bluetooth
#   --logo       boot logo for LK (tools/mklogo.py; e.g. a stock logo.bin): default is your eMMC's own
#
# Card layout (sectors of 512 bytes). Partition numbers and positions are the tested ones:
#   0 .. 128 MiB   boot region: SDMMC_BOOT header + patched preloader, MBR, the eMMC's first
#                  96 MiB at 0x880000 (their linear addresses), patched LK at 0x3120000,
#                  Reborn's boot image (patched) at 0x3180000
#   p1  262144  +  131072   FAT32 Y2SD     (64 MiB, free for logs/notes)
#   p2  393216  + 2097152   ext4  y2root   (1 GiB, empty; room for the Alpine ROM)
#   p3 2490368  + 1048576   ext4  Y2ROOT   (Reborn's system, from Y2ROOT.img)
#   p4 3538944  .. end      extended
#     p5 3742720 + rest     ext4  Y2MEDIA  (Internal Storage: music, MTP; start fixed by y2-platform)
#     p6 last 2 GiB         ext4  Y2DATA   (settings, pairing, logs; from Y2DATA.img, grown)
# Y2MEDIA's size must have 8 digits (the boot image writes it into y2-platform in place):
# cards from 16 GB up; on cards over ~55 GB the rest stays unused.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); TOP=$(cd "$HERE/../.." && pwd)
. "$TOP/tools/lib.sh"

DEV=${1:-}; [ -n "$DEV" ] && shift || die "usage: $0 /dev/sdX --dumps DIR --package DIR [--system-img F] [--ssh-key F] [--factory F] [--logo F]"
DUMPS= PKG= SYSIMG= SSHKEY= FACTORY= LOGO=
while [ $# -gt 0 ]; do
    case $1 in
    --dumps) DUMPS=$2; shift 2 ;; --package) PKG=$2; shift 2 ;;
    --system-img) SYSIMG=$2; shift 2 ;; --ssh-key) SSHKEY=$2; shift 2 ;; --factory) FACTORY=$2; shift 2 ;; --logo) LOGO=$2; shift 2 ;;
    *) die "unknown option $1" ;;
    esac
done
need_root
[ -n "$DUMPS" ] && [ -n "$PKG" ] || die "--dumps and --package are required"
for f in "$DUMPS/boot1.bin" "$DUMPS/user96.bin" "$PKG/BOOTIMG.img" "$PKG/Y2ROOT.img" "$PKG/Y2DATA.img" "$PKG/manifest.json"; do
    [ -f "$f" ] || die "missing $f"
done
[ -z "$SYSIMG" ] || [ -f "$SYSIMG" ] || die "missing $SYSIMG"
[ -z "$SSHKEY" ] || grep -q '^ssh-' "$SSHKEY" || die "$SSHKEY is not an SSH public key"
[ -z "$FACTORY" ] || [ -f "$FACTORY" ] || die "missing $FACTORY"
[ -z "$LOGO" ] || python3 -I "$TOP/tools/mklogo.py" --check "$LOGO" || die "$LOGO is not a usable boot logo"
VER=$(sed -n 's/.*"release_version": *"\([^"]*\)".*/\1/p' "$PKG/manifest.json" | head -1)
[ "$VER" = 1.0.0-beta.9.3.46 ] || echo "WARNING: Y2Linux $VER is untested here (tested: 1.0.0-beta.9.3.46). The boot image patch checks its anchors; Internal Storage needs y2-platform offsets for this version (docs/roms/reborn.md)."
[ "$(stat -c %s "$PKG/Y2ROOT.img")" = $((1048576 * 512)) ] || die "Y2ROOT.img is not 512 MiB"

check_disk "$DEV" 14
P1S=262144;  P1N=131072
P2S=393216;  P2N=2097152
P3S=2490368; P3N=1048576
P4S=3538944; MS=3742720; DN=4194304
SECT=$(sectors "$DEV")
E2=$(( (SECT - DN - 2048) / 2048 * 2048 ))
MN=$(( E2 - MS )); [ "$MN" -gt 99999992 ] && { MN=99999992; E2=$(( (MS + MN + 2047) / 2048 * 2048 )); }
MN=$(( MN / 8 * 8 ))
DS=$((E2 + 2048)); END=$((DS + DN))
[ "${#MN}" = 8 ] || die "this card is too small for Internal Storage (Y2MEDIA would be $MN sectors; needs 8 digits, so a 16 GB card or larger)"

W=$(mktemp -d /var/tmp/y2sd-install.XXXXXX); trap 'umount -q "$W/m" 2>/dev/null || :; rm -rf "$W"' EXIT
mkdir -p "$W/m"
echo "== boot chain from your dumps"
python3 -I "$TOP/tools/build_bootchain.py" --boot1 "$DUMPS/boot1.bin" --user "$DUMPS/user96.bin" --out "$W"
echo "== Reborn boot image (SD patches)"
Y2_LOGLEVEL=8 python3 -I "$HERE/patch_bootimg.py" "$PKG/BOOTIMG.img" "$W/boot.img"
echo "== Y2DATA (2 GiB) and Y2MEDIA ($((MN / 2097152)) GiB) images"
cp --sparse=always "$PKG/Y2DATA.img" "$W/data"
rc=0; e2fsck -f -y "$W/data" >/dev/null || rc=$?; [ $rc -le 1 ] || die "e2fsck Y2DATA.img returned $rc"
resize2fs "$W/data" $((DN / 2))K >/dev/null; truncate -s $((DN * 512)) "$W/data"
truncate -s $((MN * 512)) "$W/media"
# y2-platform's own mkfs options, label and UUID (storage/internal.rs), so its setup leaves it alone
mkfs.ext4 -F -q -L Y2MEDIA -U 79324c69-6e75-4801-8000-000000000103 -m 0 -J size=64 -b 4096 -I 256 -i 16384 \
    -O none,has_journal,ext_attr,resize_inode,dir_index,orphan_file,filetype,extent,64bit,flex_bg,metadata_csum_seed,sparse_super,large_file,huge_file,dir_nlink,extra_isize,metadata_csum \
    -E lazy_itable_init=1,lazy_journal_init=1,nodiscard "$W/media"

lsblk -o NAME,SIZE,FSTYPE,LABEL,MODEL "$DEV"
cat <<EOP
Plan for $DEV ($SECT sectors, Y2Linux $VER):
  boot region 0..128 MiB (preloader v1, eMMC copy, LK v3, Reborn boot image)
  p1 FAT32 Y2SD $P1S+$P1N   p2 ext4 y2root $P2S+$P2N   p3 Y2ROOT $P3S+$P3N
  p4 extended: p5 Y2MEDIA $MS+$MN ($((MN / 2097152)) GiB)   p6 Y2DATA $DS+$DN (2 GiB)
EVERYTHING on $DEV is overwritten.
EOP
confirm "Install Y2 Reborn on $DEV?"

echo "== boot region"
wipefs -a "$DEV" >/dev/null 2>&1 || :
write_at "$W/bootarea.bin" "$DEV" 0
write_at "$DUMPS/user96.bin" "$DEV" $((0x880000 / 512))
[ -z "$LOGO" ] || write_at "$LOGO" "$DEV" $((0x5800000 / 512))
write_at "$W/lk-sd-v3.bin" "$DEV" $((0x3120000 / 512))
write_at "$W/boot.img" "$DEV" $((0x3180000 / 512))
echo "== Y2ROOT, Y2DATA, Y2MEDIA"
write_at "$PKG/Y2ROOT.img" "$DEV" $P3S
write_at "$W/data" "$DEV" $DS
e2image -ra -O $((MS * 512)) "$W/media" "$DEV"

echo "== partition table (MBR entries + two EBRs; the boot header before 0x1be stays)"
python3 -I - "$DEV" $P1S $P1N $P2S $P2N $P3S $P3N $P4S $MS $MN $E2 $DS $DN $END <<'EOF'
import os, struct, sys
dev = sys.argv[1]; p1s, p1n, p2s, p2n, p3s, p3n, p4s, ms, mn, e2, ds, dn, end = map(int, sys.argv[2:])
def entry(t, start, size): return struct.pack('<B3sB3sII', 0, b'\xfe\xff\xff', t, b'\xfe\xff\xff', start, size)
def ebr(*e): return bytes(0x1be) + b''.join(e).ljust(64, b'\0') + b'\x55\xaa'
fd = os.open(dev, os.O_RDWR)
mbr = bytearray(os.pread(fd, 512, 0)); head = bytes(mbr[:0x1be])
assert head[:10] == b'SDMMC_BOOT'
os.pwrite(fd, ebr(entry(0x83, ms - p4s, mn), entry(0x05, e2 - p4s, end - e2)), p4s * 512)
os.pwrite(fd, ebr(entry(0x83, ds - e2, dn)), e2 * 512)
mbr[0x1be:0x1fe] = entry(0x0c, p1s, p1n) + entry(0x83, p2s, p2n) + entry(0x83, p3s, p3n) + entry(0x05, p4s, end - p4s)
mbr[0x1fe:0x200] = b'\x55\xaa'
assert bytes(mbr[:0x1be]) == head
os.pwrite(fd, bytes(mbr), 0); os.fsync(fd); os.close(fd)
EOF
sync; blockdev --rereadpt "$DEV"; udevadm settle
for p in 1 2 3 5 6; do [ -b "$(part "$DEV" $p)" ] || die "$(part "$DEV" $p) missing after re-reading the table"; done
mkfs.vfat -F 32 -n Y2SD "$(part "$DEV" 1)" >/dev/null
mkfs.ext4 -F -q -L y2root -O ^metadata_csum,^metadata_csum_seed,^orphan_file,^64bit "$(part "$DEV" 2)"

if [ -n "$FACTORY" ]; then
    echo "== y2-factory-sd -> Y2ROOT /usr/sbin/y2-factory (original kept as y2-factory.orig)"
    mount -t ext4 "$(part "$DEV" 3)" "$W/m"
    [ -e "$W/m/usr/sbin/y2-factory.orig" ] || mv "$W/m/usr/sbin/y2-factory" "$W/m/usr/sbin/y2-factory.orig"
    install -m 755 -o 0 -g 0 "$FACTORY" "$W/m/usr/sbin/y2-factory"
    umount "$W/m"
fi
if [ -n "$SYSIMG" ] || [ -n "$SSHKEY" ]; then
    mount -t ext4 "$(part "$DEV" 6)" "$W/m"
    if [ -n "$SYSIMG" ]; then
        echo "== system.img -> Y2DATA firmware/inbox (Reborn imports the radio firmware from it)"
        install -d -m 755 -o 0 -g 0 "$W/m/firmware" "$W/m/firmware/inbox"
        cp "$SYSIMG" "$W/m/firmware/inbox/system.img"; chmod 644 "$W/m/firmware/inbox/system.img"
        cmp "$SYSIMG" "$W/m/firmware/inbox/system.img" || die "system.img copy differs"
    fi
    if [ -n "$SSHKEY" ]; then
        echo "== SSH key -> Y2DATA ssh/authorized_keys.d/authorized_keys"
        install -d -m 700 -o 0 -g 0 "$W/m/ssh" "$W/m/ssh/authorized_keys.d"
        install -m 600 -o 0 -g 0 "$SSHKEY" "$W/m/ssh/authorized_keys.d/authorized_keys"
    fi
    umount "$W/m"
fi

echo "== check"
for p in 3 5 6; do rc=0; e2fsck -f -n "$(part "$DEV" $p)" >/dev/null 2>&1 || rc=$?; [ $rc = 0 ] || die "e2fsck -n $(part "$DEV" $p) returned $rc"; done
has_v1_preloader "$DEV" || die "preloader marker missing"
lsblk -o NAME,START,SIZE,FSTYPE,LABEL "$DEV"
echo "done. Put the card in the Y2 and press reset; see docs/roms/reborn.md for the first boot."
