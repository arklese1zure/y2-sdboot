#!/bin/sh
# (re)start y2ui in the background; PID in /tmp/y2ui.pid, log in /tmp/y2ui.log
[ -f /tmp/y2ui.pid ] && kill "$(cat /tmp/y2ui.pid)" 2>/dev/null
cd /root/y2ui
nohup python3 /root/y2ui/y2ui.py > /tmp/y2ui.log 2>&1 &
echo $! > /tmp/y2ui.pid
