package pl.srgmobile.classic;
import android.app.*;
import android.content.*;
import android.os.*;
import android.Manifest;
import android.content.pm.PackageManager;
import android.location.*;

/** Owns satellite updates independently of Activity/WebView timers. */
public final class CourseGpsService extends Service implements LocationListener {
 private static volatile Location latest;
 private PowerManager.WakeLock lock;
 private LocationManager gps;
 private final Handler handler=new Handler(Looper.getMainLooper());
 private CancellationSignal probe;
 private long lastAttempt=-1;
 private boolean registered;
 static Location latestFix(){Location value=latest;return value==null?null:new Location(value);}
 private boolean allowed(){return getSharedPreferences("gps-control",MODE_PRIVATE).getBoolean("enabled",false)&&checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)==PackageManager.PERMISSION_GRANTED;}
 @Override public void onCreate(){
  super.onCreate();if(!allowed()){stopSelf();return;}
  NotificationManager nm=getSystemService(NotificationManager.class);
  nm.createNotificationChannel(new NotificationChannel("course_gps","GPS kursu w tle",NotificationManager.IMPORTANCE_LOW));
  PendingIntent pi=PendingIntent.getActivity(this,0,new Intent(this,MainActivity.class),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
  startForeground(8790,new Notification.Builder(this,"course_gps").setSmallIcon(android.R.drawable.ic_menu_mylocation).setContentTitle("SRGMobile — GPS kursu").setContentText("Odbiór GPS także przy wygaszonym ekranie. Wyłączenie GPS w SRG zatrzymuje odbiór.").setContentIntent(pi).setOngoing(true).build());
  lock=((PowerManager)getSystemService(POWER_SERVICE)).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"SRGMobile:CourseGPS");lock.acquire();
  gps=(LocationManager)getSystemService(LOCATION_SERVICE);handler.post(watchdog);
 }
 private final Runnable watchdog=new Runnable(){@Override public void run(){
  if(!allowed()){stopSelf();return;}
  long now=SystemClock.elapsedRealtime();Location fix=latest;
  try{
   if(gps!=null&&gps.isProviderEnabled(LocationManager.GPS_PROVIDER)&&(!registered||GpsFixAge.recover(now,fix==null?0:fix.getElapsedRealtimeNanos(),lastAttempt))){
    lastAttempt=now;if(registered)gps.removeUpdates(CourseGpsService.this);
    gps.requestLocationUpdates(LocationManager.GPS_PROVIDER,1000L,0f,CourseGpsService.this,Looper.getMainLooper());registered=true;
    if(Build.VERSION.SDK_INT>=30){
     if(probe!=null)probe.cancel();
     final CancellationSignal signal=new CancellationSignal();probe=signal;
     gps.getCurrentLocation(LocationManager.GPS_PROVIDER,signal,handler::post,CourseGpsService.this::onLocationChanged);
     handler.postDelayed(()->{if(probe==signal){signal.cancel();probe=null;}},12000L);
    }
    android.util.Log.i("SRG-GPS","Native GPS subscription refreshed");
   }
  }catch(SecurityException e){stopSelf();return;}
  catch(Exception e){registered=false;android.util.Log.w("SRG-GPS","GPS retry: "+e.getClass().getSimpleName());}
  handler.postDelayed(this,5000L);
 }};
 @Override public void onLocationChanged(Location location){
  if(!allowed()||location==null||!location.hasAccuracy()||!GpsFixAge.fresh(SystemClock.elapsedRealtimeNanos(),location.getElapsedRealtimeNanos()))return;
  Location previous=latest;
  if(previous==null||location.getElapsedRealtimeNanos()>previous.getElapsedRealtimeNanos())latest=new Location(location);
 }
 @Override public void onProviderDisabled(String provider){if(LocationManager.GPS_PROVIDER.equals(provider)){registered=false;latest=null;}}
 @Override public void onProviderEnabled(String provider){if(LocationManager.GPS_PROVIDER.equals(provider)){lastAttempt=-1;handler.removeCallbacks(watchdog);handler.post(watchdog);}}
 @Override public void onStatusChanged(String provider,int status,Bundle extras){}
 @Override public int onStartCommand(Intent intent,int flags,int id){if(!allowed())stopSelf();return START_NOT_STICKY;}
 @Override public IBinder onBind(Intent intent){return null;}
 @Override public void onDestroy(){
  handler.removeCallbacksAndMessages(null);if(probe!=null)probe.cancel();
  if(gps!=null)try{gps.removeUpdates(this);}catch(Exception ignored){}
  latest=null;if(lock!=null&&lock.isHeld())lock.release();super.onDestroy();
 }
}
