#!/bin/bash
S=/tmp/claude-1000/s/425897342529/scratchpad
ID=$(xwininfo -root -tree 2>/dev/null | grep -F 'Pixel 11 — виртуалка' | grep -oE "0x[0-9a-f]+" | head -1)
[ -n "$ID" ] || { echo "no window"; exit 1; }
xwd -silent -id $ID -out $S/ph/w.xwd && /usr/bin/python3 -I $S/work/xwd2png.py $S/ph/w.xwd "$1"
