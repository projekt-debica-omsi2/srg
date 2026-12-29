package pl.srgmobile.classic;

import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.os.Build;
import android.provider.Settings;
import android.net.Uri;
import android.webkit.JavascriptInterface;
import androidx.core.content.FileProvider;
import org.json.*;
import java.io.*;
import java.net.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.*;
import java.util.regex.*;

/** GitHub release APKs only, matching this installed edition and signing certificate. */
final class ApkUpdates implements AutoCloseable {
    private static final String API="https://api.github.com/repos/projekt-debica-omsi2/srg/releases?per_page=15";
    private static final String DOWNLOAD="https://github.com/projekt-debica-omsi2/srg/releases/download/";
    private static final String HOST="http://matixi.pl:8790/do-pobrania/";
    private static final String BACKUP="http://81.162.211.211:8790/do-pobrania/";
    private final Activity activity;private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private volatile String status="Sprawdzanie aktualizacji jest opcjonalne",version="";private volatile JSONObject asset,previous;private volatile boolean busy=false;private volatile File ready;
    private boolean downloadAfterCheck;
    private volatile JSONArray archive=new JSONArray();
    private volatile String archiveBase=HOST;
    private final RemoteInstaller.Queue queue;
    ApkUpdates(Activity a,android.webkit.WebView web){
        CourseReturn.opened(a);
        queue=new RemoteInstaller.Queue(a,web,message->status=message);
        activity=a;
        android.content.SharedPreferences prefs=a.getSharedPreferences("updates",0);
        if(prefs.getInt("deferredBuild",0)==BuildConfig.VERSION_CODE){
            String queued=prefs.getString("deferredTest","");
            if(queued.isEmpty())web.post(this::checkRemotely);
            else web.post(()->{try{checkRemotely(new JSONObject(queued));}catch(JSONException ignored){}});
        }
        if(prefs.getBoolean("automatic",false)){
            UpdateCheckJob.configure(a,true);
            if(Build.VERSION.SDK_INT>=33&&!prefs.getBoolean("askedNotifications",false)
                    &&a.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED){
                a.getWindow().getDecorView().post(this::requestNotificationAccess);
            }else check(true);
        }
    }
    synchronized void fromNotification(){
        if(busy){downloadAfterCheck=true;return;}
        if(asset!=null){download();return;}
        downloadAfterCheck=true;
        check(false);
    }
    static boolean matchesEdition(String name,String pkg){String n=name.toLowerCase(Locale.ROOT);if(!n.startsWith("srgmobile")||!n.endsWith(".apk"))return false;boolean gps=n.contains("testgps"),pub=n.contains("public"),test=n.contains("test");if(pkg.endsWith(".testgps"))return gps&&!pub;if(pkg.endsWith(".publicapp"))return pub&&!gps;if(pkg.endsWith(".test"))return test&&!gps&&!pub;return !gps&&!pub&&!test;}
    static int[] semver(String text){Matcher m=Pattern.compile("(\\d+)\\.(\\d+)\\.(\\d+)").matcher(text);if(!m.find())return new int[]{0,0,0};try{return new int[]{Integer.parseInt(m.group(1)),Integer.parseInt(m.group(2)),Integer.parseInt(m.group(3))};}catch(Exception e){return new int[]{0,0,0};}}
    static boolean newer(String candidate,String installed){int[] a=semver(candidate),b=semver(installed);for(int i=0;i<3;i++)if(a[i]!=b[i])return a[i]>b[i];return false;}
    private PackageInfo installed() throws Exception{return activity.getPackageManager().getPackageInfo(activity.getPackageName(),(Build.VERSION.SDK_INT>=28?PackageManager.GET_SIGNING_CERTIFICATES:PackageManager.GET_SIGNATURES));}
    private static HttpURLConnection open(String url) throws Exception{HttpURLConnection c=(HttpURLConnection)new URL(url).openConnection();c.setConnectTimeout(15000);c.setReadTimeout(30000);c.setRequestProperty("User-Agent","SRGMobile-Update");c.setRequestProperty("Accept","application/vnd.github+json");return c;}
    @JavascriptInterface public String state(){try{return new JSONObject().put("status",status).put("version",version).put("archive",archive).put("previousAvailable",previous!=null).put("previousVersion",previous==null?"":previous.optString("name")).put("available",asset!=null).put("ready",ready!=null).put("busy",busy).put("automatic",activity.getSharedPreferences("updates",0).getBoolean("automatic",false)).toString();}catch(Exception e){return "{}";}}
    @JavascriptInterface public void automatic(boolean value){activity.getSharedPreferences("updates",0).edit().putBoolean("automatic",value).apply();UpdateCheckJob.configure(activity,value);if(value)activity.runOnUiThread(this::requestNotificationAccess);else UpdateNotification.cancel(activity);}
    void requestNotificationAccess(){
        if(Build.VERSION.SDK_INT>=33&&activity.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED){
            activity.getSharedPreferences("updates",0).edit().putBoolean("askedNotifications",true).apply();
            activity.requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS},94);
        }else check(true);
    }
    void notificationAccessGranted(){if(asset!=null)UpdateNotification.show(activity,version);else check(true);}
    static boolean previousName(String name){String n=name.toLowerCase(Locale.ROOT);return n.contains("previous")||n.contains("rollback");}
    static JSONObject selectCatalog(JSONObject catalog,String pkg,String signer,long installedCode,int sdk) throws JSONException {
        JSONObject best=null;JSONArray apps=catalog.optJSONArray("apps");if(apps==null)return null;
        for(int i=0;i<apps.length();i++){
            JSONObject item=apps.getJSONObject(i);String file=item.optString("file");
            if(!pkg.equals(item.optString("package"))||!signer.equalsIgnoreCase(item.optString("signerSha256"))||
                item.optLong("versionCode")<=installedCode||item.optInt("minSdk",999)>sdk||
                !file.matches("SRGMobile[A-Za-z0-9._-]*\\.apk")||!item.optString("sha256").matches("[a-fA-F0-9]{64}"))continue;
            if(best==null||item.optLong("versionCode")>best.optLong("versionCode"))best=item;
        }
        return best==null?null:new JSONObject(best.toString()).put("name",best.getString("file"))
            .put("browser_download_url",HOST+best.getString("file")).put("digest","sha256:"+best.getString("sha256"));
    }
    private static String signerHash(PackageInfo info) throws Exception {
        android.content.pm.Signature[] signatures=Build.VERSION.SDK_INT>=28?info.signingInfo.getApkContentsSigners():info.signatures;
        if(signatures==null||signatures.length!=1)throw new IOException("Nieznany podpis aplikacji");
        StringBuilder out=new StringBuilder();for(byte b:MessageDigest.getInstance("SHA-256").digest(signatures[0].toByteArray()))out.append(String.format(Locale.ROOT,"%02x",b));return out.toString();
    }
    private static JSONObject readHostedCatalog(String base) throws Exception {
        HttpURLConnection connection=open(base+"srg-controller-updates.js");
        try{
            if(connection.getResponseCode()!=200)throw new IOException("Katalog HTTP "+connection.getResponseCode());
            ByteArrayOutputStream out=new ByteArrayOutputStream();
            try(InputStream in=connection.getInputStream()){
                byte[] buffer=new byte[4096];
                for(int n;(n=in.read(buffer))!=-1;){
                    if(out.size()+n>100000)throw new IOException("Za duży katalog");
                    out.write(buffer,0,n);
                }
            }
            return new JSONObject(out.toString("UTF-8"));
        }finally{connection.disconnect();}
    }
    static JSONObject compatibleHostedUpdate(android.content.Context context, ApkUpdates screen) throws Exception {
        String pkg=context.getPackageName();
        int flags=Build.VERSION.SDK_INT>=28?PackageManager.GET_SIGNING_CERTIFICATES:PackageManager.GET_SIGNATURES;
        PackageInfo info=context.getPackageManager().getPackageInfo(pkg,flags);
        long current=Build.VERSION.SDK_INT>=28?info.getLongVersionCode():info.versionCode;
        String signer=signerHash(info);
        Exception failure=null;
        for(String base:new String[]{HOST,BACKUP}){
            try{
                JSONObject catalog=readHostedCatalog(base);
                if(screen!=null)screen.setArchive(catalog,base);
                JSONObject selected=selectCatalog(catalog,pkg,signer,current,Build.VERSION.SDK_INT);
                if(selected!=null)selected.put("browser_download_url",base+selected.getString("file"));
                return selected;
            }catch(Exception e){failure=e;}
        }
        throw failure;
    }
    private void setArchive(JSONObject catalog,String base){
        JSONArray entries=catalog.optJSONArray("apps");
        JSONArray files=new JSONArray();
        if(entries!=null)for(int i=0;i<entries.length();i++){
            JSONObject entry=entries.optJSONObject(i);
            if(entry==null)continue;
            String file=entry.optString("file");
            if(file.matches("SRGMobile[A-Za-z0-9._-]*\\.apk"))files.put(file);
        }
        archiveBase=base;archive=files;
    }
    static JSONObject select(JSONArray releases,String pkg,String current) throws JSONException {
        String best=current;JSONObject found=null,back=null;
        for(int i=0;i<releases.length();i++){
            JSONObject r=releases.getJSONObject(i);if(r.optBoolean("draft")||r.optBoolean("prerelease"))continue;
            JSONArray assets=r.optJSONArray("assets");if(assets==null)continue;boolean own=false;
            for(int k=0;k<assets.length();k++){
                JSONObject a=assets.getJSONObject(k);String name=a.optString("name"),url=a.optString("browser_download_url");
                if(!matchesEdition(name,pkg)||previousName(name)||!url.startsWith(DOWNLOAD))continue;
                if(newer(name,best)){best=name;found=a;}
                if(Arrays.equals(semver(name),semver(current)))own=true;
            }
            if(own&&!current.contains("rollback"))for(int k=0;k<assets.length();k++){
                JSONObject a=assets.getJSONObject(k);String n=a.optString("name");
                if(matchesEdition(n,pkg)&&previousName(n)&&a.optString("browser_download_url").startsWith(DOWNLOAD)&&newer(current,n))
                    if(back==null||newer(n,back.optString("name")))back=a;
            }
        }
        JSONObject result=new JSONObject();if(found!=null)result.put("latest",found);if(back!=null)result.put("previous",back);return result;
    }
    @JavascriptInterface public void openArchivedVersion(String file){
        JSONArray files=archive;
        for(int i=0;i<files.length();i++){
            if(!files.optString(i).equals(file))continue;
            String url=archiveBase+file;
            activity.runOnUiThread(()->{
                try{activity.startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse(url)));}
                catch(android.content.ActivityNotFoundException e){status="Brak aplikacji do otwarcia pobierania.";}
            });
            return;
        }
    }
    private long lastCheckAt=-300000;
    synchronized void resume(){
        if(android.os.SystemClock.elapsedRealtime()-lastCheckAt>=300000
                &&activity.getSharedPreferences("updates",0).getBoolean("automatic",false)
                &&(Build.VERSION.SDK_INT<33||activity.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)==PackageManager.PERMISSION_GRANTED)){
            check(true);
        }
    }
    @JavascriptInterface public void check(){check(activity.getSharedPreferences("updates",0).getBoolean("automatic",false));}
    private JSONObject pendingTest;
    private boolean pendingRemoteCheck;
    synchronized void checkRemotely(JSONObject command){
        if(!command.has("test")){checkRemotely();return;}
        if(worker.isShutdown())return;
        if(busy){pendingTest=command;return;}
        try{
            JSONObject target=command.getJSONObject("test");
            if(!BuildConfig.APPLICATION_ID.equals(target.getString("package"))||
                target.getLong("versionCode")<=BuildConfig.VERSION_CODE||
                !target.getString("sha256").matches("[a-f0-9]{64}")||command.getLong("updateId")<=0)return;
            version=target.getString("versionName");
            JSONObject selected=new JSONObject().put("name",version).put("testCommand",command)
                .put("digest","sha256:"+target.getString("sha256"));
            beginDownload(selected,false,true);
        }catch(JSONException e){status="Nieprawidłowe zlecenie testowe";UpdateTrace.log(activity,status,false);}
    }
    private HttpURLConnection testConnection(JSONObject command)throws Exception{
        android.content.SharedPreferences fleet=activity.getSharedPreferences("fleet",0);
        String base=fleet.getString("server","http://matixi.pl:8790").replaceFirst("/$","");
        if(base.equals("http://matixi.pl:8790")||base.equals("http://81.162.211.211:8790"))base="https://matixi.pl:8790";
        if(!base.startsWith("https://")||!fleet.getBoolean("enabled",false))throw new IOException("Nieaktywna flota HTTPS");
        HttpURLConnection c=open(base+"/api/controller/test-apk");
        c.setInstanceFollowRedirects(false);
        c.setRequestMethod("POST");
        c.setRequestProperty("Content-Type","application/json");
        c.setDoOutput(true);
        try{
            JSONObject request=new JSONObject().put("device",fleet.getString("device",""))
                .put("secret",fleet.getString("secret","")).put("updateId",command.getLong("updateId"));
            try(OutputStream out=c.getOutputStream()){out.write(request.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));}
            return c;
        }catch(Exception e){c.disconnect();throw e;}
    }
    synchronized void checkRemotely(){
        if(worker.isShutdown())return;
        if(busy){pendingRemoteCheck=true;return;}
        check(true,true);
    }
    private synchronized void finishRemoteQueue(){
        if(pendingTest!=null&&!busy){
            JSONObject test=pendingTest;pendingTest=null;checkRemotely(test);
        }
        if(pendingRemoteCheck&&!busy){
            pendingRemoteCheck=false;
            checkRemotely();
        }
    }
    private void check(boolean notify){check(notify,false);}
    private synchronized void check(boolean notify,boolean remote){if(busy)return;lastCheckAt=android.os.SystemClock.elapsedRealtime();busy=true;status="Sprawdzam aktualizację i poprzednią wersję…";worker.execute(()->{HttpURLConnection c=null;boolean found=false;try{
        JSONObject hosted=null;try{hosted=compatibleHostedUpdate(activity,this);}catch(Exception ignored){}
        if(hosted!=null){asset=hosted;previous=null;version=hosted.optString("name");ready=null;status="Dostępna zgodna aktualizacja: "+version;found=true;return;}
        c=open(API);if(c.getResponseCode()!=200)throw new IOException("GitHub HTTP "+c.getResponseCode());String body;
        try(InputStream in=c.getInputStream()){ByteArrayOutputStream out=new ByteArrayOutputStream();byte[] buf=new byte[16384];int n;while((n=in.read(buf))!=-1){out.write(buf,0,n);if(out.size()>4*1024*1024)throw new IOException("Za duża lista wydań");}body=new String(out.toByteArray(),java.nio.charset.StandardCharsets.UTF_8);}
        String current=installed().versionName;JSONObject selection=select(new JSONArray(body),activity.getPackageName(),current);
        asset=selection.optJSONObject("latest");previous=selection.optJSONObject("previous");version=asset==null?"":asset.optString("name");ready=null;
        found=asset!=null;
        status=asset!=null?"Dostępna aktualizacja: "+version:current.contains("rollback")?"Działa wersja ratunkowa. Można ją zaktualizować kolejnym nowszym wydaniem.":"Masz aktualną wersję aplikacji.";
        if(previous!=null)status+=" Dostępny powrót o jedną wersję, bez odinstalowywania.";
    }catch(Exception e){status="Nie sprawdzono aktualizacji: "+e.getMessage();}finally{
        if(c!=null)c.disconnect();
        synchronized(this){
            busy=false;
            boolean download=downloadAfterCheck;
            downloadAfterCheck=false;
            if(remote&&!found)UpdateTrace.log(activity,status.startsWith("Nie sprawdzono")?"Błąd pobierania katalogu":status,status.startsWith("Nie sprawdzono"));
            if(found&&remote&&!worker.isShutdown()&&asset.optString("digest").matches("sha256:[a-fA-F0-9]{64}")){
                beginDownload(asset,false,true);
            }else if(found&&download&&!worker.isShutdown())download();
            else if(found&&notify&&(remote||activity.getSharedPreferences("updates",0).getBoolean("automatic",false)))UpdateNotification.show(activity,version);
            finishRemoteQueue();
        }
    }});}
    @JavascriptInterface public synchronized void download(){beginDownload(asset,false);}
    @JavascriptInterface public synchronized void downloadPrevious(){beginDownload(previous,true);}
    private List<String> downloadUrls(JSONObject selected) throws JSONException, IOException {
        String original=selected.getString("browser_download_url");
        if (!(original.startsWith(DOWNLOAD)||original.startsWith(HOST)||original.startsWith(BACKUP)))
            throw new IOException("Nieprawidłowe źródło APK");
        List<String> urls=new ArrayList<>();
        Matcher legacy=Pattern.compile("SRGMobile-TestGPS-(\\d+\\.\\d+\\.\\d+)-legacy\\.apk")
                .matcher(selected.optString("name"));
        if (!original.startsWith(DOWNLOAD)&&legacy.matches())
            urls.add(DOWNLOAD+"v"+legacy.group(1)+"-legacy/"+legacy.group());
        urls.add(original);
        return urls;
    }

    private File fetchUpdate(JSONObject selected) throws Exception {
        File directory=new File(activity.getCacheDir(),"updates");
        if (!directory.isDirectory()&&!directory.mkdirs()) throw new IOException("Brak folderu aktualizacji");
        File file=new File(directory,"SRGMobile-update.apk");
        Exception failure=null;
        JSONObject test=selected.optJSONObject("testCommand");
        for(String url:test==null?downloadUrls(selected):Collections.singletonList("")){
            HttpURLConnection connection=null;
            try{
                connection=test==null?open(url):testConnection(test);
                int code=connection.getResponseCode();
                if(code!=200)throw new IOException("Pobieranie HTTP "+code);
                MessageDigest digest=MessageDigest.getInstance("SHA-256");
                long count=0;
                try(InputStream in=connection.getInputStream();OutputStream out=new FileOutputStream(file)){
                    byte[] buffer=new byte[32768];
                    for(int n;(n=in.read(buffer))!=-1;){
                        count+=n;
                        if(count>150L*1024*1024)throw new IOException("APK przekracza 150 MB");
                        out.write(buffer,0,n);
                        digest.update(buffer,0,n);
                    }
                }
                String expected=selected.optString("digest");
                StringBuilder hash=new StringBuilder("sha256:");
                for(byte b:digest.digest())hash.append(String.format(Locale.ROOT,"%02x",b));
                if(expected.startsWith("sha256:")&&!expected.equalsIgnoreCase(hash.toString()))
                    throw new IOException("Suma SHA256 nie pasuje");
                return file;
            }catch(Exception e){failure=e;file.delete();}
            finally{if(connection!=null)connection.disconnect();}
        }
        throw failure;
    }

    private void beginDownload(JSONObject selected,boolean rollback){beginDownload(selected,rollback,false);}
    private synchronized void beginDownload(JSONObject selected,boolean rollback,boolean remote){
        if(busy||selected==null)return;
        busy=true;
        ready=null;
        status="Pobieram APK…";
        if(remote)UpdateTrace.log(activity,status,false);
        worker.execute(()->{
            try{
                File file=fetchUpdate(selected);
                int flags=Build.VERSION.SDK_INT>=28?PackageManager.GET_SIGNING_CERTIFICATES:PackageManager.GET_SIGNATURES;
                PackageInfo archive=activity.getPackageManager().getPackageArchiveInfo(file.getAbsolutePath(),flags);
                PackageInfo current=installed();
                if(archive==null||!activity.getPackageName().equals(archive.packageName))
                    throw new IOException("APK należy do innej edycji aplikacji");
                long next=Build.VERSION.SDK_INT>=28?archive.getLongVersionCode():archive.versionCode;
                long old=Build.VERSION.SDK_INT>=28?current.getLongVersionCode():current.versionCode;
                JSONObject test=selected.optJSONObject("testCommand");
                if(test!=null&&next!=test.getJSONObject("test").getLong("versionCode"))throw new IOException("Inna wersja niż zlecona");
                if(next<=old)throw new IOException("APK nie jest nowszy od zainstalowanego");
                if(!sameSigners(archive,current))throw new IOException("Ten pakiet ma inny podpis aplikacji");
                ready=file;
                if(remote){
                    activity.getSharedPreferences("updates",0).edit().putInt("deferredBuild",BuildConfig.VERSION_CODE).putString("deferredTest",test==null?"":test.toString()).apply();
                    status="Aktualizacja pobrana. Sprawdzam zapis stanu kursu.";
                    UpdateTrace.log(activity,status,false);
                    queue.waitForSnapshot(file,version,worker,()->installFile(file),()->{
                        synchronized(this){busy=false;finishRemoteQueue();}
                    });
                    return;
                }
                status=rollback?"Wersja ratunkowa sprawdzona. Zainstaluj ją bez usuwania aplikacji.":"APK sprawdzony. Naciśnij Zainstaluj aktualizację.";
            }catch(Exception e){status="Nie przygotowano instalacji: "+e.getMessage();
                if(remote){
                    String detail=String.valueOf(e.getMessage());
                    if(!detail.matches("Pobieranie HTTP [0-9]+|Suma SHA256 nie pasuje|Inna wersja niż zlecona|Ten pakiet ma inny podpis aplikacji|APK nie jest nowszy od zainstalowanego|Brak folderu aktualizacji"))
                        detail=e.getClass().getSimpleName();
                    UpdateTrace.log(activity,"Błąd przygotowania APK · "+detail,e instanceof IOException&&!detail.contains("podpis")&&!detail.contains("nowszy"));
                }}
            finally{if(!remote||ready==null){busy=false;finishRemoteQueue();}}
        });
    }
    private boolean sameSigners(PackageInfo a,PackageInfo b){android.content.pm.Signature[] first,second;if(Build.VERSION.SDK_INT>=28){if(a.signingInfo==null||b.signingInfo==null)return false;first=a.signingInfo.hasMultipleSigners()?a.signingInfo.getApkContentsSigners():a.signingInfo.getSigningCertificateHistory();second=b.signingInfo.hasMultipleSigners()?b.signingInfo.getApkContentsSigners():b.signingInfo.getSigningCertificateHistory();}else{first=a.signatures;second=b.signatures;}if(first==null||second==null)return false;Set<String> x=new HashSet<>(),y=new HashSet<>();for(android.content.pm.Signature s:first)x.add(s.toCharsString());for(android.content.pm.Signature s:second)y.add(s.toCharsString());if(first.length>1||second.length>1)return x.equals(y);x.retainAll(y);return !x.isEmpty();}
    @JavascriptInterface public void install(){File file=ready;if(file==null||busy)return;installFile(file);}
    private void installFile(File file){activity.runOnUiThread(()->{try{if(Build.VERSION.SDK_INT>=26&&!activity.getPackageManager().canRequestPackageInstalls()){status="Zezwól Androidowi na instalację z SRGMobile, wróć i naciśnij Zainstaluj ponownie.";activity.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:"+activity.getPackageName())));return;}Uri uri=FileProvider.getUriForFile(activity,activity.getPackageName()+".updates",file);activity.startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(uri,"application/vnd.android.package-archive").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));}catch(Exception e){status="Nie otwarto instalatora: "+e.getMessage();}});}
    public void close(){queue.close();worker.shutdownNow();}
}
