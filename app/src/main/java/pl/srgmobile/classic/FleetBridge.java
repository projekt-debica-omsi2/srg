package pl.srgmobile.classic;
import android.content.*;
import android.webkit.*;
import org.json.*;
import java.net.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.util.concurrent.*;

/** Consent-gated local fleet test client. No request is made until enabled by the driver. */
public final class FleetBridge {
 private final android.app.Activity activity;private final WebView web;private final SharedPreferences prefs;private final ScheduledExecutorService worker=Executors.newSingleThreadScheduledExecutor();private volatile boolean enabled;private volatile int generation=0;private volatile HttpURLConnection active;private volatile String coursePayload;private volatile android.location.Location lastLocation;private volatile long lastTick;private final FleetGpsSchedule gpsSchedule=new FleetGpsSchedule();private final Runnable refreshGps,cancelGps;
 private final FleetMigration migrationUi;
 private final java.util.concurrent.atomic.AtomicBoolean cameraSending=new java.util.concurrent.atomic.AtomicBoolean();
 private java.util.function.Consumer<JSONObject> remoteUpdate=command->{};
 private long lastRemotePoll;
 private static final long LINK_FRESH_MS=45000;
 private volatile long lastContact,lastTelemetry;
 /** Kula ziemska na pasku: 0 = wyłączone, 1 = brak łączności, 2 = serwer odpowiada, 3 = serwer przyjął też kurs i pozycję. */
 @JavascriptInterface public int link(){
  if(!isSharingEnabled())return 0;
  android.net.ConnectivityManager network=activity.getSystemService(android.net.ConnectivityManager.class);
  if(network!=null&&network.getActiveNetwork()==null)return 1;
  long now=android.os.SystemClock.elapsedRealtime();
  if(lastTelemetry!=0&&now-lastTelemetry<LINK_FRESH_MS)return 3;
  return lastContact!=0&&now-lastContact<LINK_FRESH_MS?2:1;
 }
 void setRemoteUpdate(java.util.function.Consumer<JSONObject> action){remoteUpdate=action;}
 private String secureFleetBase(){
  String base=prefs.getString("server","http://matixi.pl:8790");
  base=base.trim().replaceFirst("/$","");
  if(base.equalsIgnoreCase("http://matixi.pl:8790")||base.equals("http://81.162.211.211:8790"))
   return "https://matixi.pl:8790";
  return base.startsWith("https://")?base:"";
 }
 private android.net.ConnectivityManager connectivity;private android.net.ConnectivityManager.NetworkCallback networkCallback;
 public FleetBridge(android.app.Activity a,WebView w,Runnable refreshGps,Runnable cancelGps){activity=a;web=w;migrationUi=new FleetMigration(a,this);this.refreshGps=refreshGps;this.cancelGps=cancelGps;prefs=a.getSharedPreferences("fleet",Context.MODE_PRIVATE);enabled=prefs.getBoolean("enabled",false);if(!prefs.contains("number")&&prefs.getString("server","").equals("http://127.0.0.1:8790"))prefs.edit().putString("server","http://matixi.pl:8790").commit();if(!prefs.contains("device"))prefs.edit().putString("device",UUID.randomUUID().toString()).putString("secret",UUID.randomUUID().toString()+UUID.randomUUID()).commit();worker.scheduleWithFixedDelay(this::tick,1,5,TimeUnit.SECONDS);syncService();}
 public boolean isSharingEnabled(){return enabled&&prefs.contains("number");}
 @JavascriptInterface public String config(){try{return new JSONObject().put("enabled",enabled).put("server",prefs.getString("server","http://matixi.pl:8790")).put("number",prefs.getString("number","")).put("display",prefs.getString("display","")).toString();}catch(Exception e){return "{}";}}
 @JavascriptInterface public void configure(boolean on,String server,String display){
  try{URL u=new URL(server);boolean local=u.getProtocol().equals("http")&&(BuildConfig.APPLICATION_ID.equals("pl.srgmobile.testgps")||((u.getHost().equals("matixi.pl")||u.getHost().equals("81.162.211.211"))&&u.getPort()==8790));if(!(local||u.getProtocol().equals("https"))||u.getUserInfo()!=null||!u.getPath().isEmpty()&&!u.getPath().equals("/")||u.getQuery()!=null||u.getRef()!=null||display.length()>100)throw new IOException("Podaj HTTPS albo nasz serwer HTTP na porcie 8790 (inne HTTP tylko w TestGPS)");
   // Changing servers never silently transfers a device identity or location.
   String old=prefs.getString("server","http://matixi.pl:8790");if(!old.equals(server)&&prefs.contains("number"))throw new IOException("Zarezerwowany numer jest przypisany do obecnego serwera");
   enabled=on;generation++;if(!on){coursePayload=null;lastLocation=null;lastTick=0;gpsSchedule.reset();activity.runOnUiThread(cancelGps);}HttpURLConnection c=active;if(!on&&c!=null)c.disconnect();prefs.edit().putBoolean("enabled",on).putString("server",server).putString("display",display.trim()).commit();activity.runOnUiThread(()->web.getSettings().setBlockNetworkLoads(!on));syncService();result(on?"Połączenie włączone. Wybierz wolny numer.":"Tryb offline. Wysyłanie zatrzymane.",null);
  }catch(Exception e){result(e.getMessage(),null);}
 }
 @JavascriptInterface public void migrationCreate(){if(isSharingEnabled())send("/api/migration/create",null,null);else result("Włącz połączenie i zarezerwuj numer na starym telefonie",null);}
 @JavascriptInterface public void migrationScan(){if(!enabled){result("Najpierw włącz połączenie z serwerem",null);return;}if(prefs.contains("number")){result("Ten telefon ma już numer — migracja wymaga telefonu bez rezerwacji",null);return;}activity.runOnUiThread(()->migrationUi.scan());}
 boolean migrationResult(int requestCode,int resultCode,Intent data){return migrationUi.onResult(requestCode,resultCode,data);}
 String migrationServer(){return prefs.getString("server","http://matixi.pl:8790");}
 void claimMigration(String token){try{send("/api/migration/claim",null,new JSONObject().put("migrationToken",token).toString());}catch(Exception e){result("Nieprawidłowy kod",null);}}
 @JavascriptInterface public void setStopMode(boolean automatic){prefs.edit().putString("stopMode",automatic?"auto":"manual").apply();}
 @JavascriptInterface public void reserve(String number){send("/api/reserve",number,null);}
 @JavascriptInterface public boolean cameraReady(){
  return isSharingEnabled()&&!secureFleetBase().isEmpty();
 }
 @JavascriptInterface public int localCameraRequest(){return DutyCameraService.local?DutyCameraService.requested():0;}
 @JavascriptInterface public void cameraFrame(int channel,String jpeg){
  if(channel!=DutyCameraService.requested())return;
  if(!cameraReady()||channel<1||channel>64||jpeg.length()>48000||!cameraSending.compareAndSet(false,true))return;
  send("/api/camera/frame",null,"{\"channel\":"+channel+",\"jpeg\":"+JSONObject.quote(jpeg)+"}");
 }
 @JavascriptInterface public void emergency(){
  if(!isSharingEnabled())return;
  send("/api/emergency",null,"{\"id\":\""+java.util.UUID.randomUUID()+"\"}");
 }
 @JavascriptInterface public void publish(String payload){if(!enabled||!prefs.contains("number"))return;try{if(payload.length()>40000)return;new JSONObject(payload);coursePayload=payload;syncService();}catch(Exception ignored){}}
 public void onLocation(android.location.Location location){if(enabled&&location!=null&&location.hasAccuracy())lastLocation=new android.location.Location(location);}
 private synchronized void syncNetwork(){
  if(!isSharingEnabled()){
   if(networkCallback!=null&&connectivity!=null)try{connectivity.unregisterNetworkCallback(networkCallback);}catch(Exception ignored){}
   networkCallback=null;return;
  }
  if(networkCallback!=null)return;
  connectivity=(android.net.ConnectivityManager)activity.getSystemService(Context.CONNECTIVITY_SERVICE);
  if(connectivity==null)return;
  android.net.ConnectivityManager.NetworkCallback callback=new android.net.ConnectivityManager.NetworkCallback(){
   private android.net.Network ready;
   @Override public synchronized void onCapabilitiesChanged(android.net.Network network,android.net.NetworkCapabilities capabilities){
    if(!capabilities.hasCapability(android.net.NetworkCapabilities.NET_CAPABILITY_VALIDATED)){if(network.equals(ready))ready=null;return;}
    if(network.equals(ready))return;ready=network;
    final int epoch=generation;
    try{worker.execute(()->{
     if(!isSharingEnabled()||generation!=epoch)return;
     // Build a new snapshot at recovery; never replay an obsolete course or GPS timestamp.
     lastTick=0;gpsSchedule.reset();tick();
    });}catch(RejectedExecutionException ignored){}
   }
   @Override public synchronized void onLost(android.net.Network network){if(network.equals(ready))ready=null;}
  };
  try{connectivity.registerDefaultNetworkCallback(callback);networkCallback=callback;}catch(Exception ignored){}
 }
 private void syncService(){syncNetwork();try{Intent i=new Intent(activity,FleetSyncService.class);if(enabled&&prefs.contains("number"))activity.startForegroundService(i);else activity.stopService(i);}catch(Exception ignored){}}
 private volatile String hardwareReport;
 private volatile long hardwareSeen;
 @JavascriptInterface public void hardware(String report){
  if(enabled&&report!=null&&report.length()<=2048){hardwareReport=report;hardwareSeen=android.os.SystemClock.elapsedRealtime();}
 }
 private void tick(){
  if(!enabled||!prefs.contains("number"))return;
  try{
   long pollNow=android.os.SystemClock.elapsedRealtime();
   if(!secureFleetBase().isEmpty()&&(lastRemotePoll==0||pollNow-lastRemotePoll>=25000)){
    lastRemotePoll=pollNow;
    JSONObject cmd=new JSONObject().put("testChannel",1).put("versionName",BuildConfig.VERSION_NAME).put("versionCode",BuildConfig.VERSION_CODE).put("package",BuildConfig.APPLICATION_ID).put("ack",prefs.getLong("remoteUpdateId",0));
    JSONObject retry=UpdateTrace.poll(activity,cmd);
    if(retry!=null)activity.runOnUiThread(()->remoteUpdate.accept(retry));
    if(hardwareReport!=null&&pollNow-hardwareSeen<15000)try{cmd.put("hardware",new JSONObject(hardwareReport));}catch(Exception ignored){}
    send("/api/controller/commands",null,cmd.toString());
   }
   // Pull course state even when Android throttles WebView interval timers.
   activity.runOnUiThread(()->{if(isSharingEnabled())try{web.evaluateJavascript("window.srgFleetSendNow&&window.srgFleetSendNow()",null);}catch(Exception ignored){}});
   long probeNow=android.os.SystemClock.elapsedRealtime();if(gpsSchedule.due(probeNow))activity.runOnUiThread(()->{if(isSharingEnabled())refreshGps.run();});
   JSONObject p=FleetTelemetry.payload(coursePayload);
   boolean course=p!=null&&!p.isNull("duty")&&!p.optString("duty").isEmpty();
   long now=android.os.SystemClock.elapsedRealtime();if(lastTick!=0&&now-lastTick<(course?5000:15000))return;lastTick=now;
   android.location.Location fix=lastLocation;
   android.location.Location serviceFix=CourseGpsService.latestFix();
   if(serviceFix!=null&&(fix==null||serviceFix.getElapsedRealtimeNanos()>fix.getElapsedRealtimeNanos()))fix=serviceFix;
   if(p!=null&&fix!=null){long age=(android.os.SystemClock.elapsedRealtimeNanos()-fix.getElapsedRealtimeNanos())/1000000L;
    FleetTelemetry.fix(p,fix.getLatitude(),fix.getLongitude(),fix.getAccuracy(),age,System.currentTimeMillis());
   }
   long age=p==null?Long.MAX_VALUE:System.currentTimeMillis()-p.optLong("capturedAt",0);
   boolean fresh=FleetTelemetry.fresh(p,System.currentTimeMillis());
   if(fresh){p.put("ageMs",age);send("/api/telemetry",null,p.toString());}
   else send("/api/heartbeat",null,p==null?null:p.toString());
  }catch(Exception ignored){send("/api/heartbeat",null,null);}
 }
 private void send(String path,String number,String payload){send(path,number,payload,false);}
 private void send(String path,String number,String payload,boolean backup){if(!enabled){if(path.equals("/api/camera/poll"))polling.set(false);if(path.equals("/api/camera/frame"))cameraSending.set(false);return;}final int epoch=generation;worker.execute(()->{HttpURLConnection c=null;boolean responseReceived=false;try{
  if(!enabled||generation!=epoch||path.startsWith("/api/camera/")&&(!cameraReady()||!dutyCameraOn()||(path.equals("/api/camera/frame")&&new JSONObject(payload).getInt("channel")!=DutyCameraService.requested())))return;JSONObject d=new JSONObject().put("device",prefs.getString("device","")).put("secret",prefs.getString("secret","")).put("display",prefs.getString("display",""));if(prefs.contains("stopMode"))d.put("stopMode",prefs.getString("stopMode",""));if(number!=null)d.put("number",number);if(payload!=null){JSONObject body=new JSONObject(payload);if(path.equals("/api/migration/claim"))d.put("migrationToken",body.getString("migrationToken"));else d.put("payload",body);}String base=prefs.getString("server","http://matixi.pl:8790");boolean secureAction=path.equals("/api/camera/poll")||path.equals("/api/camera/frame")||path.equals("/api/controller/commands");if(secureAction){base=secureFleetBase();if(base.isEmpty())return;}else if(backup)base="http://81.162.211.211:8790";URL u=new URL(base+path);c=(HttpURLConnection)u.openConnection();active=c;c.setInstanceFollowRedirects(false);c.setConnectTimeout(5000);c.setReadTimeout(5000);c.setRequestMethod("POST");c.setDoOutput(true);c.setRequestProperty("Content-Type","application/json");if(!enabled||generation!=epoch)return;try(OutputStream out=c.getOutputStream()){out.write(d.toString().getBytes(StandardCharsets.UTF_8));}int status=c.getResponseCode();responseReceived=true;InputStream in=status<400?c.getInputStream():c.getErrorStream();ByteArrayOutputStream bytes=new ByteArrayOutputStream();if(in!=null)try(InputStream input=in){byte[] b=new byte[1024];int n;while((n=input.read(b))!=-1){if(bytes.size()+n>20000)throw new IOException("Zbyt długa odpowiedź");bytes.write(b,0,n);}}JSONObject response=new JSONObject(bytes.toString("UTF-8"));if(!enabled||generation!=epoch)return;if(path.equals("/api/camera/poll")){if(status==200)DutyCameraService.reply(new JSONObject(payload).getString("session"),response.optInt("channel",0));return;}if(path.equals("/api/controller/commands")){if(status==200){long command=response.optLong("updateId",0);if(command>prefs.getLong("remoteUpdateId",0)){UpdateTrace.start(activity,response);prefs.edit().putLong("remoteUpdateId",command).apply();activity.runOnUiThread(()->remoteUpdate.accept(response));}}return;}if(path.equals("/api/emergency")&&status==410)return;if(status==410&&response.optBoolean("migrated")){enabled=false;generation++;prefs.edit().putBoolean("enabled",false).remove("number").commit();coursePayload=null;lastLocation=null;gpsSchedule.reset();activity.runOnUiThread(cancelGps);syncService();result("Numer przeniesiono na inne urządzenie. Wysyłanie wyłączone.",response);return;}if(status>=400)throw new IOException(response.optString("error","Błąd serwera "+status));lastContact=android.os.SystemClock.elapsedRealtime();if(path.equals("/api/telemetry"))lastTelemetry=lastContact;if(path.equals("/api/migration/create")){activity.runOnUiThread(()->migrationUi.show(response));result("Kod migracji ważny 24 godziny. Nie udostępniaj go innym osobom.",response);return;}if(path.equals("/api/migration/claim")){prefs.edit().putString("number",response.getString("number")).putString("display",response.optString("display","")).commit();lastTick=0;syncService();result("Przeniesiono numer "+response.getString("number"),response);return;}if(number!=null){prefs.edit().putString("number",response.getString("number")).commit();syncService();result("Zarezerwowano numer "+response.getString("number"),response);}else if(!path.equals("/api/emergency")&&!path.equals("/api/heartbeat")&&!path.equals("/api/camera/frame"))result("Pozycja wysłana",response);
 }catch(Exception e){if(enabled&&generation==epoch&&!path.equals("/api/camera/frame")&&!path.equals("/api/camera/poll")&&!path.equals("/api/controller/commands")){if(!backup&&!responseReceived&&e instanceof IOException&&prefs.getString("server", "http://matixi.pl:8790").equals("http://matixi.pl:8790"))send(path,number,payload,true);else{if(!responseReceived&&e instanceof IOException)lastContact=lastTelemetry=0;if(!path.equals("/api/emergency"))result(e.getMessage(),null);}}}finally{if(c!=null)c.disconnect();active=null;if(path.equals("/api/camera/poll"))polling.set(false);if(path.equals("/api/camera/frame"))cameraSending.set(false);}});}

 private void result(String message,JSONObject data){activity.runOnUiThread(()->{try{web.evaluateJavascript("window.onFleetResult&&window.onFleetResult("+JSONObject.quote(message)+","+(data==null?"null":data.toString())+")",null);}catch(Exception ignored){}});}
 private final java.util.concurrent.atomic.AtomicBoolean polling=new java.util.concurrent.atomic.AtomicBoolean();
 void pollCamera(String session,int count){
  if(cameraReady()&&DutyCameraService.owner==this&&polling.compareAndSet(false,true))
   send("/api/camera/poll",null,"{\"session\":"+JSONObject.quote(session)+",\"count\":"+count+"}");
 }
 @JavascriptInterface public boolean dutyCameraOn(){return DutyCameraService.owner==this;}
 @JavascriptInterface public void localCameraView(boolean active){DutyCameraService.localView(active);}
 @JavascriptInterface public void stopDutyCamera(){if(dutyCameraOn())DutyCameraService.stop(activity);}
 @JavascriptInterface public void startDutyCamera(){
  activity.runOnUiThread(()->{
   if(activity.isFinishing()||!activity.hasWindowFocus()||dutyCameraOn())return;
   if(!cameraReady()){android.widget.Toast.makeText(activity,"Włącz udostępnianie floty i sprawdź HTTPS",1).show();return;}
   if(activity.checkSelfPermission("android.permission.CAMERA")!=0||
      android.os.Build.VERSION.SDK_INT>=33&&activity.checkSelfPermission("android.permission.POST_NOTIFICATIONS")!=0){
    activity.requestPermissions(android.os.Build.VERSION.SDK_INT>=33?new String[]{"android.permission.CAMERA","android.permission.POST_NOTIFICATIONS"}:new String[]{"android.permission.CAMERA"},897);
    android.widget.Toast.makeText(activity,"Po nadaniu uprawnień ponownie wybierz udostępnianie",1).show();return;
   }
   new android.app.AlertDialog.Builder(activity).setTitle("Udostępnić kamery flocie?")
    .setMessage("Administrator będzie mógł włączać i zmieniać kamery także w tle do wymeldowania lub zatrzymania w powiadomieniu. Obraz bez dźwięku.")
    .setNegativeButton("Anuluj",null).setPositiveButton("Udostępnij",(dialog,which)->{
     if(!cameraReady())return;
     DutyCameraService.owner=this;
     try{activity.startForegroundService(new android.content.Intent(activity,DutyCameraService.class));}
     catch(RuntimeException e){DutyCameraService.owner=null;android.widget.Toast.makeText(activity,"Nie można uruchomić udostępniania",1).show();}
    }).show();
  });
 }
 public void close(){stopDutyCamera();DutyCameraService.localView(false);gpsSchedule.reset();activity.runOnUiThread(cancelGps);coursePayload=null;lastLocation=null;enabled=false;syncService();generation++;if(active!=null)active.disconnect();worker.shutdownNow();}
}
