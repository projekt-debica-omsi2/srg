package pl.srgmobile.classic;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** System notification for the application's own update catalogue. */
public final class UpdateNotification extends BroadcastReceiver {
    static final String OPEN = "pl.srgmobile.classic.OPEN_UPDATE";
    private static final String CHANNEL = "app_updates";
    private static final int ID = 8794;

    static void cancel(Context context){
        context.getSystemService(NotificationManager.class).cancel(ID);
    }

    static void show(Context context, String version) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel(CHANNEL, "Aktualizacje SRGMobile",
                NotificationManager.IMPORTANCE_DEFAULT));
        if (!manager.areNotificationsEnabled()) return;
        if (version.equals(context.getSharedPreferences("updates", 0).getString("dismissedVersion", ""))) return;
        int flags = PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT;
        PendingIntent open = PendingIntent.getActivity(context, ID,
                new Intent(context, MainActivity.class).setAction(OPEN)
                        .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP), flags);
        PendingIntent dismiss = PendingIntent.getBroadcast(context, ID,
                new Intent(context, UpdateNotification.class).putExtra("version", version), flags);
        manager.notify(ID, new Notification.Builder(context, CHANNEL)
                .setSmallIcon(android.R.drawable.stat_sys_download)
                .setContentTitle("Dostępna aktualizacja SRGMobile")
                .setContentText(version)
                .setContentIntent(open)
                .setDeleteIntent(dismiss)
                .setOnlyAlertOnce(true)
                .setAutoCancel(true)
                .addAction(new Notification.Action.Builder(null, "Aktualizuj", open).build())
                .addAction(new Notification.Action.Builder(null, "Odrzuć", dismiss).build())
                .build());
    }

    @Override public void onReceive(Context context, Intent intent) {
        String version = intent.getStringExtra("version");
        if (version != null) context.getSharedPreferences("updates", 0).edit().putString("dismissedVersion", version).apply();
        cancel(context);
    }
}
