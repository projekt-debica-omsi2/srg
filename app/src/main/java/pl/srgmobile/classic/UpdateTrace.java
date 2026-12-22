package pl.srgmobile.classic;

import android.content.Context;
import android.content.SharedPreferences;
import org.json.JSONObject;

// Keep only the update descriptor and short diagnostic messages, never fleet credentials.
final class UpdateTrace {
    private static SharedPreferences prefs(Context c){return c.getSharedPreferences("updateTrace",0);}
    static synchronized void start(Context c,JSONObject command){
        prefs(c).edit().clear().putLong("id",command.optLong("updateId"))
            .putInt("build",BuildConfig.VERSION_CODE).putString("command",command.toString())
            .putInt("attempt",1).putString("message","Odebrano zlecenie").apply();
    }
    static synchronized void log(Context c,String message,boolean retry){
        SharedPreferences p=prefs(c);
        if(!p.contains("id"))return;
        int n=p.getInt("attempt",1);
        long due=0;
        if(retry && n<4){
            int minutes=1<<(n-1);
            due=System.currentTimeMillis()+minutes*60000L;
            message+=" · ponowienie za "+minutes+" min";
        }else if(retry)message+=" · wykorzystano limit prób";
        p.edit().putString("message",message).putLong("due",due).apply();
    }
    static synchronized JSONObject poll(Context c,JSONObject payload)throws Exception{
        SharedPreferences p=prefs(c);
        if(!p.contains("id")||p.getLong("id",0)!=payload.optLong("ack"))return null;
        if(p.getInt("build",0)!=BuildConfig.VERSION_CODE){
            payload.put("updateLog","Uruchomiono wersję "+BuildConfig.VERSION_NAME);
            return null;
        }
        int n=p.getInt("attempt",1);
        payload.put("updateLog","Próba "+n+" · "+p.getString("message",""));
        long due=p.getLong("due",0);
        if(due==0||System.currentTimeMillis()<due)return null;
        JSONObject command=new JSONObject(p.getString("command","{}"));
        p.edit().putLong("due",0).putInt("attempt",n+1).putString("message","Ponawiam").apply();
        return command;
    }
}
