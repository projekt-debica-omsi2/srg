package pl.matixi.mymonis;

import android.content.Context;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.os.SystemClock;
import android.util.Log;
import android.util.SparseArray;
import java.io.*;
import java.lang.reflect.Field;
import java.util.zip.GZIPInputStream;

/** Private starter database. Never replace the user's full offline timetable. */
public final class FastStart {
    public static final int QUICK = 10005;
    private static final String TAG = "MyBusStart";
    private static volatile boolean indexed;
    private static volatile String restored;
    public static void restore(Context ctx,int city) {
        File db=ctx.getDatabasePath("debica-rzeszow-30.db");
        indexed=city==QUICK && db.isFile();
        restored=indexed ? db.getPath() : null;
        if(indexed) Log.i(TAG,"Restored quick timetable");
    }
    public static String initialPath(String normal) {
        String path=restored;
        return path==null ? normal : path;
    }

    public static String stopSql(String sql) {
        return indexed ? sql.replace("p.lat, o.bus_stop_id, p.transport",
                "p.lat, (select bus_stop_id from odjazdy o where o.bus_stop_id=p.id limit 1), p.transport")
            .replace("left outer join (select distinct bus_stop_id from odjazdy ) o on o.bus_stop_id=p.id","") : sql;
    }

    public static boolean useQuick(Context ctx, int city, String mode) {
        if (city == QUICK) return true;
        if ("BLIND".equals(mode) || "OFFLINE".equals(mode)) return false;
        SharedPreferences p = ctx.getSharedPreferences("region-start", Context.MODE_PRIVATE);
        if (p.getBoolean("introduced",false) && ctx.getDatabasePath("schedules.db").isFile()) return false;
        p.edit().putBoolean("introduced",true).apply();
        // One-time move for new users and the local test profiles.
        return city <= 0 || city == 7 || city >= 10000 && city <= 10004;
    }

    public static SparseArray<String> comments(Object storage, int city) {
        SparseArray<String> values = new SparseArray<>();
        try {
            SQLiteDatabase db = (SQLiteDatabase)access(storage,"a").get(storage);
            try (Cursor rows = db.rawQuery("SELECT id_przystanku,komentarz FROM PRZYSTANKI_KOMENTARZE WHERE id_miasta=?",
                    new String[]{Integer.toString(city)})) {
                while (rows.moveToNext()) values.put(rows.getInt(0),rows.getString(1));
            }
        } catch (Exception ex) {
            Log.w(TAG,"Optional stop comments unavailable",ex);
        }
        return values;
    }

    public static String note(SparseArray<String> comments,int id) {
        return comments.get(id,"");
    }

    private static Field access(Object o, String name) throws Exception {
        Field f = o.getClass().getDeclaredField(name);
        f.setAccessible(true);
        return f;
    }

    private static boolean valid(File file) {
        if (!file.isFile()) return false;
        try (SQLiteDatabase db = SQLiteDatabase.openDatabase(file.getPath(), null, SQLiteDatabase.OPEN_READONLY);
             Cursor c = db.rawQuery("SELECT original FROM srg_mobile_seed WHERE EXISTS (SELECT 1 FROM kierunki) AND EXISTS (SELECT 1 FROM przystanki) AND EXISTS (SELECT 1 FROM cfg WHERE name='lTripPlaner' AND value='Y') LIMIT 1",null)) {
            return c.moveToFirst() && c.getInt(0) != 0;
        } catch (RuntimeException bad) {
            return false;
        }
    }

    // Called on the loader worker before the old PingService and CompareScheduleFile calls.
    public static synchronized boolean prepare(Context ctx, int city) throws Exception {
        long t = SystemClock.elapsedRealtime();
        boolean quick = city == QUICK;
        File full = ctx.getDatabasePath("schedules.db");
        File target = quick ? ctx.getDatabasePath("debica-rzeszow-30.db") : full;
        if (quick && !valid(target)) {
            File dir = target.getParentFile();
            if (!dir.isDirectory() && !dir.mkdirs()) throw new IOException("Nie można przygotować katalogu rozkładu");
            File tmp = File.createTempFile("mybus-", ".db.part", dir);
            try {
                try (InputStream in = new GZIPInputStream(ctx.getAssets().open("region.gz"),65536);
                     FileOutputStream out = new FileOutputStream(tmp)) {
                    byte[] data = new byte[65536];
                    for (int n; (n=in.read(data)) != -1;) out.write(data,0,n);
                    out.getFD().sync();
                }
                if (!valid(tmp) || !tmp.renameTo(target)) throw new IOException("Nie udało się przygotować rozkładu startowego");
            } finally { if (tmp.exists()) tmp.delete(); }
        }
        restore(ctx,city);
        Class<?> type = ctx.getClassLoader().loadClass("f4.c");
        synchronized (type) {
            Object storage = type.getMethod("p").invoke(null);
            Field path = access(storage,"b");
            Field handle = access(storage,"a");
            SQLiteDatabase old = (SQLiteDatabase)handle.get(storage);
            if (!target.getPath().equals(path.get(storage))) {
                if (old != null && old.isOpen()) old.close();
                access(storage,"c").setBoolean(storage,false);
                handle.set(storage,null);
                path.set(storage,target.getPath());
            }
            if (quick) {
                type.getMethod("p").invoke(null);
                if (!access(storage,"c").getBoolean(storage)) throw new IOException("Nie można otworzyć rozkładu startowego");
            }
        }
        if (quick) TechnicalSync.update(ctx);
        indexed = quick;
        Log.i(TAG,"city=" + city + " localMs=" + (SystemClock.elapsedRealtime()-t));
        return quick;
    }
}
