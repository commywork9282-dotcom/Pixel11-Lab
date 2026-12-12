import android.content.Context;
import android.os.Looper;
import android.os.PowerManager;

public class Awake {
    public static void main(String[] a) throws Exception {
        Looper.prepareMainLooper();
        Object thread = Class.forName("android.app.ActivityThread").getMethod("systemMain").invoke(null);
        Context c = (Context) thread.getClass().getMethod("getSystemContext").invoke(thread);
        PowerManager.WakeLock w = ((PowerManager) c.getSystemService("power")).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "lab:awake");
        w.acquire();
        System.out.println("held " + w.isHeld());
        Looper.loop();
    }
}
