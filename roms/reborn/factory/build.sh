#!/bin/bash
# Build y2-factory-sd: Reborn's tools/connectivity/factory.c (a Y2Linux release's source commit) with
# factory-sd.patch (read the factory records from the eMMC when root/data are on the SD card).
# Static ARMv7 musl binary, built with clang against an Alpine sysroot; no root needed.
#   roms/reborn/factory/build.sh [--package DIR] [outdir]   -> outdir/y2-factory-sd (default: ./build)
#   --package: build from the source commit of that unpacked Y2Linux release (its manifest's
#              build_git_commit); without it, the commit below. outdir/y2-factory-sd.commit
#              records the commit; install.sh and update.sh refuse a build for another release.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
COMMIT=025c310ba571ce29b28262cb1ae9018a1f918d72     # Y2Linux 1.0.0-beta.9.3.71
if [ "${1:-}" = --package ]; then
    [ -f "${2:-}/manifest.json" ] || { echo "no manifest.json in ${2:-}"; exit 1; }
    COMMIT=$(sed -n 's/.*"build_git_commit": *"\([0-9a-f]\{40\}\)".*/\1/p' "$2/manifest.json" | head -1)
    [ -n "$COMMIT" ] || { echo "no build_git_commit in $2/manifest.json"; exit 1; }
    shift 2
fi
OUT=$(realpath -m "${1:-$HERE/build}")
ALPINE=v3.24 ARCH=armv7
W=$OUT/work; mkdir -p "$W/src/tools/connectivity" "$W/src/kernel/platform/connectivity"
for t in clang ld.lld curl tar patch; do command -v $t >/dev/null || { echo "needs $t"; exit 1; }; done

if [ ! -x "$W/apk/sbin/apk.static" ]; then
    # Alpine keeps only the newest build of a package, so look its file name up
    APKTOOLS=$(curl -fsSL "https://dl-cdn.alpinelinux.org/alpine/$ALPINE/main/x86_64/" |
        grep -o 'apk-tools-static-[0-9][^"<]*\.apk' | sort -uV | tail -1)
    [ -n "$APKTOOLS" ] || { echo "apk-tools-static not found in Alpine $ALPINE"; exit 1; }
    echo "== apk.static ($APKTOOLS, x86_64)"
    curl -fsSL -o "$W/$APKTOOLS" "https://dl-cdn.alpinelinux.org/alpine/$ALPINE/main/x86_64/$APKTOOLS"
    mkdir -p "$W/apk"; tar -xzf "$W/$APKTOOLS" -C "$W/apk" 2>/dev/null
fi
SYS=$W/sysroot
if [ ! -f "$SYS/usr/lib/libext2fs.a" ]; then
    echo "== Alpine $ALPINE $ARCH sysroot"
    mkdir -p "$SYS/etc/apk"
    printf '%s\n' "https://dl-cdn.alpinelinux.org/alpine/$ALPINE/main" > "$SYS/etc/apk/repositories"
    "$W/apk/sbin/apk.static" --root "$SYS" --arch "$ARCH" --usermode --initdb --allow-untrusted \
        --no-scripts add musl-dev linux-headers e2fsprogs-dev e2fsprogs-static gcc >/dev/null
fi
echo "== sources at $COMMIT"
U=https://raw.githubusercontent.com/SchulzCode/Y2Linux/$COMMIT
curl -fsSL -o "$W/src/tools/connectivity/factory.c" "$U/tools/connectivity/factory.c"
curl -fsSL -o "$W/src/kernel/platform/connectivity/protocol.h" "$U/kernel/platform/connectivity/protocol.h"
(cd "$W/src" && patch -p1 < "$HERE/factory-sd.patch")
GCC=$(ls -d "$SYS"/usr/lib/gcc/armv7-alpine-linux-musleabihf/* | head -1)
clang --target=armv7-alpine-linux-musleabihf -march=armv7-a -mfpu=neon-vfpv4 -mfloat-abi=hard \
    --sysroot="$SYS" -B"$GCC" -L"$GCC" -fuse-ld=lld -static -O2 -Wall -Wextra -Werror \
    -include sys/types.h "$W/src/tools/connectivity/factory.c" -lext2fs -lcom_err -o "$OUT/y2-factory-sd"
echo "$COMMIT" > "$OUT/y2-factory-sd.commit"
file "$OUT/y2-factory-sd" 2>/dev/null || ls -l "$OUT/y2-factory-sd"
sha256sum "$OUT/y2-factory-sd"
