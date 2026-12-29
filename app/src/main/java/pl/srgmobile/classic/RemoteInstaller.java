package pl.srgmobile.classic;

import android.app.*;
import android.content.*;
import android.content.pm.PackageInstaller;
import android.os.*;
import android.webkit.WebView;
import java.io.*;
import java.util.concurrent.ExecutorService;
import java.util.function.Consumer;

/** Only verified self-updates requested by the fleet administrator. */
public final class RemoteInstaller extends BroadcastReceiver {
    private static void notice(Context c, String text) {
        notice(c,text,null);
    }
    private static void notice(Context c,String text,PendingIntent action){
        NotificationManager n=c.getSystemService(NotificationManager.class);
        n.createNotificationChannel(new NotificationChannel("fleet_update","Instalacja SRGMobile",NotificationManager.IMPORTANCE_LOW));
        if(!n.areNotificationsEnabled())return;
        n.notify(8795,new Notification.Builder(c,"fleet_update")
            .setSmallIcon(android.R.drawable.stat_sys_download)
            .setContentTitle("Aktualizacja SRGMobile").setContentText(text)
            .setStyle(new Notification.BigTextStyle().bigText(text))
            .setContentIntent(action).setAutoCancel(action!=null).setOnlyAlertOnce(true).build());
    }

    @Override public void onReceive(Context c,Intent intent) {
        int result=intent.getIntExtra(PackageInstaller.EXTRA_STATUS,PackageInstaller.STATUS_FAILURE);
        int id=intent.getIntExtra(PackageInstaller.EXTRA_SESSION_ID,-1);
        if(id>=0 && id!=c.getSharedPreferences("updateTrace",0).getInt("session",id))return;
        if(result>0)CourseReturn.arm(c,false);
        if(result==PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent confirm=intent.getParcelableExtra(Intent.EXTRA_INTENT);
            if(confirm==null||!c.getSystemService(NotificationManager.class).areNotificationsEnabled()){
                UpdateTrace.log(c,"Android wymaga zgody · brak dostępnego powiadomienia, otwórz aktualizacje SRGMobile",false);
                return;
            }
            PendingIntent tap=PendingIntent.getActivity(c,id,confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE);
            UpdateTrace.log(c,"Android wymaga potwierdzenia · otwórz powiadomienie SRGMobile na postoju",false);
            notice(c,"Na postoju dotknij, aby otworzyć instalator Androida.",tap);
        } else if(result==PackageInstaller.STATUS_SUCCESS) {
            UpdateTrace.log(c,"Zainstalowano",false);
            notice(c,"Zainstalowano "+intent.getStringExtra("release"));
        } else if(result==PackageInstaller.STATUS_FAILURE_ABORTED||result==PackageInstaller.STATUS_FAILURE_BLOCKED){
            String reason=result==PackageInstaller.STATUS_FAILURE_ABORTED?"Instalacja anulowana":"Instalacja zablokowana przez Androida";
            UpdateTrace.log(c,reason+" · kod "+result,false);
            notice(c,reason);
        } else {
            UpdateTrace.log(c,"Błąd instalatora Android · kod "+result,result==PackageInstaller.STATUS_FAILURE||result==PackageInstaller.STATUS_FAILURE_TIMEOUT);
            notice(c,"Instalacja nie powiodła się. Sprawdź aktualizacje w SRGMobile.");
        }
    }

    static final class Queue {
        private static final String SNAPSHOT="(()=>{try{const api=window.__srg,s=api?.state,k='srgCourseSession1420';"
            +"if(!s||window.SRGOmsi?.enabled)return 0;"
            +"if(!s.course&&!s.variant)return localStorage.getItem(k)?0:1;"
            +"if(!s.course||!s.variant||!api.persistSession)return 0;"
            +"api.persistSession();const x=JSON.parse(localStorage.getItem(k));"
            +"return x&&x.routeIndex===s.routeIndex&&(s.course.extra?x.extra?.id===s.course.id:"
            +"x.variantIndex===s.variant.index&&x.rjSignature===s.rj?.signature&&x.courseKey===(s.course.manualDuty?'duty:'+s.course.task+':'+s.course.tripNo:'rj:'+s.course.index))?2:0;"
            +"}catch(e){return 0}})()";
        private final Activity activity;
        private final WebView web;
        private final Handler ui=new Handler(Looper.getMainLooper());
        private final Consumer<String> status;
        private volatile boolean closed;
        private volatile int staged=-1;
        private boolean readyOnce;

        Queue(Activity a,WebView w,Consumer<String> s){activity=a;web=w;status=s;}
        void waitForSnapshot(File apk,String release,ExecutorService worker,Runnable manual,Runnable done) {
            ui.post(()->{
                readyOnce=false;
                if(Build.VERSION.SDK_INT>=31)notice(activity,"Pobrano "+release+". Przygotowanie instalacji.");
                poll(apk,release,worker,manual,done);
            });
        }
        private void poll(File apk,String release,ExecutorService worker,Runnable manual,Runnable done) {
            if(closed||activity.isFinishing()||activity.isDestroyed())return;
            web.evaluateJavascript(SNAPSHOT,value->{
                if(closed)return;
                boolean modern=Build.VERSION.SDK_INT>=31;
                boolean active="2".equals(value);
                boolean idle=(active||"1".equals(value))&&(modern||activity.hasWindowFocus());
                if(!idle||!readyOnce) {
                    readyOnce=idle;
                    ui.postDelayed(()->poll(apk,release,worker,manual,done),idle?3000:5000);
                    return;
                }
                if(!modern) {
                    clear();
                    UpdateTrace.log(activity,"Potwierdź instalację w Androidzie.",false);
                    status.accept("Potwierdź instalację w Androidzie.");
                    done.run();
                    CourseReturn.arm(activity,active);
                    manual.run();
                    return;
                }
                if(!activity.getPackageManager().canRequestPackageInstalls()){
                    fail(done,"Android wymaga zgody na instalację z SRGMobile. Sprawdź ustawienia aplikacji.");
                    return;
                }
                if(staged<0){
                    worker.execute(()->{
                        try {
                            stage(apk);
                            if(closed){abandon();return;}
                            ui.post(()->poll(apk,release,worker,manual,done));
                        } catch(Exception e){ui.post(()->fail(done,"Nie przygotowano instalacji. Sprawdź wolne miejsce i uprawnienia."));}
                    });
                    return;
                }
                // State was checked again after the asynchronous copy.
                try(PackageInstaller.Session session=installer().openSession(staged)){
                    Intent target=new Intent(activity,RemoteInstaller.class).putExtra("release",release);
                    PendingIntent callback=PendingIntent.getBroadcast(activity,staged,target,
                        PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_MUTABLE);
                    CourseReturn.arm(activity,active);
                    session.commit(callback.getIntentSender());
                    UpdateTrace.submitted(activity,staged);
                    staged=-1;
                    clear();

                    status.accept("Przekazano pakiet do instalacji w Androidzie.");
                    done.run();
                } catch(Exception e){fail(done,"Android nie przyjął aktualizacji. Dokończ ręcznie w SRGMobile.");}
            });
        }
        private PackageInstaller installer(){return activity.getPackageManager().getPackageInstaller();}
        private void stage(File apk)throws IOException{
            PackageInstaller.SessionParams params=new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
            params.setAppPackageName(activity.getPackageName());
            params.setSize(apk.length());
            if(Build.VERSION.SDK_INT>=31)params.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
            staged=installer().createSession(params);
            try(PackageInstaller.Session session=installer().openSession(staged);
                InputStream in=new FileInputStream(apk);OutputStream out=session.openWrite("base.apk",0,apk.length())){
                byte[] buf=new byte[65536];
                int n;
                while((n=in.read(buf))!=-1)out.write(buf,0,n);
                session.fsync(out);
            }catch(IOException|RuntimeException e){abandon();throw e;}
        }
        private void clear(){activity.getSharedPreferences("updates",0).edit().remove("deferredBuild").remove("deferredTest").apply();}
        private void fail(Runnable done,String message){
            abandon();
            if(closed)return;
            clear();
            UpdateTrace.log(activity,message,!message.contains("zgody"));
            status.accept(message);
            notice(activity,message);
            done.run();
        }
        private synchronized void abandon(){
            if(staged<0)return;
            try{installer().abandonSession(staged);}catch(RuntimeException ignored){}
            staged=-1;
        }
        void close(){closed=true;ui.removeCallbacksAndMessages(null);abandon();}
    }
}
