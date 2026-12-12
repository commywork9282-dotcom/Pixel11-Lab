#!/bin/bash
cd /tmp/claude-1000/s/425897342529/scratchpad/work
end=$((SECONDS+$2))
while [ $SECONDS -lt $end ]; do
  grep -aqE "$3" $1.log 2>/dev/null && { echo "== matched"; exit; }
  pgrep -x qemu-system-aar >/dev/null || { echo "== GUEST IS GONE"; tail -2 $1.log | cut -c1-160; exit; }
  sleep 2
done
echo "== still running, time is up"
