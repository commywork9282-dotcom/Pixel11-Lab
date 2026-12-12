st() { dumpsys gfxinfo $1 | grep -E "^(Total frames|50th p|90th p)" | head -3 | tr '\n' ' '; echo; }
input keyevent 3; sleep 2
dumpsys gfxinfo com.google.android.apps.nexuslauncher reset >/dev/null
for i in 1 2 3; do input swipe 540 1800 540 600 250; sleep 2; input swipe 540 700 540 2000 250; sleep 2; done
echo -n "drawer: "; st com.google.android.apps.nexuslauncher
input keyevent 3; sleep 1
dumpsys gfxinfo com.android.systemui reset >/dev/null
for i in 1 2 3; do input swipe 540 10 540 1500 300; sleep 2; input swipe 540 2300 540 300 300; sleep 2; done
echo -n "shade: "; st com.android.systemui
