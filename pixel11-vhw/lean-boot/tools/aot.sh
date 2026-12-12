#!/system/bin/sh
c() { t0=$(date +%s); r=$(cmd package compile -m $1 -f -p PRIORITY_INTERACTIVE_FAST $2 2>&1 | tail -1); echo "$2 $1: $r $(( $(date +%s) - t0 ))s"; }
for p in com.android.settings com.google.android.inputmethod.latin com.google.android.apps.nexuslauncher; do c speed $p; done
for p in com.google.android.gms com.google.android.googlequicksearchbox; do c speed-profile $p; done
for p in com.google.android.settings.intelligence com.google.android.permissioncontroller com.google.android.providers.media.module com.google.android.networkstack com.google.android.as com.google.android.as.oss com.google.android.apps.wellbeing com.google.android.apps.wallpaper com.google.android.packageinstaller com.google.pixel.livewallpaper com.google.android.setupwizard com.google.android.pixel.setupwizard com.google.android.documentsui com.google.android.deskclock com.google.android.calculator com.google.android.dialer com.google.android.contacts com.android.phone com.google.android.apps.messaging com.google.android.apps.photos com.android.chrome; do c speed $p; done
echo AOT-DONE
