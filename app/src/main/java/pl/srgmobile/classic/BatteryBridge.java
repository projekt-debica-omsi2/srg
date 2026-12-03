package pl.srgmobile.classic;

import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.BatteryManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;
import org.json.JSONObject;

/** Local system battery readings, no Google services, network or extra permissions. */
final class BatteryBridge implements AutoCloseable {
    private final Activity activity;
    private final WebView web;
    private volatile String value = "{\"present\":false}";
    private boolean registered;
    private final BroadcastReceiver receiver = new BroadcastReceiver() {
        @Override public void onReceive(Context context, Intent intent) {
            update(intent);
            if (!activity.isFinishing()) web.evaluateJavascript(
                "window.dispatchEvent(new Event('srg-battery'))", null);
        }
    };

    BatteryBridge(Activity activity, WebView web) {
        this.activity = activity;
        this.web = web;
        try {
            Intent initial = activity.registerReceiver(receiver, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            registered = true;
            if (initial != null) update(initial);
        } catch (RuntimeException ignored) { }
    }

    static int percent(int level, int scale) {
        if (level < 0 || scale <= 0) return -1;
        return (int)Math.max(0, Math.min(100, Math.round(100.0 * level / scale)));
    }

    private void update(Intent intent) {
        if (intent == null || !Intent.ACTION_BATTERY_CHANGED.equals(intent.getAction())) return;
        int level = percent(intent.getIntExtra(BatteryManager.EXTRA_LEVEL, -1),
            intent.getIntExtra(BatteryManager.EXTRA_SCALE, -1));
        int status = intent.getIntExtra(BatteryManager.EXTRA_STATUS, BatteryManager.BATTERY_STATUS_UNKNOWN);
        try {
            value = new JSONObject().put("present", intent.getBooleanExtra(BatteryManager.EXTRA_PRESENT, false) && level >= 0)
                .put("level", level).put("charging", status == BatteryManager.BATTERY_STATUS_CHARGING)
                .put("plugged", intent.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0)
                .put("full", status == BatteryManager.BATTERY_STATUS_FULL).toString();
        } catch (Exception ignored) { }
    }

    @JavascriptInterface public String state() { return value; }

    @Override public void close() {
        if (registered) {
            try { activity.unregisterReceiver(receiver); } catch (RuntimeException ignored) { }
            registered = false;
        }
    }
}
