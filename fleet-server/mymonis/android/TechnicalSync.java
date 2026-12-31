package pl.matixi.mymonis;

import android.content.Context;
import android.database.sqlite.SQLiteDatabase;
import android.database.DatabaseUtils;
import java.io.*;
import java.net.*;
import org.json.*;

public final class TechnicalSync {
    private static volatile long next;
    public static synchronized void update(Context c) {
        long now=android.os.SystemClock.elapsedRealtime();
        if(now<next)return;
        next=now+60000;
        File db=c.getDatabasePath("debica-rzeszow-29.db");
        if(!db.exists())return;
        new Thread(()->{
            try {
                JSONArray rows=read();
                try(SQLiteDatabase d=SQLiteDatabase.openDatabase(db.getPath(),null,SQLiteDatabase.OPEN_READWRITE)){
                    d.beginTransactionNonExclusive();
                    try {
                        for(int i=0;i<rows.length();i++)add(d,rows.getJSONObject(i));
                        d.setTransactionSuccessful();
                    } finally {d.endTransaction();}
                }
            } catch(Exception e){android.util.Log.w("MKS","Route sync failed",e);}
        },"MKS-routes").start();
    }
    private static JSONArray read() throws Exception {
        HttpURLConnection c=(HttpURLConnection)new URL("http://matixi.pl:8790/mymonis/technical-routes.json").openConnection();
        c.setConnectTimeout(4000);c.setReadTimeout(6000);c.setUseCaches(false);
        try(Reader in=new InputStreamReader(c.getInputStream(),"UTF-8")){
            StringBuilder b=new StringBuilder(); char[] data=new char[4096];int n;
            while((n=in.read(data))!=-1){b.append(data,0,n);if(b.length()>250000)throw new IOException();}
            return new JSONArray(b.toString());
        } finally {c.disconnect();}
    }
    private static void add(SQLiteDatabase db,JSONObject r)throws Exception {
        int trip=r.getInt("trip");if(trip<=0||trip>99999)return;
        String variant="MKS-"+trip, label=r.getString("label");
        if(!label.matches("[A-ZĄĆĘŁŃÓŚŹŻ .-]{3,60}"))return;
        if(DatabaseUtils.longForQuery(db,"SELECT count(*) FROM kierunki WHERE numer='_    ' AND war_trasy=?",new String[]{variant})>0)return;
        JSONArray ids=r.getJSONArray("stops");
        if(ids.length()<2||ids.length()>100)return;
        StringBuilder route=new StringBuilder();
        for(int i=0;i<ids.length();i++){
            int sid=ids.getInt(i);
            if(sid<1||sid>=10000000||DatabaseUtils.longForQuery(db,"SELECT count(*) FROM przystanki WHERE id=?",new String[]{""+sid})!=1)return;
            if(i>0)route.append(",");
            route.append(sid);
        }
        db.execSQL("INSERT INTO kierunki VALUES('_    ',?,?,'T','T','A',?,1001,?,?,0,0)",new Object[]{variant,label,route.toString(),800000+trip,label});
        db.execSQL("INSERT OR IGNORE INTO SRG_CITY_ROUTES VALUES('Dębica','_    ',?)",new Object[]{variant});
        for(int i=0;i<ids.length();i++)db.execSQL("UPDATE przystanki SET linieA=trim(coalesce(linieA,'')||',_',',') WHERE id=? AND instr(','||coalesce(linieA,'')||',',',_,')=0",new Object[]{ids.getInt(i)});
    }
}
