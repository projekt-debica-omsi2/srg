package pl.srgmobile.classic;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;
import android.util.Log;

/** Utrzymuje odbiór z modułu STOP przy wygaszonym ekranie. Działa tylko, gdy moduł został rozpoznany. */
public final class StopUsbService extends Service {
    private static final int NOTIFICATION = 8793;
    private PowerManager.WakeLock lock;

    static void run(Context context, boolean on) {
        Intent intent = new Intent(context, StopUsbService.class);
        try { if (on) context.startForegroundService(intent); else context.stopService(intent); }
        catch (RuntimeException e) {
            // Android 12+ może zabronić startu w tle; StopUsbLink ponowi go po powrocie ekranu.
            Log.w("SRG-STOP", "Service start refused: " + e.getClass().getSimpleName());
        }
    }

    @Override public void onCreate() {
        super.onCreate();
        NotificationManager notifications = getSystemService(NotificationManager.class);
        notifications.createNotificationChannel(new NotificationChannel("stop_usb", "Moduł STOP i drzwi", NotificationManager.IMPORTANCE_LOW));
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class).setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        Notification notification = new Notification.Builder(this, "stop_usb").setSmallIcon(android.R.drawable.ic_menu_info_details)
                .setContentTitle("SRGMobile - moduł STOP").setContentText("Odczyt lampki STOP i drzwi działa w tle.")
                .setContentIntent(open).setOngoing(true).build();
        try {
            if (Build.VERSION.SDK_INT >= 29) startForeground(NOTIFICATION, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE);
            else startForeground(NOTIFICATION, notification);
        } catch (RuntimeException e) {
            Log.w("SRG-STOP", "Foreground refused: " + e.getClass().getSimpleName());
            stopSelf();
            return;
        }
        lock = ((PowerManager) getSystemService(POWER_SERVICE)).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "SRGMobile:STOP");
        lock.acquire();
        // Po odtworzeniu procesu przez Android sama usługa wznawia odbiór, bez ekranu aplikacji.
        StopUsbLink.get(this);
    }

    @Override public int onStartCommand(Intent intent, int flags, int id) { return START_STICKY; }
    @Override public IBinder onBind(Intent intent) { return null; }
    @Override public void onDestroy() { if (lock != null && lock.isHeld()) lock.release(); super.onDestroy(); }
}
