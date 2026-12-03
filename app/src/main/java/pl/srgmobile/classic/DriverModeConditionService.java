package pl.srgmobile.classic;

import android.content.ComponentName;
import android.content.Context;
import android.net.Uri;
import android.service.notification.Condition;
import android.service.notification.ConditionProviderService;

/** App-owned DND condition. A restarted process starts inactive, never with a stale lease. */
public final class DriverModeConditionService extends ConditionProviderService {
    private static volatile DriverModeConditionService instance;
    private static volatile boolean requested;
    static volatile boolean active;

    static Uri uri(Context context) {
        return Uri.parse("condition://" + context.getPackageName() + "/driver-foreground");
    }

    static void setActive(Context context, boolean value) {
        requested = value;
        if (instance != null) instance.publish();
        else if (value) requestRebind(new ComponentName(context, DriverModeConditionService.class));
        if (!value) active = false;
    }

    private void publish() {
        try {
            notifyCondition(new Condition(uri(this), "SRGMobile na pierwszym planie",
                requested ? Condition.STATE_TRUE : Condition.STATE_FALSE));
            active = requested;
        } catch (RuntimeException ignored) { active = false; }
    }

    @Override public void onConnected() { instance = this; publish(); }
    @Override public void onSubscribe(Uri id) { if (uri(this).equals(id)) publish(); }
    @Override public void onUnsubscribe(Uri id) { active = false; }
    @Override public void onDestroy() {
        if (instance == this) instance = null;
        active = false;
        super.onDestroy();
    }
}
