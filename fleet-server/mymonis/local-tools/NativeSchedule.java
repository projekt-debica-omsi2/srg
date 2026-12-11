package pl.matixi.mymonis;

import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.os.AsyncTask;
import java.io.*;
import java.lang.reflect.*;
import java.net.*;
import java.util.Properties;
import java.util.regex.*;
import java.util.zip.*;

/** Timetable transfers use bounded buffers and keep the previous database until validation. */
public final class NativeSchedule {
    public interface Progress { void update(int phase, int percent) throws Exception; boolean cancelled(); }
    private static Field field(Object object, String name) throws Exception {
        Class<?> type = object.getClass();
        while (type != null) {
            try { Field f = type.getDeclaredField(name); f.setAccessible(true); return f; }
            catch (NoSuchFieldException e) { type = type.getSuperclass(); }
        }
        throw new NoSuchFieldException(name);
    }
    private static long number(String value, long fallback) {
        try { return Long.parseLong(value); } catch (Exception e) { return fallback; }
    }
    private static Properties metadata(File file) throws IOException {
        Properties result = new Properties();
        if (file.isFile()) { FileInputStream in = new FileInputStream(file); try { result.load(in); } finally { in.close(); } }
        return result;
    }
    private static void save(File file, Properties data) throws IOException {
        File temp = new File(file.getPath() + ".tmp");
        FileOutputStream out = new FileOutputStream(temp);
        try { data.store(out, "SRG timetable transfer"); out.getFD().sync(); } finally { out.close(); }
        if (!temp.renameTo(file)) throw new IOException("Nie zapisano stanu pobierania");
    }
    public static File download(String address, File part, File meta, Progress progress) throws Exception {
        IOException last = null;
        for (int attempt = 0; attempt < 3; attempt++) {
            HttpURLConnection connection = null;
            try {
                Properties old = metadata(meta);
                if (!address.equals(old.getProperty("url"))) { if (part.exists() && !part.delete()) throw new IOException("Nie usunięto starej części RJ"); old.clear(); }
                long offset = part.length();
                String previousTag = old.getProperty("etag", "");
                connection = (HttpURLConnection)new URL(address).openConnection();
                connection.setConnectTimeout(15000); connection.setReadTimeout(30000);
                connection.setRequestProperty("Accept-Encoding", "identity");
                if (offset > 0 && previousTag.startsWith("\"")) {
                    connection.setRequestProperty("Range", "bytes=" + offset + "-");
                    connection.setRequestProperty("If-Range", previousTag);
                }
                int status = connection.getResponseCode();
                String tag = connection.getHeaderField("ETag"); if (tag == null) tag = "";
                if (status == 416 && tag.equals(previousTag) && offset > 0 && offset == number(old.getProperty("total"), -1)) {
                    progress.update(3, 100); return part;
                }
                if (status != 200 && status != 206) throw new IOException("Serwer RJ: HTTP " + status);
                long total;
                if (status == 206) {
                    Matcher range = Pattern.compile("bytes (\\d+)-(\\d+)/(\\d+)").matcher(String.valueOf(connection.getHeaderField("Content-Range")));
                    if (!range.matches() || number(range.group(1), -1) != offset || !tag.equals(previousTag)) {
                        if (part.exists()) part.delete(); meta.delete(); throw new IOException("Zmieniła się wersja RJ; ponawianie");
                    }
                    total = number(range.group(3), -1);
                } else {
                    offset = 0;
                    FileOutputStream reset = new FileOutputStream(part, false); reset.close();
                    total = number(connection.getHeaderField("Content-Length"), -1);
                }
                long inflated = number(connection.getHeaderField("X-Uncompressed-Length"), 0);
                long needed = Math.max(0, total - offset) + inflated + 16L * 1024 * 1024;
                if (part.getParentFile().getUsableSpace() < needed) throw new IOException("Za mało miejsca na RJ. Potrzeba " + (needed / 1048576 + 1) + " MB wolnego miejsca");
                Properties state = new Properties(); state.setProperty("url", address); state.setProperty("etag", tag); state.setProperty("total", String.valueOf(total)); save(meta, state);
                InputStream in = connection.getInputStream();
                FileOutputStream out = new FileOutputStream(part, status == 206);
                long count = offset, lastUpdate = 0; int previousPercent = -1;
                try {
                    byte[] buffer = new byte[65536]; int read;
                    while ((read = in.read(buffer)) != -1) {
                        if (progress.cancelled()) throw new InterruptedIOException("Pobieranie wstrzymane");
                        out.write(buffer, 0, read); count += read;
                        int percent = total > 0 ? (int)Math.min(99, count * 100 / total) : 0;
                        long now = System.currentTimeMillis();
                        if (percent != previousPercent && now - lastUpdate >= 250) { progress.update(3, percent); previousPercent = percent; lastUpdate = now; }
                    }
                    out.getFD().sync();
                } finally { try { out.close(); } finally { in.close(); } }
                if (total >= 0 && count != total) throw new EOFException("Połączenie przerwane; część RJ zachowana");
                progress.update(3, 100); return part;
            } catch (IOException e) {
                last = e;
                if (e instanceof InterruptedIOException && progress.cancelled()) throw e;
                if (e.getMessage() != null && e.getMessage().startsWith("Za mało miejsca")) throw e;
            } finally { if (connection != null) connection.disconnect(); }
        }
        throw last;
    }
    public static void inflate(File compressed, File output, Progress progress) throws Exception {
        RandomAccessFile trailer = new RandomAccessFile(compressed, "r"); long expected = 0;
        try {
            if (trailer.length() < 18) throw new IOException("Niepełny plik RJ");
            trailer.seek(trailer.length() - 4);
            for (int i = 0; i < 4; i++) expected |= ((long)trailer.readUnsignedByte()) << (8 * i);
        } finally { trailer.close(); }
        if (output.getParentFile().getUsableSpace() < expected + 16L * 1024 * 1024) throw new IOException("Za mało miejsca do rozpakowania RJ");
        progress.update(4, 0);
        GZIPInputStream in = new GZIPInputStream(new FileInputStream(compressed), 65536);
        FileOutputStream out = new FileOutputStream(output); long written = 0;
        try {
            byte[] buffer = new byte[65536]; int count;
            while ((count = in.read(buffer)) != -1) {
                if (progress.cancelled()) throw new InterruptedIOException("Instalowanie wstrzymane");
                out.write(buffer, 0, count); written += count;
            }
            out.getFD().sync();
        } finally { try { out.close(); } finally { in.close(); } }
        if (written != expected) throw new IOException("Niepełna baza RJ");
        FileInputStream header = new FileInputStream(output); byte[] signature = new byte[16];
        try { if (header.read(signature) != 16 || !"SQLite format 3\u0000".equals(new String(signature, "US-ASCII"))) throw new IOException("Plik nie jest bazą RJ"); }
        finally { header.close(); }
    }
    public static synchronized void install(final Context context, final Object task, final boolean showProgress) throws Exception {
        ClassLoader loader = context.getClassLoader();
        Object transport = loader.loadClass("g4.e").getMethod("u", Context.class).invoke(null, context);
        String base = (String)field(transport, "c").get(transport);
        String address = base.replaceAll("/+$", "") + "/GetScheduleFile";
        Object storage = loader.loadClass("f4.c").getMethod("p").invoke(null);
        File target = new File((String)field(storage, "b").get(storage));
        File part = new File(target.getPath() + ".srg-part");
        File meta = new File(target.getPath() + ".srg-meta");
        File incoming = new File(target.getPath() + ".srg-new");
        if (incoming.exists() && !incoming.delete()) throw new IOException("Nie usunięto niepełnej instalacji RJ");
        Progress progress = new Progress() {
            public boolean cancelled() { return task instanceof AsyncTask && ((AsyncTask)task).isCancelled(); }
            public void update(int phase, int percent) throws Exception {
                if (!showProgress) return;
                Method publish = AsyncTask.class.getDeclaredMethod("publishProgress", Object[].class); publish.setAccessible(true);
                publish.invoke(task, new Object[]{phase == 4 ? new Integer[]{4} : new Integer[]{3, percent}});
            }
        };
        try {
            download(address, part, meta, progress);
            inflate(part, incoming, progress);
            SQLiteDatabase check = SQLiteDatabase.openDatabase(incoming.getPath(), null, SQLiteDatabase.OPEN_READONLY);
            try {
                Cursor c = check.rawQuery("PRAGMA quick_check(1)", null);
                try { if (!c.moveToFirst() || !"ok".equals(c.getString(0))) throw new IOException("Baza RJ jest uszkodzona"); } finally { c.close(); }
                c = check.rawQuery("SELECT id_wersja,generacja FROM wersje LIMIT 1", null);
                try { if (!c.moveToFirst()) throw new IOException("Brak wersji RJ"); } finally { c.close(); }
            } finally { check.close(); }
            SQLiteDatabase current = (SQLiteDatabase)field(storage, "a").get(storage);
            if (current != null) current.close();
            field(storage, "c").setBoolean(storage, false);
            if (!incoming.renameTo(target)) throw new IOException("Nie zainstalowano RJ; poprzednia baza zachowana");
            part.delete(); meta.delete();
        } catch (ZipException e) { part.delete(); meta.delete(); throw new IOException("Uszkodzone pobranie RJ; pobierz ponownie", e); }
        finally { if (incoming.exists()) incoming.delete(); }
    }
}
