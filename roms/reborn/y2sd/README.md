# Music sync with Syncthing

Keeps Reborn's Internal Storage in step with a music folder on your computer, using
[Syncthing](https://syncthing.net). The Y2 only **receives** (a receive-only folder): it never
changes your library.

When it runs: while the Y2 is charging (from a charger or a computer) and Wi-Fi is connected.
Reborn refuses to sleep while charging, so a sync is never cut short, and nothing runs on battery.
If a Wi-Fi network is saved in Reborn, it switches Wi-Fi on when charging starts and off again when
it stops (only if it was the one that switched it on). When the music folder has changed and then
stayed the same for a minute, it asks Reborn to rescan the library (`rebornctl scan`).
Settings: `/data/y2sd/sync/y2-sync.conf` (`REQUIRE_CHARGING`, `WIFI_ON_CHARGE`, `INTERVAL`).

Needs the y2-sdboot Reborn boot image (it starts `/data/y2sd/init.d/*`) and Internal Storage.

## Install

1. Download `syncthing-linux-arm-v<version>.tar.gz` (32-bit ARM) from
   [the releases](https://github.com/syncthing/syncthing/releases) and check it against the
   release's `sha256sum.txt.asc`. Use the same major version as your computer's Syncthing.
2. `roms/reborn/y2sd/install.sh root@10.42.0.1 syncthing-linux-arm-v2.1.7.tar.gz`: copies everything to
   `/data/y2sd/` and prints the Y2's device ID.
3. Pair it. On the Y2 (over SSH), with your computer's device ID and your music folder's ID:

   ```sh
   cd /data/y2sd/sync; H=--home=/data/y2sd/sync/home
   ./syncthing serve $H --no-browser --no-upgrade --no-restart >/dev/null 2>&1 &
   sleep 5; C="./syncthing cli $H config"
   for f in $($C folders list); do $C folders "$f" delete; done          # the generated default folder
   $C devices add --device-id <COMPUTER-ID> --name computer
   $C folders add --id <FOLDER-ID> --label Music --path /media/internal/music --type receiveonly --ignore-perms
   $C folders <FOLDER-ID> devices add --device-id <COMPUTER-ID>
   $C options uraccepted set -- -1
   kill %1
   ```

   On the computer, add the Y2's device ID and share the music folder with it.
4. Reboot the Y2 (or `/data/y2sd/init.d/S95y2-sync start`). Logs: `/data/y2sd/sync/y2-sync.log` and
   `syncthing.log`.

## Web interface

Syncthing's web interface lets you accept devices, share folders and watch progress. Reborn's
SSH server doesn't allow port forwarding, so let it listen on the network, with HTTPS and a login
(over SSH, once):

```sh
cd /data/y2sd/sync; C="./syncthing cli --home=/data/y2sd/sync/home config gui"
$C user set admin; $C password set '<a password>'; $C raw-use-tls set true; $C raw-address set 0.0.0.0:8384
kill $(cat /run/y2sd-syncthing.pid)          # the watcher starts it again within 20 s
```

Then open `https://10.42.0.1:8384` over USB, or `https://<the Y2's Wi-Fi address>:8384` from your
network (the certificate is self-signed: accept it once). It is only there while Syncthing runs,
that is while the Y2 charges with Wi-Fi up. To keep it to the USB cable only, use
`raw-address set 10.42.0.1:8384` instead.

The first sync can also run over the USB cable: Syncthing finds the computer on the USB network by
itself (start it by hand as in step 3 and leave it running).

Files you copied over MTP that aren't in your library show up in Syncthing as "locally changed
items". Don't press "Revert local changes" unless you want them deleted.
