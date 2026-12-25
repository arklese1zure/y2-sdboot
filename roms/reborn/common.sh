# Shared by install.sh and update.sh (sourced after tools/lib.sh).
TESTED_VERSIONS="1.0.0-beta.9.3.46 1.0.0-beta.9.3.71"   # releases run on a Y2 from the card
Y2ROOT_SECTORS=1048576                                    # p3: 512 MiB, the size of Y2ROOT.img

json_str() { sed -n "s/.*\"$1\": *\"\([^\"]*\)\".*/\1/p" "$2" | head -1; }  # key file

# check_package DIR [FACTORY]: everything the card needs from this release, before any write.
# Sets VER (release) and COMMIT (its source commit).
check_package() {
    local pkg=$1 factory=${2:-} f sum
    for f in BOOTIMG.img Y2ROOT.img Y2DATA.img manifest.json; do [ -f "$pkg/$f" ] || die "missing $pkg/$f"; done
    VER=$(json_str release_version "$pkg/manifest.json"); COMMIT=$(json_str build_git_commit "$pkg/manifest.json")
    [ -n "$VER" ] && [ -n "$COMMIT" ] || die "$pkg/manifest.json has no release_version/build_git_commit"
    case " $TESTED_VERSIONS " in *" $VER "*) ;; *)
        echo "WARNING: Y2Linux $VER is untested here (tested: $TESTED_VERSIONS). See docs/roms/reborn-update.md, \"A new release\"." ;;
    esac
    [ "$(stat -c %s "$pkg/Y2ROOT.img")" = $((Y2ROOT_SECTORS * 512)) ] || die "Y2ROOT.img is not 512 MiB: the card's p3 would not fit it"
    # Internal Storage only works for a y2-platform listed in y2-storage-sd (patched at boot)
    sum=$(debugfs -R 'cat /usr/sbin/y2-platform' "$pkg/Y2ROOT.img" 2>/dev/null | sha256sum | cut -d' ' -f1)
    grep -q "^    $sum)" "$HERE/y2-storage-sd" || die "y2-platform of $VER ($sum) is not in y2-storage-sd: without it Internal Storage disappears. Add it with roms/reborn/find_offsets.py $pkg"
    # y2_sd_no_ota (y2-storage-sd) turns Software Update off by editing this file at boot: same edit here
    debugfs -R 'cat /etc/y2linux/capabilities.json' "$pkg/Y2ROOT.img" 2>/dev/null | awk '
        /^    "ota": \{$/ { ota = 1 }
        ota && /^      "enabled": true,$/ { n++; ota = 0 }
        ota && /^    \}/ { ota = 0 }
        END { exit n != 1 }' || die "capabilities.json of $VER has a new format: y2_sd_no_ota would leave Software Update on. Adapt it in y2-storage-sd and common.sh"
    if [ -n "$factory" ]; then
        [ -f "$factory" ] || die "missing $factory"
        if [ -f "$factory.commit" ]; then
            [ "$(cat "$factory.commit")" = "$COMMIT" ] || die "$factory was built for commit $(cat "$factory.commit"), this release is $COMMIT: roms/reborn/factory/build.sh --package $pkg"
        else
            echo "WARNING: $factory has no .commit file: cannot check it was built for $VER"
        fi
    fi
}

# install_factory PART3 FACTORY MOUNTPOINT: y2-factory-sd -> Y2ROOT /usr/sbin/y2-factory
install_factory() {
    echo "== y2-factory-sd -> Y2ROOT /usr/sbin/y2-factory (original kept as y2-factory.orig)"
    mount -t ext4 "$1" "$3"
    [ -e "$3/usr/sbin/y2-factory.orig" ] || mv "$3/usr/sbin/y2-factory" "$3/usr/sbin/y2-factory.orig"
    install -m 755 -o 0 -g 0 "$2" "$3/usr/sbin/y2-factory"
    umount "$3"
}
