package pl.srgmobile.classic;

import android.content.Context;
import android.content.SharedPreferences;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicBoolean;

/** On-demand, read-only LCD requests. At most one LAN worker waits for the fleet. */
final class TransferLookup {
    private static final byte[] EMPTY = "{}".getBytes(StandardCharsets.UTF_8);
    private final AtomicBoolean busy = new AtomicBoolean();
    private volatile Entry last;
    private static final class Entry {
        final String key;
        final byte[] data;
        final long expires;
        Entry(String key, byte[] data, int ttl) {
            this.key = key;
            this.data = data;
            expires = android.os.SystemClock.elapsedRealtime() + ttl;
        }
    }

    static boolean enabled(Context context) {
        return context.getSharedPreferences("fleet", Context.MODE_PRIVATE).getBoolean("enabled", false);
    }

    byte[] read(Context context, JSONObject state) {
        if (!enabled(context) || !state.optBoolean("kursAktywny")) return EMPTY;
        JSONObject data = state.optJSONObject("przesiadka");
        JSONObject lookup = data == null ? null : data.optJSONObject("lookup");
        JSONObject actual = state.optJSONObject("aktualny");
        if (lookup == null || actual == null || actual.optString("nazwa").trim().isEmpty()) return EMPTY;
        SharedPreferences prefs = context.getSharedPreferences("fleet", Context.MODE_PRIVATE);
        String server = prefs.getString("server", "http://matixi.pl:8790");
        String stop = actual.optString("nazwa");
        String key = server + "|" + state.optString("kursId") + "|" + state.optInt("aktualnyIndeks") + "|" + stop;
        Entry cached = last;
        if (cached != null && cached.key.equals(key) && android.os.SystemClock.elapsedRealtime() < cached.expires)
            return cached.data;
        if (!busy.compareAndSet(false, true)) return "{\"pending\":true}".getBytes(StandardCharsets.UTF_8);
        HttpURLConnection conn = null;
        try {
            URL origin = new URL(server);
            if (origin.getUserInfo() != null || !("http".equals(origin.getProtocol()) || "https".equals(origin.getProtocol()))) return EMPTY;
            String path = "/api/transfers?stop=" + URLEncoder.encode(stop, "UTF-8")
                    + "&line=" + URLEncoder.encode(state.optString("linia"), "UTF-8");
            double lat = lookup.optDouble("lat"), lon = lookup.optDouble("lon");
            if (Math.abs(lat) <= 90 && Math.abs(lon) <= 180) path += "&lat=" + lat + "&lon=" + lon;
            conn = (HttpURLConnection) new URL(origin, path).openConnection();
            conn.setInstanceFollowRedirects(false);
            conn.setConnectTimeout(1500);
            conn.setReadTimeout(2500);
            if (conn.getResponseCode() != 200) throw new java.io.IOException();
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            try (InputStream input = conn.getInputStream()) {
                byte[] buf = new byte[4096];
                for (int n; (n = input.read(buf)) != -1;) {
                    if (out.size() + n > 65536) throw new java.io.IOException();
                    out.write(buf, 0, n);
                }
            }
            JSONObject response = new JSONObject(out.toString("UTF-8"));
            if (!enabled(context) || !server.equals(prefs.getString("server","http://matixi.pl:8790"))) return EMPTY;
            JSONObject result = new JSONObject().put("stop", stop).put("course",state.optString("kursId"))
                    .put("index",state.optInt("aktualnyIndeks")).put("departures",response.getJSONArray("departures"))
                    .put("partial", response.optBoolean("partial"));
            byte[] dataBytes = result.toString().getBytes(StandardCharsets.UTF_8);
            last = new Entry(key, dataBytes, 15000);
            return dataBytes;
        } catch (Exception offline) {
            last = new Entry(key, EMPTY, 5000);
            return EMPTY;
        } finally {
            if (conn != null) conn.disconnect();
            busy.set(false);
        }
    }
}
