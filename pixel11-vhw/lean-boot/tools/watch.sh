#!/bin/bash
cd /tmp/claude-1000/s/425897342529/scratchpad/work
for i in $(seq 120); do
  [ -S con.sock ] && timeout 6 python3 con.py 2 '' 2>/dev/null | grep -q 'console:/' && break
  sleep 1
done
QUIET=""; for t in libperfmgr powerhal-VendorSchedNetlinkMonitor rebalance_interrupts libc adbd servicemanager keystore2 dex2oat64 dex2oat kcmdlinectrl PackageParsing PackageSettings OverlayManager PackageManager ContextImpl FileLog NotificationManagerService.NotificationListeners ProtoLogNative KernelCpuUidClusterTimeBpfMapReader DefaultPermGrantPolicy AccessibilitySecurityPolicy ziparchive vndksupport FlagStore; do QUIET="$QUIET $t:S"; done
timeout 30 python3 con.py 2 'stty cols 1000 -echo' "logcat -v time -b main,system,crash SystemServiceManager:I ActivityManager:I ActivityTaskManager:I Watchdog:I AndroidRuntime:I vold:I bootcontrolhal:I BootReceiver:S $QUIET '*:W' &" >/dev/null
