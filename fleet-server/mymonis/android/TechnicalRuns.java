package pl.matixi.mymonis;

import android.app.Activity;
import android.app.AlertDialog;
import android.widget.*;
import android.view.*;
import java.net.*;
import java.io.*;

public final class TechnicalRuns {
    public static void attach(final Activity a) {
        int id=a.getResources().getIdentifier("etSearchRoute","id",a.getPackageName());
        View search=a.findViewById(id);
        if (search==null || !(search.getParent() instanceof LinearLayout)) return;
        LinearLayout box=(LinearLayout)search.getParent();
        Button button=new Button(a);
        button.setText("_   Przejazdy techniczne MKS · online");
        button.setAllCaps(false);
        button.setTextSize(15);
        button.setOnClickListener(v -> show(a));
        box.addView(button,box.indexOfChild(search)+1,new LinearLayout.LayoutParams(-1,-2));
    }
    private static void show(Activity a) {
        TextView text=new TextView(a);
        text.setTextSize(16);
        int p=(int)(18*a.getResources().getDisplayMetrics().density);
        text.setPadding(p,p,p,p);
        ScrollView scroll=new ScrollView(a);
        scroll.addView(text);
        AlertDialog dialog=new AlertDialog.Builder(a).setTitle("_   MKS Dębica")
            .setView(scroll).setPositiveButton("Zamknij",null).setNeutralButton("Odśwież",null).show();
        Button reload=dialog.getButton(AlertDialog.BUTTON_NEUTRAL);
        reload.setOnClickListener(v -> {
            reload.setEnabled(false);
            if(text.length()==0) text.setText("Pobieranie odjazdów…");
            new Thread(() -> {
                String result;
                try {result=read();}
                catch(Exception e){result="Nie udało się pobrać odjazdów. Spróbuj ponownie.";}
                final String message=result;
                a.runOnUiThread(() -> {
                    if(!dialog.isShowing() || a.isFinishing())return;
                    text.setText(message);
                    reload.setEnabled(true);
                });
            },"MKS-technical").start();
        });
        reload.performClick();
    }
    private static String read() throws IOException {
        HttpURLConnection c=(HttpURLConnection)new URL("http://matixi.pl:8790/mymonis/techniczne.txt").openConnection();
        c.setConnectTimeout(5000);
        c.setReadTimeout(7000);
        c.setUseCaches(false);
        try {
            if(c.getResponseCode()!=200 || !String.valueOf(c.getContentType()).startsWith("text/plain"))throw new IOException();
            try(Reader in=new InputStreamReader(c.getInputStream(),"UTF-8")) {
                StringBuilder out=new StringBuilder();
                char[] buf=new char[2048];
                int n;
                while((n=in.read(buf))!=-1) {
                    out.append(buf,0,n);
                    if(out.length()>150000)throw new IOException();
                }
                return out.toString();
            }
        } finally { c.disconnect(); }
    }
}

