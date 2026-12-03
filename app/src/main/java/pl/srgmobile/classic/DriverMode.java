package pl.srgmobile.classic;

import android.app.Activity;
import android.app.ActivityManager;
import android.app.AutomaticZenRule;
import android.app.NotificationManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import android.provider.Settings;
import android.service.notification.ZenPolicy;
import android.webkit.JavascriptInterface;
import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsCompat;
import androidx.core.view.WindowInsetsControllerCompat;
import org.json.JSONObject;

/** Optional foreground driver UI; never changes the user's manual DND policy. */
final class DriverMode {
    private final Activity activity;
    private final SharedPreferences prefs;
    private final NotificationManager notifications;
    private boolean foreground;
    private String error = "";

    DriverMode(Activity activity) {
        this.activity = activity;
        prefs = activity.getSharedPreferences("driver-mode", Context.MODE_PRIVATE);
        notifications = activity.getSystemService(NotificationManager.class);
        DriverModeConditionService.setActive(activity, false);
    }

    private boolean enabled() { return prefs.getBoolean("enabled", false); }
    private boolean access() { return notifications != null && notifications.isNotificationPolicyAccessGranted(); }
    private boolean pinned() {
        return activity.getSystemService(ActivityManager.class).getLockTaskModeState()
            != ActivityManager.LOCK_TASK_MODE_NONE;
    }

    void resume() { foreground = true; apply(); }
    void pause() { foreground = false; DriverModeConditionService.setActive(activity, false); }
    void focus(boolean hasFocus) { if (hasFocus && enabled()) fullscreen(true); }

    private void fullscreen(boolean value) {
        WindowInsetsControllerCompat controller = WindowCompat.getInsetsController(
            activity.getWindow(), activity.getWindow().getDecorView());
        if (value) {
            controller.setSystemBarsBehavior(WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            controller.hide(WindowInsetsCompat.Type.systemBars());
        } else controller.show(WindowInsetsCompat.Type.systemBars());
    }

    private void apply() {
        fullscreen(enabled() && foreground);
        if (!enabled() || !foreground || !prefs.getBoolean("quiet", true) || !access() || Build.VERSION.SDK_INT < 29) {
            DriverModeConditionService.setActive(activity, false);
            return;
        }
        try {
            String id = prefs.getString("rule", "");
            AutomaticZenRule rule = id.isEmpty() ? null : notifications.getAutomaticZenRule(id);
            if (rule == null) {
                rule = new AutomaticZenRule("SRGMobile — tryb sterownika",
                    new ComponentName(activity, DriverModeConditionService.class),
                    DriverModeConditionService.uri(activity), NotificationManager.INTERRUPTION_FILTER_PRIORITY, true);
                rule.setZenPolicy(new ZenPolicy.Builder().disallowAllSounds()
                    .allowMedia(true).allowAlarms(true).hideAllVisualEffects().build());
                id = notifications.addAutomaticZenRule(rule);
                if (id == null) throw new IllegalStateException("Android nie utworzył reguły wyciszenia");
                prefs.edit().putString("rule", id).apply();
            }
            if (!rule.isEnabled()) { error = "Reguła SRG jest wyłączona w ustawieniach Androida."; return; }
            error = "";
            DriverModeConditionService.setActive(activity, true);
        } catch (RuntimeException e) {
            DriverModeConditionService.setActive(activity, false);
            error = e.getMessage() == null ? "Brak dostępu do wyciszania" : e.getMessage();
        }
    }

    @JavascriptInterface public String state() {
        try {
            return new JSONObject().put("enabled", enabled()).put("quiet", prefs.getBoolean("quiet", true))
                .put("quietSupported", Build.VERSION.SDK_INT >= 29).put("permission", access())
                .put("quietActive", DriverModeConditionService.active).put("pinned", pinned())
                .put("error", error).toString();
        } catch (Exception e) { return "{}"; }
    }

    @JavascriptInterface public void configure(boolean value, boolean quiet) {
        prefs.edit().putBoolean("enabled", value).putBoolean("quiet", quiet).apply();
        activity.runOnUiThread(() -> {
            if (!value) {
                DriverModeConditionService.setActive(activity, false);
                unpin();
            }
            apply();
        });
    }

    @JavascriptInterface public void requestAccess() {
        activity.runOnUiThread(() -> {
            try { activity.startActivity(new Intent(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS)); }
            catch (RuntimeException e) { error = "Otwórz ręcznie ustawienia Androida: dostęp do Nie przeszkadzać."; }
        });
    }

    @JavascriptInterface public void pin() {
        activity.runOnUiThread(() -> {
            try { if (enabled()) activity.startLockTask(); }
            catch (RuntimeException e) { error = "Android nie pozwolił przypiąć aplikacji."; }
        });
    }

    @JavascriptInterface public void unpin() {
        activity.runOnUiThread(() -> {
            try { if (pinned()) activity.stopLockTask(); }
            catch (RuntimeException e) { error = "Zakończ przypięcie gestem lub przyciskami Androida."; }
        });
    }

    @JavascriptInterface public void desktop() {
        activity.runOnUiThread(() -> {
            if (pinned()) { error = "Najpierw zakończ przypięcie aplikacji."; return; }
            activity.moveTaskToBack(true);
        });
    }
}
