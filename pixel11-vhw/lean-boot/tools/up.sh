#!/bin/bash
. /tmp/claude-1000/s/425897342529/scratchpad/work/env.sh; cd $S/work
pgrep -f '^python3 .*factory-disk' | xargs -r kill; sleep 0.5
mkdir -p $S/cache
nohup python3 -B factory-disk.py --stock $S/stock $S/stock2 --cache $S/cache/factory.bin --socket $S/work/disk.sock --odm $S/odm/odm${GRAPHICS:+-$GRAPHICS}.img > disk.log 2>&1 &
for i in $(seq 60); do grep -q '^disk' disk.log && break; sleep 1; done
[ -n "$DATA" ] && [ ! -e "$DATA" ] && python3 mkdata.py $S/qemu/build/qemu-system-aarch64 $DATA $S/work/disk.sock
TAG=$1; SECS=$2; shift 2
D=${DT:-dvt}
exec python3 -B boot.py --qemu $S/qemu/build/qemu-system-aarch64 --prepared $S/parsed --stock $S/stock $S/stock2 --dtb $S/dt/lean-$D.dtb --socket $S/work/disk.sock --log $S/work/$TAG.log --seconds $SECS --fstab $S/odm/fstab.cubslab --debug ${ADB:+--adb $ADB} --console $S/work/con.sock --qmp $S/work/qmp.sock --frames /dev/shm/cubs/screen --touch $S/work/touch.sock ${DATA:+--data $DATA} ${GRAPHICS:+--graphics $GRAPHICS} "$@"
