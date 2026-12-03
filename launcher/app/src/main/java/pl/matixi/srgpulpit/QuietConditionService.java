package pl.matixi.srgpulpit;

import android.content.ComponentName;
import android.content.Context;
import android.net.Uri;
import android.service.notification.Condition;
import android.service.notification.ConditionProviderService;

/** An explicit persistent driver profile, independent of which application is visible. */
public final class QuietConditionService extends ConditionProviderService {
    private static volatile QuietConditionService instance;
    static Uri uri(Context context) { return Uri.parse("condition://"+context.getPackageName()+"/driver-profile"); }
    static boolean wanted(Context c) {
        android.content.SharedPreferences p=c.getSharedPreferences("shell",MODE_PRIVATE);
        return p.getBoolean("quiet",false)&&p.getString("mode","normal").equals("driver");
    }
    static void refresh(Context c) {
        if(instance!=null)instance.publish();
        else requestRebind(new ComponentName(c,QuietConditionService.class));
    }
    private void publish() {
        notifyCondition(new Condition(uri(this),"Profil Sterownik SRG",
            wanted(this)?Condition.STATE_TRUE:Condition.STATE_FALSE));
    }
    @Override public void onConnected(){instance=this;publish();}
    @Override public void onSubscribe(Uri uri){if(uri(this).equals(uri))publish();}
    @Override public void onUnsubscribe(Uri uri){}
    @Override public void onDestroy(){if(instance==this)instance=null;super.onDestroy();}
}
