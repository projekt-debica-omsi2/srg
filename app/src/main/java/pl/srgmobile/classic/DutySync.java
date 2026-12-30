package pl.srgmobile.classic;

import android.app.job.*;
import android.content.*;
import java.util.Base64;
import java.io.*;
import java.net.*;
import java.security.*;
import java.security.spec.X509EncodedKeySpec;
import org.json.*;

public final class DutySync extends JobService {
    private static final String PUB="MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAzTu+wc3FknDWRdV5YJJVjy9n8Uo/iFAZkZs3j6+gQRoOFXVZQNZRXUOcPBXhYkS9sN2Vkodf6XxV5eU4HR9EUYw7OyaRQtCrwy/rhEqyyQWfRHRI9MSIkU/zgQ7kO+5JpSx8NXuH+p6CLTruLJeUP07IpKt8b84SYL8A2qF/9DI4UFzQshIVKeyiHwJZZiKU73dNVgXd3sDLN8cWqVSkN5uzT8QGH53mwSwM+acUE4KU7ubIqp/I6ZlkKTJ5SlK8Sd76BWr2KtJcAjtgsgkSxTkxOyTFjO4nYPSwfMFuFQxs5zRzvSNKbfJ+YkSFY8vcfSkfefsg8qBGbQMMbQS2IQIDAQAB";
    private static volatile String status="RJ offline";
    private static final int JOB=1464;
    private static long last;
    private Thread worker;
    static SharedPreferences cache(Context c){return c.getSharedPreferences("fleetRJ",MODE_PRIVATE);}
    static void install(Context c){
        JobScheduler scheduler=c.getSystemService(JobScheduler.class);
        if(scheduler!=null && scheduler.getPendingJob(JOB)==null)
            scheduler.schedule(new JobInfo.Builder(JOB,new ComponentName(c,DutySync.class))
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPeriodic(1800000L).setPersisted(true).build());
        request(c,false);
    }
    static String status(){return status;}
    static synchronized void request(Context c,boolean manual){
        long now=android.os.SystemClock.elapsedRealtime();
        if(last!=0 && now-last<(manual?3000:600000))return;
        last=now;
        new Thread(()->sync(c.getApplicationContext()),"RJ").start();
    }
    static String verify(String envelope)throws Exception{
        JSONObject obj=new JSONObject(envelope);
        byte[] data=Base64.getDecoder().decode(obj.getString("payload"));
        Signature sig=Signature.getInstance("SHA256withRSA");
        sig.initVerify(KeyFactory.getInstance("RSA").generatePublic(new X509EncodedKeySpec(Base64.getDecoder().decode(PUB))));
        sig.update(data);
        if(!sig.verify(Base64.getDecoder().decode(obj.getString("signature"))))throw new SignatureException();
        return new String(data,"UTF-8");
    }
    static synchronized void sync(Context c){
        status="Sprawdzam RJ…";
        try{
            SharedPreferences p=cache(c);
            HttpURLConnection h=(HttpURLConnection)new URL("http://matixi.pl:8790/do-pobrania/srg-rj.js").openConnection();
            h.setConnectTimeout(8000);h.setReadTimeout(12000);h.setInstanceFollowRedirects(false);
            h.setUseCaches(false);
            h.setIfModifiedSince(p.getLong("mtime",0));
            try{
                if(h.getResponseCode()==304){status="RJ aktualny";return;}
                if(h.getResponseCode()!=200)throw new IOException();
                ByteArrayOutputStream buf=new ByteArrayOutputStream();
                try(InputStream in=h.getInputStream()){
                    byte[] b=new byte[16384];
                    for(int n;(n=in.read(b))!=-1;){
                        if(buf.size()+n>4100000 || Thread.currentThread().isInterrupted())throw new IOException();
                        buf.write(b,0,n);
                    }
                }
                String data=verify(buf.toString("UTF-8"));
                JSONArray next=new JSONArray(data),old=new JSONArray(p.getString("data","[]"));
                if(next.length()<old.length())throw new IOException();
                for(int i=0;i<old.length();i++)
                    if(!old.getJSONObject(i).toString().equals(next.getJSONObject(i).toString()))throw new IOException();
                if(next.length()>old.length() || !p.contains("data"))
                    if(!p.edit().putString("data",data).putInt("version",next.length()).putLong("mtime",h.getLastModified()).commit())throw new IOException();
                status="RJ aktualny";
            }finally{h.disconnect();}
        }catch(Exception e){status="RJ offline • "+e.getClass().getSimpleName();}
    }
    public boolean onStartJob(JobParameters params){
        worker=new Thread(()->{sync(this);if(!Thread.currentThread().isInterrupted())jobFinished(params,false);});
        worker.start();return true;
    }
    public boolean onStopJob(JobParameters params){if(worker!=null)worker.interrupt();return true;}
}
