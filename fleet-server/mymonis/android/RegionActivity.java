package pl.matixi.mymonis;
import android.app.Activity;
import android.os.Bundle;
import android.webkit.*;
import android.content.Intent;
import java.net.*;
import java.io.*;

public class RegionActivity extends Activity {
    private WebView web;
    private static final String BASE="https://region.invalid/";
    @Override public void onCreate(Bundle b){
        super.onCreate(b);
        web=new WebView(this);
        setContentView(web);
        WebSettings settings=web.getSettings();
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setDomStorageEnabled(true);
        settings.setJavaScriptEnabled(true);
        web.setWebViewClient(new WebViewClient(){
            public boolean shouldOverrideUrlLoading(WebView w,String url){
                if("mybus:classic".equals(url))
                    startActivity(new Intent().setClassName(RegionActivity.this,"com.taran.mybus.MainLoaderActivity"));
                return true;
            }
            public WebResourceResponse shouldInterceptRequest(WebView w,String url){
                if(url.matches("https://tile[.]openstreetmap[.]org/[0-9]+/[0-9]+/[0-9]+[.]png"))return null;
                try{
                    if(!url.startsWith(BASE))throw new IOException();
                    String path=url.substring(BASE.length());
                    if(path.matches("region[.]html|leaflet[.](js|css)|stops[.]json")){
                        String mime=path.endsWith("html")?"text/html":path.endsWith("css")?"text/css":path.endsWith("js")?"application/javascript":"application/json";
                        return new WebResourceResponse(mime,"UTF-8",getAssets().open(path));
                    }
                    if(!path.matches("vehicles|stop/-?[0-9]+"))throw new IOException();
                    String api=path.equals("vehicles")?"GetVehicles":"GetTimeTableReal?nBusStopId="+path.substring(5);
                    HttpURLConnection c=(HttpURLConnection)new URL("http://matixi.pl:8790/mymonis/wszystko/SchedulesService.svc/"+api).openConnection();
                    c.setConnectTimeout(4000);
                    c.setReadTimeout(7000);
                    c.setUseCaches(false);
                    c.setInstanceFollowRedirects(false);
                    if(c.getResponseCode()!=200){c.disconnect();throw new IOException();}
                    return new WebResourceResponse("application/xml","UTF-8",c.getInputStream());
                }catch(IOException ex){return new WebResourceResponse("text/plain","UTF-8",new ByteArrayInputStream(new byte[0]));}
            }
        });
        web.loadUrl(BASE+"region.html");
    }
    @Override public void onPause(){super.onPause();web.onPause();}
    @Override public void onResume(){super.onResume();web.onResume();}
    @Override public void onDestroy(){web.destroy();super.onDestroy();}
}
