#!/bin/bash
export ANDROID_SERIAL=127.0.0.1:5555
timeout 90 adb shell 'am start -W -n com.android.settings/.Settings | grep -E "TotalTime"; sleep 4; for i in 1 2; do input swipe 540 1900 540 700 300; sleep 1; input swipe 540 700 540 1900 300; sleep 1; done; dumpsys gfxinfo com.android.settings reset >/dev/null; for i in 1 2 3 4; do input swipe 540 1900 540 700 400; sleep 1; input swipe 540 700 540 1900 400; sleep 1; done; dumpsys gfxinfo com.android.settings | grep -E "Pipeline|Total frames|50th|90th" | head -8'
