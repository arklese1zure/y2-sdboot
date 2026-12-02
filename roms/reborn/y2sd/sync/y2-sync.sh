#!/bin/sh
# Y2 SD-boot: run syncthing for the music library when Wi-Fi is up and (by default) the Y2 is
# charging. Reborn refuses to sleep while a charger is connected, so no wake lock is needed.
# After syncthing changes the music folder and it has been quiet for a minute, Reborn's library
# is rescanned (rebornctl scan). Log: /data/y2sd/sync/y2-sync.log (kept short).
D=/data/y2sd/sync
HOME=$D/home; export HOME
MUSIC=/media/internal/music
LOG=$D/y2-sync.log
STPID=/run/y2sd-syncthing.pid
REQUIRE_CHARGING=1 WIFI_ON_CHARGE=1 INTERVAL=20
[ -r "$D/y2-sync.conf" ] && . "$D/y2-sync.conf"

log() {
    [ "$(wc -c < "$LOG" 2>/dev/null || echo 0)" -lt 200000 ] || mv -f "$LOG" "$LOG.old"
    echo "$(date '+%F %T') $*" >> "$LOG"
}
charging() { [ "$(cat /sys/class/power_supply/y2-usb-input/online 2>/dev/null)" = 1 ]; }
wifi_up() { ip -4 route show default 2>/dev/null | grep -q ' dev wlan'; }
radio_on() { ip link show 2>/dev/null | grep -q ': wlan[0-9]*:'; }
running() { [ -f "$STPID" ] && kill -0 "$(cat "$STPID")" 2>/dev/null; }
media_ready() { mountpoint -q /media/internal && [ -d "$MUSIC" ]; }

start_st() {
    running && return 0
    log "starting syncthing"
    nice -n 10 "$D/syncthing" serve --home="$HOME" --no-browser --no-upgrade --no-restart \
        --log-file="$D/syncthing.log" --log-max-old-files=1 --log-max-size=1000000 >/dev/null 2>&1 &
    echo $! > "$STPID"
}
stop_st() {
    running || { rm -f "$STPID"; return 0; }
    log "stopping syncthing"
    pid=$(cat "$STPID"); kill "$pid" 2>/dev/null
    i=0; while kill -0 "$pid" 2>/dev/null && [ $i -lt 30 ]; do sleep 0.5; i=$((i+1)); done
    kill -9 "$pid" 2>/dev/null; rm -f "$STPID"
}
we_turned_wifi_on=0
cleanup() {
    stop_st
    [ "$we_turned_wifi_on" = 0 ] || rebornctl wifi off >/dev/null 2>&1
    log "watcher stopped"; exit 0
}
trap cleanup TERM INT

signature() { ls -lR "$MUSIC" 2>/dev/null | grep -v '\.syncthing\.' | md5sum; }
seen=$(signature) changed_at=

log "watcher started (charging only: $REQUIRE_CHARGING, wifi on charge: $WIFI_ON_CHARGE)"
while :; do
    if charging; then
        if [ "$WIFI_ON_CHARGE" = 1 ] && ! radio_on && [ "$we_turned_wifi_on" = 0 ] &&
           grep -q 'ssid=' /data/network/wpa_supplicant.conf 2>/dev/null; then
            log "charging: switching Wi-Fi on"
            rebornctl wifi on >/dev/null 2>&1 && we_turned_wifi_on=1
        fi
        want=1
    else
        if [ "$we_turned_wifi_on" = 1 ]; then
            log "charging stopped: switching Wi-Fi off again"
            rebornctl wifi off >/dev/null 2>&1; we_turned_wifi_on=0
        fi
        [ "$REQUIRE_CHARGING" = 1 ] && want=0 || want=1
    fi
    if [ "$want" = 1 ] && wifi_up && media_ready; then start_st; else stop_st; fi

    # Rescan the library once the folder has changed and then stayed the same for ~60 s.
    now=$(signature)
    if [ "$now" != "$seen" ]; then
        seen=$now; changed_at=$(cut -d. -f1 /proc/uptime)
    elif [ -n "$changed_at" ] && [ $(( $(cut -d. -f1 /proc/uptime) - changed_at )) -ge 60 ]; then
        log "music folder changed: rebornctl scan"
        rebornctl scan >/dev/null 2>&1 || log "rebornctl scan failed"
        changed_at=
    fi
    sleep "$INTERVAL" &
    wait $!
done
