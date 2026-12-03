package pl.matixi.srgpulpit;

import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import androidx.core.content.FileProvider;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Manual, edition-preserving signed APK updates. Each installation is confirmed by Android. */
public final class UpdatesActivity extends Activity {
    private static final String[] BASES={"http://matixi.pl:8790/do-pobrania/","http://81.162.211.211:8790/do-pobrania/"};
    private static final Set<String> PACKAGES=new HashSet<>(Arrays.asList("pl.matixi.srgpulpit","pl.srgmobile.classic.lcd23","pl.srgmobile.testgps","pl.srgmobile.test","pl.srgmobile.publicapp"));
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private final List<JSONObject> available=new ArrayList<>(),ready=new ArrayList<>();
    private String base=BASES[0];
    private TextView status;
    private Button check,download,install;
    private volatile boolean closed,busy;
    private boolean installing;
    private int dp(int x){return Math.round(x*getResources().getDisplayMetrics().density);}

    @Override public void onCreate(Bundle state){
        super.onCreate(state);getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        if(getSharedPreferences("shell",MODE_PRIVATE).getBoolean("immersive",true))getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY|View.SYSTEM_UI_FLAG_FULLSCREEN|View.SYSTEM_UI_FLAG_HIDE_NAVIGATION);
        LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setPadding(dp(16),dp(12),dp(16),dp(12));root.setBackgroundColor(0xff07100c);
        TextView title=new TextView(this);title.setText("Aktualizacje SRG i pulpitu");title.setTextSize(23);title.setTextColor(-1);root.addView(title);
        ScrollView scroll=new ScrollView(this);status=new TextView(this);status.setTextSize(17);status.setTextColor(-1);status.setPadding(0,dp(16),0,dp(16));scroll.addView(status);root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        check=button(root,"Sprawdź aktualizacje",this::check);
        download=button(root,"Pobierz wszystkie aktualizacje",this::download);
        install=button(root,"Zainstaluj pobrane",this::installNext);
        button(root,"Wróć",this::finish);setContentView(root);
        message(installedSummary()+"\nSprawdzanie i pobieranie wymaga internetu. Instalację każdej aplikacji zatwierdzisz osobno w Androidzie.");
    }
    private Button button(LinearLayout root,String text,Runnable action){Button b=new Button(this);b.setText(text);b.setAllCaps(false);b.setMinHeight(dp(52));b.setOnClickListener(v->action.run());root.addView(b);return b;}
    private String installedSummary(){StringBuilder s=new StringBuilder("Zainstalowane:\n");for(String pkg:PACKAGES)try{PackageInfo p=installed(pkg);s.append(getPackageManager().getApplicationLabel(p.applicationInfo)).append(" ").append(p.versionName).append('\n');}catch(PackageManager.NameNotFoundException ignored){}return s.toString();}
    private int flags(){return Build.VERSION.SDK_INT>=28?PackageManager.GET_SIGNING_CERTIFICATES:PackageManager.GET_SIGNATURES;}
    private PackageInfo installed(String pkg)throws PackageManager.NameNotFoundException{return getPackageManager().getPackageInfo(pkg,flags());}
    private long code(PackageInfo p){return Build.VERSION.SDK_INT>=28?p.getLongVersionCode():p.versionCode;}
    private void message(String value){runOnUiThread(()->{if(closed)return;status.setText(value);check.setEnabled(!busy&&!installing);download.setEnabled(!busy&&!installing&&!available.isEmpty());install.setEnabled(!busy&&!installing&&!ready.isEmpty());});}
    private HttpURLConnection open(String url)throws IOException{HttpURLConnection c=(HttpURLConnection)new URL(url).openConnection();c.setInstanceFollowRedirects(false);c.setConnectTimeout(15000);c.setReadTimeout(30000);c.setUseCaches(false);c.setRequestProperty("User-Agent","SRG-Pulpit-Updates");return c;}
    private JSONObject catalog(String root)throws Exception{
        HttpURLConnection c=open(root+"srg-apps-updates.js?t="+System.currentTimeMillis());
        try{if(c.getResponseCode()!=200)throw new IOException("HTTP "+c.getResponseCode());try(InputStream in=c.getInputStream();ByteArrayOutputStream out=new ByteArrayOutputStream()){byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1){if(out.size()+n>262144)throw new IOException("Za duży katalog aktualizacji");out.write(b,0,n);}return new JSONObject(out.toString("UTF-8"));}}finally{c.disconnect();}
    }
    private void check(){if(busy||installing)return;busy=true;message("Sprawdzam dostępne wersje…");worker.execute(()->{
        try{
            JSONObject data=null;Exception last=null;for(String root:BASES)try{data=catalog(root);base=root;break;}catch(Exception e){last=e;}
            if(data==null)throw last==null?new IOException("Brak odpowiedzi serwera"):last;
            if(data.optInt("schema")!=1)throw new IOException("Nieobsługiwany katalog");
            JSONArray entries=data.getJSONArray("apps");if(entries.length()>20)throw new IOException("Za dużo wpisów");
            List<JSONObject> next=new ArrayList<>();Set<String> seen=new HashSet<>();StringBuilder text=new StringBuilder(installedSummary()).append("\n");
            for(int i=0;i<entries.length();i++){
                JSONObject entry=entries.getJSONObject(i);String pkg=entry.optString("package"),file=entry.optString("file");
                if(!PACKAGES.contains(pkg)||!seen.add(pkg)||!file.matches("[A-Za-z0-9._-]+\\.apk")||!entry.optString("sha256").matches("[a-f0-9]{64}"))throw new IOException("Nieprawidłowy wpis aktualizacji");
                PackageInfo old;try{old=installed(pkg);}catch(PackageManager.NameNotFoundException ignored){continue;}
                if(entry.optLong("versionCode")>code(old)){
                    if(entry.optInt("minSdk",26)>Build.VERSION.SDK_INT){text.append("Wersja ").append(entry.optString("versionName")).append(" wymaga nowszego Androida.\n");continue;}
                    next.add(entry);text.append(getPackageManager().getApplicationLabel(old.applicationInfo)).append(": ").append(old.versionName).append(" → ").append(entry.optString("versionName")).append('\n');
                }
            }
            next.sort((a,b)->Boolean.compare(a.optString("package").equals(getPackageName()),b.optString("package").equals(getPackageName())));
            synchronized(available){available.clear();available.addAll(next);ready.clear();}
            busy=false;message(text.append(next.isEmpty()?"Wszystkie zainstalowane aplikacje są aktualne.":"Dostępnych aktualizacji: "+next.size()).toString());
        }catch(Exception e){busy=false;message("Nie sprawdzono aktualizacji: "+e.getMessage()+"\nZainstalowane aplikacje działają bez zmian.");}
    });}
    private boolean sameSigners(PackageInfo a,PackageInfo b){
        Signature[] x,y;
        if(Build.VERSION.SDK_INT>=28){if(a.signingInfo==null||b.signingInfo==null)return false;x=a.signingInfo.getApkContentsSigners();y=b.signingInfo.getApkContentsSigners();}else{x=a.signatures;y=b.signatures;}
        if(x==null||y==null)return false;Set<String> first=new HashSet<>(),second=new HashSet<>();for(Signature s:x)first.add(s.toCharsString());for(Signature s:y)second.add(s.toCharsString());return first.equals(second);
    }
    private File file(JSONObject entry){return new File(new File(getCacheDir(),"updates"),entry.optString("package")+".apk");}
    private void validate(JSONObject entry,File file)throws Exception{
        PackageInfo archive=getPackageManager().getPackageArchiveInfo(file.getAbsolutePath(),flags()),old=installed(entry.getString("package"));
        if(archive==null||!archive.packageName.equals(old.packageName)||code(archive)!=entry.getLong("versionCode")||code(archive)<=code(old))throw new IOException("Nieprawidłowa aplikacja lub wersja APK");
        if(archive.applicationInfo==null||archive.applicationInfo.minSdkVersion>Build.VERSION.SDK_INT)throw new IOException("APK wymaga nowszego Androida");
        if(!sameSigners(archive,old))throw new IOException("Podpis APK różni się od zainstalowanej aplikacji — nie odinstalowuj jej");
    }
    private void download(){if(busy||installing||available.isEmpty())return;busy=true;ready.clear();message("Pobieram aktualizacje…");worker.execute(()->{
        try{
            new File(getCacheDir(),"updates").mkdirs();List<JSONObject> all=new ArrayList<>(available);
            for(int i=0;i<all.size();i++){
                JSONObject entry=all.get(i);message("Pobieram "+(i+1)+"/"+all.size()+": "+entry.getString("file"));
                HttpURLConnection c=open(base+entry.getString("file"));File destination=file(entry);MessageDigest digest=MessageDigest.getInstance("SHA-256");long size=0;
                try{if(c.getResponseCode()!=200)throw new IOException("Pobieranie HTTP "+c.getResponseCode());try(InputStream in=c.getInputStream();FileOutputStream out=new FileOutputStream(destination)){byte[] buffer=new byte[32768];int n;while((n=in.read(buffer))!=-1){if(Thread.currentThread().isInterrupted())throw new IOException("Pobieranie przerwane");size+=n;if(size>150L*1024*1024)throw new IOException("APK przekracza 150 MB");out.write(buffer,0,n);digest.update(buffer,0,n);}}}finally{c.disconnect();}
                StringBuilder hash=new StringBuilder();for(byte b:digest.digest())hash.append(String.format(java.util.Locale.ROOT,"%02x",b));
                if(size!=entry.getLong("size")||!hash.toString().equals(entry.getString("sha256")))throw new IOException("Nieprawidłowa suma kontrolna APK");
                validate(entry,destination);ready.add(entry);
            }
            busy=false;message("Pobrano i sprawdzono "+ready.size()+" aktualizacji. Zatwierdź instalację każdej w Androidzie. Pulpit aktualizuje się na końcu.");
        }catch(Exception e){ready.clear();busy=false;message("Nie przygotowano instalacji: "+e.getMessage());}
    });}
    private void installNext(){
        if(busy||installing||ready.isEmpty())return;
        if(!getPackageManager().canRequestPackageInstalls()){
            message("Zezwól na instalowanie aplikacji z SRG Pulpit, wróć i ponownie naciśnij Zainstaluj pobrane.");
            try{startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:"+getPackageName())));}catch(RuntimeException e){message("Nadaj dostęp do instalowania aplikacji w ustawieniach Androida.");}return;
        }
        try{
            JSONObject entry=ready.get(0);validate(entry,file(entry));
            Uri uri=FileProvider.getUriForFile(this,getPackageName()+".updates",file(entry));
            installing=true;message("Zatwierdź w Androidzie instalację: "+entry.getString("file"));
            startActivityForResult(new Intent(Intent.ACTION_INSTALL_PACKAGE).setDataAndType(uri,"application/vnd.android.package-archive").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION).putExtra(Intent.EXTRA_RETURN_RESULT,true),50);
        }catch(Exception e){installing=false;message("Nie rozpoczęto instalacji: "+e.getMessage());}
    }
    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);if(request!=50||ready.isEmpty())return;installing=false;
        try{
            JSONObject entry=ready.get(0);
            if(code(installed(entry.getString("package")))<entry.getLong("versionCode")){message("Instalację przerwano. Możesz wznowić przyciskiem Zainstaluj pobrane.");return;}
            ready.remove(0);if(!ready.isEmpty())installNext();else{available.clear();message("Zakończono aktualizacje. Ustawienia aplikacji zachowane.");}
        }catch(Exception e){message("Sprawdź stan instalacji: "+e.getMessage());}
    }
    @Override protected void onDestroy(){closed=true;worker.shutdownNow();super.onDestroy();}
}
