package pl.srgmobile.classic;

import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.*;
import android.hardware.Camera;
import android.os.*;
import android.util.Base64;
import java.io.ByteArrayOutputStream;
import java.util.UUID;
import org.json.JSONObject;

/** Explicitly armed by the driver. Only an active viewer lease opens a lens. */
@SuppressWarnings("deprecation")
public final class DutyCameraService extends Service {
 static volatile FleetBridge owner;
 static volatile boolean local;
 private final String session=UUID.randomUUID().toString();
 private static volatile DutyCameraService current;
 private final Handler handler=new Handler(Looper.getMainLooper());
 private Camera camera;
 private SurfaceTexture texture;
 private int channel,count;
 private long lastFrame;
 private volatile long deadline;
 private volatile int wanted;
 static int requested(){
  DutyCameraService s=current;
  return s!=null&&owner==s.fleet&&SystemClock.elapsedRealtime()<s.deadline?s.wanted:0;
 }
 private FleetBridge fleet;

 static void stop(Context c){
  owner=null;
  c.stopService(new Intent(c,DutyCameraService.class));
 }
 static void localView(boolean open){
  local=open;
  DutyCameraService service=current;
  if(service!=null)service.handler.post(()->{service.wanted=0;service.release();service.status("Gotowość · bez transmisji");});
 }
 static void reply(String token,int selected){
  DutyCameraService s=current;
  if(s!=null&&s.session.equals(token))s.handler.post(()->{
   if(current!=s||s.fleet!=owner||!s.fleet.cameraReady())return;
   s.deadline=SystemClock.elapsedRealtime()+5500;
   if(local){
    if(selected!=s.wanted)s.status(selected>0?"Podgląd kierowcy · żądanie kamery "+selected:"Gotowość · bez transmisji");
   }else if(selected!=s.channel)s.select(selected);
   s.wanted=selected;
  });
 }
 private Notification notice(String text){
  PendingIntent stop=PendingIntent.getService(this,1,new Intent(this,getClass()).setAction("STOP"),PendingIntent.FLAG_IMMUTABLE);
  return new Notification.Builder(this,"duty_camera").setSmallIcon(android.R.drawable.ic_menu_camera)
   .setContentTitle("SRGMobile · Kamery dla administratora").setContentText(text)
   .setOnlyAlertOnce(true).setOngoing(true).addAction(android.R.drawable.ic_media_pause,"Zatrzymaj",stop).build();
 }
 private void status(String msg){if(current==this)getSystemService(NotificationManager.class).notify(8797,notice(msg));}
 @Override public int onStartCommand(Intent intent,int flags,int id){
  if(intent==null||"STOP".equals(intent.getAction())||owner==null){stop(this);return START_NOT_STICKY;}
  if(current==this)return START_NOT_STICKY;
  fleet=owner;
  NotificationManager nm=getSystemService(NotificationManager.class);
  nm.createNotificationChannel(new NotificationChannel("duty_camera","Udostępnianie kamer",NotificationManager.IMPORTANCE_LOW));
  try{
   startForeground(8797,notice("Gotowość · kamera wyłączona"));
   count=Math.min(64,Camera.getNumberOfCameras());
   if(count<1||!nm.areNotificationsEnabled()||nm.getNotificationChannel("duty_camera").getImportance()==0)throw new IllegalStateException();
   current=this;
   handler.post(poll);
  }catch(RuntimeException e){stop(this);}
  return START_NOT_STICKY;
 }
 private final Runnable poll=new Runnable(){
  public void run(){
   if(current!=DutyCameraService.this||owner!=fleet||!fleet.cameraReady()||
     checkSelfPermission(android.Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED||
     !getSystemService(NotificationManager.class).areNotificationsEnabled()||
     getSystemService(NotificationManager.class).getNotificationChannel("duty_camera").getImportance()==0){stopSelf();return;}
   if(SystemClock.elapsedRealtime()>deadline){
    if(wanted!=0)status("Gotowość · bez transmisji");
    wanted=0;release();
   }
   fleet.pollCamera(session,count);
   handler.postDelayed(this,2000);
  }
 };
 private void select(int selected){
  release();
  if(selected<1||selected>count||local)return;
  try{
   camera=Camera.open(selected-1);
   Camera.Parameters params=camera.getParameters();
   Camera.Size best=null;
   for(Camera.Size size:params.getSupportedPreviewSizes()){
    if(best==null||Math.abs(size.width-320)<Math.abs(best.width-320))best=size;
   }
   if(best==null)throw new IllegalStateException();
   params.setPreviewSize(best.width,best.height);
   params.setPreviewFormat(ImageFormat.NV21);
   camera.setParameters(params);
   texture=new SurfaceTexture(false);
   camera.setPreviewTexture(texture);
   channel=selected;
   camera.setErrorCallback((error,device)->{if(camera==device)release();});
   camera.setPreviewCallback(this::frame);
   camera.startPreview();
   status("Transmisja · kamera "+selected+" · bez dźwięku");
  }catch(Exception e){release();status("Kamera "+selected+" niedostępna");}
 }
 private void frame(byte[] data,Camera device){
  long now=SystemClock.elapsedRealtime();
  if(camera!=device||local||owner!=fleet||now>deadline||now-lastFrame<1500||data==null)return;
  lastFrame=now;
  try{
   Camera.Size size=device.getParameters().getPreviewSize();
   YuvImage img=new YuvImage(data,ImageFormat.NV21,size.width,size.height,null);
   for(int quality:new int[]{50,28,12}){
    ByteArrayOutputStream bytes=new ByteArrayOutputStream();
    if(img.compressToJpeg(new Rect(0,0,size.width,size.height),quality,bytes)&&bytes.size()<=36000){
     fleet.cameraFrame(channel,Base64.encodeToString(bytes.toByteArray(),Base64.NO_WRAP));return;
    }
   }
   status("Za duży obraz kamery");
  }catch(RuntimeException error){release();}
 }
 private void release(){
  channel=0;
  if(camera!=null){
   Camera old=camera;camera=null;
   try{old.setPreviewCallback(null);old.stopPreview();}catch(RuntimeException ignored){}
   old.release();
   status("Gotowość · kamera wyłączona");
  }
  if(texture!=null){texture.release();texture=null;}
 }
 @Override public IBinder onBind(Intent intent){return null;}
 @Override public void onDestroy(){
  handler.removeCallbacksAndMessages(null);release();
  if(current==this){current=null;if(owner==fleet)owner=null;}
  stopForeground(true);super.onDestroy();
 }
}
