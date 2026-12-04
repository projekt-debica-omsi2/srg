package pl.srgmobile.classic;
import android.app.*;
import android.content.*;
import android.os.*;

/** Keeps the driver-enabled fleet ticker running while the screen is off. */
public final class FleetSyncService extends Service {
 private PowerManager.WakeLock lock;
 @Override public void onCreate(){
  super.onCreate();
  android.content.SharedPreferences prefs=getSharedPreferences("fleet",MODE_PRIVATE);
  if(!prefs.getBoolean("enabled",false)||!prefs.contains("number")){stopSelf();return;}
  NotificationManager nm=getSystemService(NotificationManager.class);
  nm.createNotificationChannel(new NotificationChannel("fleet_sync","Udostępnianie kursu",NotificationManager.IMPORTANCE_LOW));
  PendingIntent open=PendingIntent.getActivity(this,0,new Intent(this,MainActivity.class),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
  startForeground(8793,new Notification.Builder(this,"fleet_sync").setSmallIcon(android.R.drawable.ic_menu_mylocation).setContentTitle("SRGMobile — udostępnianie kursu").setContentText("Stan kursu co 5 sekund; kontrola GPS co 15 sekund. Wyłącz udostępnianie w ustawieniach, aby zatrzymać.").setContentIntent(open).setOngoing(true).build());
  lock=((PowerManager)getSystemService(POWER_SERVICE)).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"SRGMobile:FleetSync");lock.acquire();
 }
 @Override public int onStartCommand(Intent intent,int flags,int id){return START_NOT_STICKY;}
 @Override public IBinder onBind(Intent intent){return null;}
 @Override public void onDestroy(){if(lock!=null&&lock.isHeld())lock.release();super.onDestroy();}
}
