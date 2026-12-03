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
    private volatile String status="Sprawdzanie aktualizacji jest opcjonalne",version="";private volatile JSONObject asset,previous;private volatile boolean busy=false;private File ready;
    ApkUpdates(Activity a){activity=a;if(a.getSharedPreferences("updates",0).getBoolean("automatic",false))check();}
    static boolean matchesEdition(String name,String pkg){String n=name.toLowerCase(Locale.ROOT);if(!n.startsWith("srgmobile")||!n.endsWith(".apk"))return false;boolean gps=n.contains("testgps"),pub=n.contains("public"),test=n.contains("test");if(pkg.endsWith(".testgps"))return gps&&!pub;if(pkg.endsWith(".publicapp"))return pub&&!gps;if(pkg.endsWith(".test"))return test&&!gps&&!pub;return !gps&&!pub&&!test;}
    static int[] semver(String text){Matcher m=Pattern.compile("(\\d+)\\.(\\d+)\\.(\\d+)").matcher(text);if(!m.find())return new int[]{0,0,0};try{return new int[]{Integer.parseInt(m.group(1)),Integer.parseInt(m.group(2)),Integer.parseInt(m.group(3))};}catch(Exception e){return new int[]{0,0,0};}}
    static boolean newer(String candidate,String installed){int[] a=semver(candidate),b=semver(installed);for(int i=0;i<3;i++)if(a[i]!=b[i])return a[i]>b[i];return false;}
    private PackageInfo installed() throws Exception{return activity.getPackageManager().getPackageInfo(activity.getPackageName(),(Build.VERSION.SDK_INT>=28?PackageManager.GET_SIGNING_CERTIFICATES:PackageManager.GET_SIGNATURES));}
    private HttpURLConnection open(String url) throws Exception{HttpURLConnection c=(HttpURLConnection)new URL(url).openConnection();c.setConnectTimeout(15000);c.setReadTimeout(30000);c.setRequestProperty("User-Agent","SRGMobile-Update");c.setRequestProperty("Accept","application/vnd.github+json");return c;}
    @JavascriptInterface public String state(){try{return new JSONObject().put("status",status).put("version",version).put("previousAvailable",previous!=null).put("previousVersion",previous==null?"":previous.optString("name")).put("available",asset!=null).put("ready",ready!=null).put("busy",busy).put("automatic",activity.getSharedPreferences("updates",0).getBoolean("automatic",false)).toString();}catch(Exception e){return "{}";}}
    @JavascriptInterface public void automatic(boolean value){activity.getSharedPreferences("updates",0).edit().putBoolean("automatic",value).apply();}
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
    private String signerHash(PackageInfo info) throws Exception {
        android.content.pm.Signature[] signatures=Build.VERSION.SDK_INT>=28?info.signingInfo.getApkContentsSigners():info.signatures;
        if(signatures==null||signatures.length!=1)throw new IOException("Nieznany podpis aplikacji");
        StringBuilder out=new StringBuilder();for(byte b:MessageDigest.getInstance("SHA-256").digest(signatures[0].toByteArray()))out.append(String.format(Locale.ROOT,"%02x",b));return out.toString();
    }
    private JSONObject compatibleHostedUpdate() throws Exception {
        Exception failure=null;
        for(String base:new String[]{HOST,BACKUP}){
            HttpURLConnection c=null;
            try{c=open(base+"srg-controller-updates.js");if(c.getResponseCode()!=200)throw new IOException("Katalog HTTP "+c.getResponseCode());
                ByteArrayOutputStream out=new ByteArrayOutputStream();try(InputStream in=c.getInputStream()){byte[] b=new byte[4096];int n;while((n=in.read(b))!=-1){if(out.size()+n>100000)throw new IOException("Za duży katalog");out.write(b,0,n);}}
                PackageInfo info=installed();return selectCatalog(new JSONObject(out.toString("UTF-8")),activity.getPackageName(),signerHash(info),Build.VERSION.SDK_INT>=28?info.getLongVersionCode():info.versionCode,Build.VERSION.SDK_INT);
            }catch(Exception e){failure=e;}finally{if(c!=null)c.disconnect();}
        }
        throw failure;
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
    @JavascriptInterface public synchronized void check(){if(busy)return;busy=true;status="Sprawdzam aktualizację i poprzednią wersję…";worker.execute(()->{HttpURLConnection c=null;try{
        JSONObject hosted=null;try{hosted=compatibleHostedUpdate();}catch(Exception ignored){}
        if(hosted!=null){asset=hosted;previous=null;version=hosted.optString("name");ready=null;status="Dostępna zgodna aktualizacja: "+version;return;}
        c=open(API);if(c.getResponseCode()!=200)throw new IOException("GitHub HTTP "+c.getResponseCode());String body;
        try(InputStream in=c.getInputStream()){ByteArrayOutputStream out=new ByteArrayOutputStream();byte[] buf=new byte[16384];int n;while((n=in.read(buf))!=-1){out.write(buf,0,n);if(out.size()>4*1024*1024)throw new IOException("Za duża lista wydań");}body=new String(out.toByteArray(),java.nio.charset.StandardCharsets.UTF_8);}
        String current=installed().versionName;JSONObject selection=select(new JSONArray(body),activity.getPackageName(),current);
        asset=selection.optJSONObject("latest");previous=selection.optJSONObject("previous");version=asset==null?"":asset.optString("name");ready=null;
        status=asset!=null?"Dostępna aktualizacja: "+version:current.contains("rollback")?"Działa wersja ratunkowa. Można ją zaktualizować kolejnym nowszym wydaniem.":"Masz aktualną wersję aplikacji.";
        if(previous!=null)status+=" Dostępny powrót o jedną wersję, bez odinstalowywania.";
    }catch(Exception e){status="Nie sprawdzono aktualizacji: "+e.getMessage();}finally{if(c!=null)c.disconnect();busy=false;}});}
    @JavascriptInterface public synchronized void download(){beginDownload(asset,false);}
    @JavascriptInterface public synchronized void downloadPrevious(){beginDownload(previous,true);}
    private synchronized void beginDownload(JSONObject selected,boolean rollback){if(busy||selected==null)return;busy=true;status="Pobieram APK…";worker.execute(()->{HttpURLConnection c=null;try{String url=selected.getString("browser_download_url");if(!(url.startsWith(DOWNLOAD)||url.startsWith(HOST)||url.startsWith(BACKUP)))throw new IOException("Nieprawidłowe źródło APK");c=open(url);if(c.getResponseCode()!=200)throw new IOException("Pobieranie HTTP "+c.getResponseCode());File dir=new File(activity.getCacheDir(),"updates");dir.mkdirs();File file=new File(dir,"SRGMobile-update.apk");MessageDigest digest=MessageDigest.getInstance("SHA-256");long count=0;try(InputStream in=c.getInputStream();OutputStream out=new FileOutputStream(file)){byte[] buffer=new byte[32768];int n;while((n=in.read(buffer))!=-1){count+=n;if(count>150L*1024*1024)throw new IOException("APK przekracza150MB");out.write(buffer,0,n);digest.update(buffer,0,n);}}String expected=selected.optString("digest");StringBuilder hash=new StringBuilder();for(byte b:digest.digest())hash.append(String.format(Locale.ROOT,"%02x",b));if(expected.startsWith("sha256:")&&!expected.equals("sha256:"+hash))throw new IOException("Suma SHA256 nie pasuje");PackageInfo archive=activity.getPackageManager().getPackageArchiveInfo(file.getAbsolutePath(),(Build.VERSION.SDK_INT>=28?PackageManager.GET_SIGNING_CERTIFICATES:PackageManager.GET_SIGNATURES));PackageInfo current=installed();if(archive==null||!activity.getPackageName().equals(archive.packageName))throw new IOException("APK należy do innej wersji aplikacji");long next=Build.VERSION.SDK_INT>=28?archive.getLongVersionCode():archive.versionCode,old=Build.VERSION.SDK_INT>=28?current.getLongVersionCode():current.versionCode;if(next<=old)throw new IOException("APK nie jest nowszy od zainstalowanego");if(!sameSigners(archive,current))throw new IOException("Ten pakiet ma inny podpis. Potrzebujesz aktualizacji dla starszego podpisu — nie usuwaj aplikacji ani danych");ready=file;status=rollback?"Wersja ratunkowa sprawdzona. Zainstaluj ją bez usuwania aplikacji. Kolejna aktualizacja będzie dostępna przy nowszym wydaniu.":"APK sprawdzony. Naciśnij Zainstaluj aktualizację.";}catch(Exception e){ready=null;status="Nie przygotowano instalacji: "+e.getMessage();}finally{if(c!=null)c.disconnect();busy=false;}});}
    private boolean sameSigners(PackageInfo a,PackageInfo b){android.content.pm.Signature[] first,second;if(Build.VERSION.SDK_INT>=28){if(a.signingInfo==null||b.signingInfo==null)return false;first=a.signingInfo.hasMultipleSigners()?a.signingInfo.getApkContentsSigners():a.signingInfo.getSigningCertificateHistory();second=b.signingInfo.hasMultipleSigners()?b.signingInfo.getApkContentsSigners():b.signingInfo.getSigningCertificateHistory();}else{first=a.signatures;second=b.signatures;}if(first==null||second==null)return false;Set<String> x=new HashSet<>(),y=new HashSet<>();for(android.content.pm.Signature s:first)x.add(s.toCharsString());for(android.content.pm.Signature s:second)y.add(s.toCharsString());if(first.length>1||second.length>1)return x.equals(y);x.retainAll(y);return !x.isEmpty();}
    @JavascriptInterface public void install(){File file=ready;if(file==null)return;activity.runOnUiThread(()->{try{if(Build.VERSION.SDK_INT>=26&&!activity.getPackageManager().canRequestPackageInstalls()){status="Zezwól Androidowi na instalację z SRGMobile, wróć i naciśnij Zainstaluj ponownie.";activity.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:"+activity.getPackageName())));return;}Uri uri=FileProvider.getUriForFile(activity,activity.getPackageName()+".updates",file);activity.startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(uri,"application/vnd.android.package-archive").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));}catch(Exception e){status="Nie otwarto instalatora: "+e.getMessage();}});}
    public void close(){worker.shutdownNow();}
}
