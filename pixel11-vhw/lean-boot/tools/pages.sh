for a in $PAGES; do
 echo "$a $(am start -W -a android.settings.$a 2>&1 | grep -E 'TotalTime|Error' | head -1) $(sleep 3; dumpsys window 2>/dev/null | grep mCurrentFocus | head -1 | sed 's/.*u0 //')"; done
input keyevent 3
logcat -d -b events | grep -E "am_crash|am_anr" | cut -c1-230
