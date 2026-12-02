# Shared helpers for the card scripts (sourced). All of them refuse to touch a disk that is
# mounted, too small, or not confirmed by typing YES.
die() { echo "ERROR: $*" >&2; exit 1; }
need_root() { [ "$(id -u)" = 0 ] || die "run with sudo"; }
# partition node: /dev/sdb + 3 -> /dev/sdb3, /dev/mmcblk0 + 3 -> /dev/mmcblk0p3, loop0 -> loop0p3
part() { case $(basename "$1") in *[0-9]) echo "$1p$2";; *) echo "$1$2";; esac; }
sectors() { cat "/sys/block/$(basename "$1")/size"; }
check_disk() {  # dev min_gib
    [ -b "$1" ] || die "$1 is not a block device"
    [ -e "/sys/block/$(basename "$1")" ] || die "$1 is a partition; give the whole card (e.g. /dev/sdX)"
    [ "$(cat "/sys/block/$(basename "$1")/removable" 2>/dev/null)" = 1 ] || case $(basename "$1") in
        loop*|mmcblk*) ;; *) echo "WARNING: $1 does not report itself as removable; make sure it is the SD card" ;; esac
    [ $(( $(sectors "$1") / 2097152 )) -ge "$2" ] || die "$1 is smaller than $2 GiB"
    # grep -c reads all input: with pipefail, an early-exiting grep -q can turn a match into a failure
    if [ "$(findmnt -rno SOURCE | grep -c "^$1" || :)" -gt 0 ]; then die "$1 has mounted partitions; unmount them first"; fi
}
has_v1_preloader() { [ "$(dd if="$1" bs=1M count=1 status=none | grep -ac 'SD-LK PRELOADER v1' || :)" -ge 1 ]; }
confirm() { read -rp "$1 Type YES to continue: " a; [ "$a" = YES ] || die "aborted"; }
# write a file into the disk at a sector, then read it back and compare
write_at() {  # file dev sector [sparse]
    local conv=notrunc,fsync; [ "${4:-}" = sparse ] && conv=notrunc,sparse,fsync
    dd if="$1" of="$2" bs=4M seek=$(($3 * 512)) oflag=seek_bytes conv=$conv status=progress
    sync; echo 3 > /proc/sys/vm/drop_caches
    cmp -n "$(stat -c %s "$1")" "$1" <(dd if="$2" bs=4M skip=$(($3 * 512)) iflag=skip_bytes,count_bytes count="$(stat -c %s "$1")" status=none) \
        || die "verify failed for $(basename "$1") at sector $3"
    echo "  $(basename "$1") written at sector $3 and verified"
}
