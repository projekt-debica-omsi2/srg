package pl.srgmobile.classic;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import org.json.JSONObject;

/** Checks the hosted catalogue when Android grants a background execution window. */
public final class UpdateCheckJob extends JobService {
    private static final int ID=8795;
    private static final long INTERVAL=15*60*1000L;
    private JobParameters current;

    static void configure(Context context,boolean enabled){
        JobScheduler scheduler=context.getSystemService(JobScheduler.class);
        if(!enabled){
            scheduler.cancel(ID);
        }else if(scheduler.getPendingJob(ID)==null){
            scheduler.schedule(new JobInfo.Builder(ID,new ComponentName(context,UpdateCheckJob.class))
                    .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                    .setPeriodic(INTERVAL)
                    .setPersisted(true)
                    .build());
        }
    }

    private boolean enabled(){
        return getSharedPreferences("updates",0).getBoolean("automatic",false);
    }

    @Override public boolean onStartJob(JobParameters params){
        if(!enabled())return false;
        current=params;
        new Thread(()->{
            String version=null;
            try{
                JSONObject update=ApkUpdates.compatibleHostedUpdate(this,null);
                if(update!=null)version=update.optString("name");
            }catch(Exception e){
                android.util.Log.w("SRG-Updates","Background catalogue check failed",e);
            }
            String available=version;
            new Handler(Looper.getMainLooper()).post(()->{
                if(current!=params)return;
                current=null;
                if(enabled()&&available!=null)UpdateNotification.show(this,available);
                jobFinished(params,false);
            });
        },"SRG-UpdateCheck").start();
        return true;
    }

    @Override public boolean onStopJob(JobParameters params){
        if(current==params)current=null;
        return enabled();
    }
}
