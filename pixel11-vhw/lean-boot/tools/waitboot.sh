#!/bin/bash
export ANDROID_SERIAL=127.0.0.1:5555; t0=$(date +%s); L=/tmp/claude-1000/s/425897342529/scratchpad/work/$1.log
for i in $(seq 110); do
 sleep 3
 pgrep -x qemu-system-aar >/dev/null || { echo VM DEAD; exit 1; }
 grep -aq "Kernel panic" $L && { echo PANIC; grep -a "Kernel panic" $L | head -1; exit 1; }
 adb connect $ANDROID_SERIAL >/dev/null 2>&1
 [ "$(timeout 10 adb shell getprop sys.boot_completed 2>/dev/null)" = 1 ] && { echo "booted in $(( $(date +%s)-t0 ))s"; exit 0; }
done; echo TIMEOUT; exit 1
