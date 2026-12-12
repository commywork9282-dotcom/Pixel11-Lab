import android.content.Context;
import android.content.res.Configuration;
import android.content.res.Resources;
import android.content.res.TypedArray;
import android.content.res.XmlResourceParser;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.drawable.Drawable;
import java.io.FileOutputStream;
import android.os.Looper;
import android.util.JsonWriter;
import android.util.TypedValue;
import java.io.BufferedWriter;
import java.io.FileWriter;
import java.io.PrintStream;
import java.io.StringWriter;
import java.util.TreeMap;
import org.xmlpull.v1.XmlPullParser;

public class Probe {
    static Context system;

    static Context context(String pkg, boolean night) throws Exception { return context(pkg, night, false); }

    static Context context(String pkg, boolean night, boolean code) throws Exception {
        Context c = pkg.equals("android") ? system : system.createPackageContext(pkg, code ? 3 : 2 );
        Configuration f = new Configuration(c.getResources().getConfiguration());
        f.uiMode = f.uiMode & ~Configuration.UI_MODE_NIGHT_MASK | (night ? Configuration.UI_MODE_NIGHT_YES : Configuration.UI_MODE_NIGHT_NO);
        return c.createConfigurationContext(f);
    }

    interface Each { void at(int id, String type, String name) throws Exception; }

    static void each(Resources r, int pkg, String only, Each f) throws Exception {
        for (int t = 1, blank = 0; t < 256 && blank < 4; t++) {
            int miss = 0, seen = 0;
            String type = null;
            for (int e = 0; e < 65536 && miss < 4096; e++) {
                int id = pkg << 24 | t << 16 | e;
                try {
                    if (type == null) {
                        type = r.getResourceTypeName(id);
                        if (only != null && !only.contains("," + type + ",")) { seen = 1; break; }
                    }
                    f.at(id, type, r.getResourceEntryName(id));
                    miss = 0; seen++;
                } catch (Resources.NotFoundException x) { miss++; }
            }
            blank = seen == 0 ? blank + 1 : 0;
        }
    }

    static int idOf(String pkg) { return pkg.equals("android") ? 1 : 0x7f; }

    static String hex(int c) { return String.format("#%08X", c); }

    static String name(Resources r, int id) {
        try { return r.getResourcePackageName(id) + ":" + r.getResourceTypeName(id) + "/" + r.getResourceEntryName(id); }
        catch (Exception e) { return "0x" + Integer.toHexString(id); }
    }

    static final String[] UNITS = {"px", "dp", "sp", "pt", "in", "mm"};

    static String dimen(TypedValue v) {
        float f = TypedValue.complexToFloat(v.data);
        int u = v.data & 15;
        return (f == Math.rint(f) ? String.valueOf((int) f) : String.valueOf(Math.round(f * 1000) / 1000.0)) + (u < UNITS.length ? UNITS[u] : "?");
    }

    static String text(Resources r, TypedValue v) {
        if (v.type == TypedValue.TYPE_DIMENSION) return dimen(v);
        if (v.type >= TypedValue.TYPE_FIRST_COLOR_INT && v.type <= TypedValue.TYPE_LAST_COLOR_INT) return hex(v.data);
        if (v.type == TypedValue.TYPE_INT_BOOLEAN) return v.data != 0 ? "true" : "false";
        if (v.type == TypedValue.TYPE_FLOAT) return String.valueOf(Float.intBitsToFloat(v.data));
        if (v.type == TypedValue.TYPE_FRACTION) return TypedValue.complexToFloat(v.data) * 100 + "%";
        if (v.type == TypedValue.TYPE_REFERENCE || v.type == TypedValue.TYPE_ATTRIBUTE) return v.data == 0 ? "@null" : name(r, v.data);
        if (v.type == TypedValue.TYPE_STRING) return v.resourceId != 0 && String.valueOf(v.string).startsWith("res/") ? name(r, v.resourceId) : String.valueOf(v.string);
        if (v.type == TypedValue.TYPE_INT_HEX) return "0x" + Integer.toHexString(v.data);
        return v.coerceToString() == null ? "@null" : v.coerceToString().toString();
    }

    static final String NS = "http://schemas.android.com/apk/res/android";

    static String source(Resources r, int id, int depth) {
        if (depth > 8 || id == 0) return null;
        try {
            String n = name(r, id);
            if (n.startsWith("android:color/system_") || n.startsWith("android:color/materialColor")) return n.substring(14);
            TypedValue v = new TypedValue();
            r.getValue(id, v, false);
            if (v.type == TypedValue.TYPE_REFERENCE) return source(r, v.data, depth + 1);
            if (v.type != TypedValue.TYPE_STRING || !String.valueOf(v.string).endsWith(".xml")) return null;
            String got = null;
            try (XmlResourceParser p = r.getXml(id)) {
                for (int e = p.next(); e != XmlPullParser.END_DOCUMENT; e = p.next()) {
                    if (e != XmlPullParser.START_TAG || !p.getName().equals("item")) continue;
                    String c = p.getAttributeValue(NS, "color");
                    String in = c != null && c.startsWith("?") ? c : source(r, p.getAttributeResourceValue(NS, "color", 0), depth + 1);
                    if (in == null) { got = null; continue; }
                    float a = p.getAttributeFloatValue(NS, "alpha", 1), l = p.getAttributeFloatValue(NS, "lStar", -1);
                    got = in + (a < 1 ? "*" + a : "") + (l >= 0 ? "~" + l : "");
                    if (got.startsWith("?") && Character.isDigit(got.charAt(1))) {
                        String num = in.substring(1);
                        got = got.replace(in, "?" + name(r, Integer.parseInt(num)).replace(":attr/", ":"));
                    }
                }
            }
            return got;
        } catch (Exception e) { return null; }
    }

    static void values(JsonWriter w, String pkg) throws Exception {
        Resources day = context(pkg, false).getResources(), night = context(pkg, true).getResources();
        TreeMap<String, TreeMap<String, String[]>> all = new TreeMap<>();
        TypedValue v = new TypedValue(), n = new TypedValue();
        each(day, idOf(pkg), ",color,dimen,integer,bool,fraction,item,", (id, type, nm) -> {
            String a, b = null, da = null, db = null;
            try {
                if (type.equals("color")) {
                    a = hex(day.getColorStateList(id, null).getDefaultColor());
                    b = hex(night.getColorStateList(id, null).getDefaultColor());
                    if (!pkg.equals("android") || !(nm.startsWith("system_") || nm.startsWith("materialColor"))) { da = source(day, id, 0); db = source(night, id, 0); }
                } else {
                    day.getValue(id, v, true); a = text(day, v);
                    night.getValue(id, n, true); b = text(night, n);
                }
            } catch (Exception e) { return; }
            all.computeIfAbsent(type, k -> new TreeMap<>()).put(nm, new String[] {a, b, da, db});
        });
        w.name(pkg).beginObject();
        for (String type : all.keySet()) {
            w.name(type).beginObject();
            for (String nm : all.get(type).keySet()) {
                String[] p = all.get(type).get(nm);
                w.name(nm);
                if (p[0].equals(p[1]) && p[2] == null && p[3] == null) w.value(p[0]);
                else {
                    w.beginObject().name("day").value(p[0]).name("night").value(p[1]);
                    if (p[2] != null) w.name("day_from").value(p[2]);
                    if (p[3] != null) w.name("night_from").value(p[3]);
                    w.endObject();
                }
            }
            w.endObject();
        }
        w.endObject();
        w.flush();
    }

    static int find(Resources r, String pkg, String type, String nm) {
        String p = pkg;
        if (nm.contains(":")) { p = nm.substring(0, nm.indexOf(':')); nm = nm.substring(nm.indexOf(':') + 1); }
        if (nm.contains("/")) { type = nm.substring(0, nm.indexOf('/')); nm = nm.substring(nm.indexOf('/') + 1); }
        int id = r.getIdentifier(nm, type, p);
        if (id == 0) id = r.getIdentifier(nm.replace('.', '_'), type, p);
        return id;
    }

    static int[] attrs(Resources r, String pkg) throws Exception {
        java.util.ArrayList<Integer> ids = new java.util.ArrayList<>();
        each(r, 1, ",attr,", (id, t, n) -> ids.add(id));
        if (!pkg.equals("android")) each(r, 0x7f, ",attr,", (id, t, n) -> ids.add(id));
        int[] a = new int[ids.size()];
        for (int i = 0; i < a.length; i++) a[i] = ids.get(i);
        java.util.Arrays.sort(a);
        return a;
    }

    static void style(JsonWriter w, String pkg, String themeName, String[] names, int from) throws Exception {
        for (int m = 0; m < 2; m++) {
            Context c = context(pkg, m == 1);
            Resources r = c.getResources();
            int[] a = attrs(r, pkg);
            Resources.Theme t = r.newTheme();
            int th = themeName == null ? 0 : find(r, pkg, "style", themeName);
            if (th != 0) t.applyStyle(th, true);
            w.name(m == 0 ? "day" : "night").beginObject();
            for (int i = from; i < names.length; i++) {
                int id = find(r, pkg, "style", names[i]);
                w.name(names[i]);
                if (id == 0) { w.value("no such style"); continue; }
                w.beginObject();
                TypedArray x = t.obtainStyledAttributes(id, a);
                TypedArray bare = t.obtainStyledAttributes(a);
                for (int k = 0; k < a.length; k++) {
                    if (!x.hasValue(k)) continue;
                    String s = text(r, x.peekValue(k));
                    if (bare.hasValue(k) && s.equals(text(r, bare.peekValue(k)))) continue;
                    w.name(name(r, a[k]).replace(":attr/", ":").replaceFirst("^" + pkg + ":", "")).value(s);
                }
                w.endObject();
            }
            w.endObject();
        }
    }

    static void theme(JsonWriter w, String pkg, String nm) throws Exception {
        for (int m = 0; m < 2; m++) {
            Resources r = context(pkg, m == 1).getResources();
            int id = find(r, pkg, "style", nm);
            w.name(m == 0 ? "day" : "night").beginObject();
            if (id != 0) {
                Resources.Theme t = r.newTheme();
                t.applyStyle(id, true);
                TypedValue v = new TypedValue();
                for (int a : attrs(r, pkg))
                    if (t.resolveAttribute(a, v, true)) w.name(name(r, a).replace(":attr/", ":").replaceFirst("^" + pkg + ":", "")).value(text(r, v));
            }
            w.endObject();
        }
    }

    static void xml(JsonWriter w, String pkg, String[] names, int from) throws Exception {
        Resources r = context(pkg, true).getResources();
        for (int i = from; i < names.length; i++) {
            int id = find(r, pkg, "layout", names[i]);
            w.name(names[i]);
            if (id == 0) { w.value("no such resource"); continue; }
            StringBuilder s = new StringBuilder();
            try (XmlResourceParser p = r.getXml(id)) {
                int depth = 0;
                for (int e = p.next(); e != XmlPullParser.END_DOCUMENT; e = p.next()) {
                    if (e == XmlPullParser.START_TAG) {
                        for (int k = 0; k < depth; k++) s.append("  ");
                        s.append('<').append(p.getName());
                        for (int k = 0; k < p.getAttributeCount(); k++) {
                            String val = p.getAttributeValue(k);
                            if (val.startsWith("@") && val.length() > 1 && Character.isDigit(val.charAt(1))) {
                                int ref = Integer.parseInt(val.substring(1));
                                val = ref == 0 ? "@null" : "@" + name(r, ref);
                                TypedValue v = new TypedValue();
                                try {
                                    r.getValue(ref, v, true);
                                    String q = text(r, v);
                                    if (!val.endsWith(q)) val += " = " + q;
                                } catch (Exception x) { }
                            } else if (val.startsWith("?") && val.length() > 1 && Character.isDigit(val.charAt(1))) val = "?" + name(r, Integer.parseInt(val.substring(1)));
                            s.append(' ').append(p.getAttributeName(k)).append("=\"").append(val).append('"');
                        }
                        s.append(">\n");
                        depth++;
                    } else if (e == XmlPullParser.END_TAG) depth--;
                }
                w.value(s.toString());
            } catch (Exception x) { w.value(x.toString()); }
        }
    }

    static final String[] STATE_NAMES = {"pressed", "checked", "selected", "activated", "focused", "hovered", "disabled"};
    static final int[] STATE_ATTRS = {android.R.attr.state_pressed, android.R.attr.state_checked, android.R.attr.state_selected,
            android.R.attr.state_activated, android.R.attr.state_focused, android.R.attr.state_hovered, 0};

    static void draw(JsonWriter w, String pkg, String dir, boolean night, int px, String states, String[] names, int from) throws Exception {
        Context c = context(pkg, night, true);
        Resources r = c.getResources();
        if (!pkg.equals("android")) {
            try {
                Class<?> di = Class.forName("android.graphics.drawable.DrawableInflater");
                java.lang.reflect.Field f = Resources.class.getDeclaredField("mDrawableInflater");
                f.setAccessible(true);
                f.set(r, di.getConstructor(Resources.class, ClassLoader.class).newInstance(r, c.getClassLoader()));
            } catch (Throwable x) { System.err.println("app classes: " + x); }
        }
        Resources.Theme t = r.newTheme();
        int th = pkg.equals("android") ? 0 : c.getApplicationInfo().theme;
        t.applyStyle(th != 0 ? th : android.R.style.Theme_DeviceDefault_DayNight, true);
        java.util.ArrayList<Integer> st = new java.util.ArrayList<>();
        boolean enabled = true;
        for (String s : states.split(",")) {
            for (int k = 0; k < STATE_NAMES.length; k++)
                if (STATE_NAMES[k].equals(s)) { if (STATE_ATTRS[k] == 0) enabled = false; else st.add(STATE_ATTRS[k]); }
        }
        if (enabled) st.add(android.R.attr.state_enabled);
        int[] set = new int[st.size()];
        for (int k = 0; k < set.length; k++) set[k] = st.get(k);
        for (int i = from; i < names.length; i++) {
            String n = names[i];
            w.name(n).beginObject();
            try {
                Drawable d;
                if (n.startsWith("app:")) d = system.getPackageManager().getApplicationIcon(n.substring(4));
                else {
                    int id = find(r, pkg, "drawable", n);
                    if (id == 0) { w.name("error").value("no such drawable").endObject(); continue; }
                    d = r.getDrawable(id, t);
                }
                d = d.mutate();
                d.setState(set);
                float dp = r.getDisplayMetrics().density;
                int iw = d.getIntrinsicWidth(), ih = d.getIntrinsicHeight();
                w.name("class").value(d.getClass().getName());
                if (iw > 0) w.name("width_dp").value(iw / dp);
                if (ih > 0) w.name("height_dp").value(ih / dp);
                int bw = px, bh = px;
                if (iw > 0 && ih > 0) { if (iw >= ih) bh = Math.max(1, Math.round(px * (float) ih / iw)); else bw = Math.max(1, Math.round(px * (float) iw / ih)); }
                Bitmap b = Bitmap.createBitmap(bw, bh, Bitmap.Config.ARGB_8888);
                Canvas cv = new Canvas(b);
                if (iw > 0 && ih > 0) { cv.scale(bw / (float) iw, bh / (float) ih); d.setBounds(0, 0, iw, ih); }
                else d.setBounds(0, 0, bw, bh);
                d.draw(cv);
                String f = dir + "/" + i + ".png";
                try (FileOutputStream o = new FileOutputStream(f)) { b.compress(Bitmap.CompressFormat.PNG, 100, o); }
                w.name("file").value(f);
            } catch (Exception x) {
                String why = x.toString();
                for (Throwable k = x.getCause(); k != null; k = k.getCause()) why += "; " + k;
                w.name("error").value(why);
            }
            w.endObject();
        }
    }

    static void systemOverlays() {
        String list = System.getenv("PD_FW_OVERLAYS");
        if (list == null || list.isEmpty()) return;
        try {
            Class<?> am = Class.forName("android.content.res.AssetManager"), apk = Class.forName("android.content.res.ApkAssets");
            Object sys = am.getMethod("getSystem").invoke(null);
            java.util.ArrayList<Object> all = new java.util.ArrayList<>(java.util.Arrays.asList((Object[]) am.getMethod("getApkAssets").invoke(sys)));
            int base = all.size();
            int flag = apk.getField("PROPERTY_SYSTEM").getInt(null);
            java.lang.reflect.Method load = apk.getMethod("loadOverlayFromPath", String.class, int.class);
            for (String p : list.split(":")) {
                Throwable why = null;
                for (String idmap : new String[] {"/data/resource-cache/" + p.substring(1).replace('/', '@') + "@idmap", p.replaceFirst("\\.frro$", ".idmap")}) {
                    try { all.add(load.invoke(null, idmap, flag)); why = null; break; } catch (Throwable x) { why = x.getCause() != null ? x.getCause() : x; }
                }
                if (why != null) System.err.println("overlay " + p + ": " + why);
            }
            Object arr = java.lang.reflect.Array.newInstance(apk, all.size());
            for (int i = 0; i < all.size(); i++) java.lang.reflect.Array.set(arr, i, all.get(i));
            java.lang.reflect.Field f = am.getDeclaredField("sSystemApkAssets");
            f.setAccessible(true);
            f.set(null, arr);
            java.lang.reflect.Field g = am.getDeclaredField("sSystemApkAssetsSet");
            g.setAccessible(true);
            g.set(null, new android.util.ArraySet<>(all));
            java.lang.reflect.Method set = am.getDeclaredMethod("setApkAssets", arr.getClass(), boolean.class);
            set.setAccessible(true);
            set.invoke(sys, arr, true);
            System.err.println("framework overlays: " + base + " base, " + (all.size() - base) + " added");
        } catch (Throwable x) { System.err.println("framework overlays: " + x); }
    }

    public static void main(String[] a) throws Exception {
        Looper.prepareMainLooper();
        systemOverlays();
        Object thread = Class.forName("android.app.ActivityThread").getMethod("systemMain").invoke(null);
        system = (Context) thread.getClass().getMethod("getSystemContext").invoke(thread);
        JsonWriter w = new JsonWriter(new BufferedWriter(new FileWriter(a[1])));
        w.setIndent(" ");
        w.beginObject();
        switch (a[0]) {
            case "values": for (int i = 2; i < a.length; i++) values(w, a[i]); break;
            case "style": style(w, a[2], a[3].equals("-") ? null : a[3], a, 4); break;
            case "theme": theme(w, a[2], a[3]); break;
            case "xml": xml(w, a[2], a, 3); break;
            case "draw": draw(w, a[2], a[3], a[4].equals("night"), Integer.parseInt(a[5]), a[6], a, 7); break;
            case "names":
                w.name(a[3]).beginArray();
                each(context(a[2], true).getResources(), idOf(a[2]), "," + a[3] + ",", (id, t, n) -> w.value(n));
                w.endArray();
                break;
        }
        w.endObject();
        w.close();
        System.out.println("ok");
        System.exit(0);
    }
}
