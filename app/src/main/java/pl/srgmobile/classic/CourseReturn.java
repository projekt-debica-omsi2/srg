package pl.srgmobile.classic;

import android.app.*;
import android.content.*;

public final class CourseReturn extends BroadcastReceiver {
    static void arm(Context c,boolean active){
        c.getSharedPreferences("updates",0).edit()
            .putLong("courseUpdateAt",active?System.currentTimeMillis():0)
            .putInt("courseUpdateBuild",BuildConfig.VERSION_CODE).commit();
    }
    static void opened(Context c){
        SharedPreferences p=c.getSharedPreferences("updates",0);
        if(p.getInt("courseUpdateBuild",0)!=BuildConfig.VERSION_CODE){
            p.edit().remove("courseUpdateAt").apply();
            c.getSystemService(NotificationManager.class).cancel(8796);
        }
    }
    @Override public void onReceive(Context c,Intent intent){
        if(!Intent.ACTION_MY_PACKAGE_REPLACED.equals(intent.getAction()))return;
        SharedPreferences p=c.getSharedPreferences("updates",0);
        long age=System.currentTimeMillis()-p.getLong("courseUpdateAt",0);
        if(age<0||age>3600000L||p.getInt("courseUpdateBuild",0)>=BuildConfig.VERSION_CODE)return;
        Intent launch=new Intent(c,MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK
            |Intent.FLAG_ACTIVITY_CLEAR_TOP|Intent.FLAG_ACTIVITY_SINGLE_TOP);
        NotificationManager n=c.getSystemService(NotificationManager.class);
        n.createNotificationChannel(new NotificationChannel("course_return","Powrót do kursu",NotificationManager.IMPORTANCE_DEFAULT));
        if(n.areNotificationsEnabled())n.notify(8796,new Notification.Builder(c,"course_return")
            .setSmallIcon(android.R.drawable.ic_media_play).setContentTitle("SRGMobile · Wróć do kursu")
            .setContentText("Zainstalowano "+BuildConfig.VERSION_NAME+". Dotknij, aby otworzyć sterownik.")
            .setContentIntent(PendingIntent.getActivity(c,8796,launch,PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT))
            .setAutoCancel(true).setTimeoutAfter(3600000L).build());
        try { c.startActivity(launch); } catch(RuntimeException ignored){ /* Notification remains available. */ }
    }
}
