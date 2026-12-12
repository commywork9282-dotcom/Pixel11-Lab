pm list packages --user 0 | grep -qx package:com.android.pixeldisplayservice && cmd package uninstall --user 0 com.android.pixeldisplayservice
cmd battery set ac 1
cmd battery set status 2
cmd battery set level 100
cmd battery set present 1
cmd device_config put activity_manager use_compaction false
settings put global bluetooth_on 0
CLASSPATH=/odm/etc/lab-awake.dex exec app_process /system/bin --nice-name=lab-awake Awake
