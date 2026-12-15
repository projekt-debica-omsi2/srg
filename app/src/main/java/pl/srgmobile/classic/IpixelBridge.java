package pl.srgmobile.classic;

import android.Manifest;
import android.app.Activity;
import android.bluetooth.*;
import android.bluetooth.le.*;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.webkit.JavascriptInterface;
import org.json.*;
import java.util.*;

/** Optional BLE display; never touches audio profiles, pairing or fleet consent. */
final class IpixelBridge implements AutoCloseable {
    private static UUID uuid(String id){return UUID.fromString(id+"-0000-1000-8000-00805f9b34fb");}
    private static final UUID SERVICE=uuid("000000fa"),WRITE=uuid("0000fa02"),NOTIFY=uuid("0000fa03"),CCC=uuid("00002902");
    private final Context context;
    private java.lang.ref.WeakReference<Activity> activity;
    void attach(Activity a){activity=new java.lang.ref.WeakReference<>(a);}
    private final LedCycle cycle=new LedCycle();
    private long reconnectAt=0;
    private final SharedPreferences prefs;
    private final Handler handler=new Handler(Looper.getMainLooper());
    private final Map<String,String> devices=new LinkedHashMap<>();
    private final Set<String> incompatible=new HashSet<>();
    private BluetoothGatt gatt;private BluetoothGattCharacteristic writer;
    private BluetoothLeScanner scanner;private boolean autoScan;private boolean trySaved=true;private int chunkSize=20,offset=0,page=0;
    private byte[] packet;private boolean ready=false,waitingAck=false,closed=false;
    private long txSerial=0;private long nextPage=0;private String shown="",courseKey="",status="Wyłączona",deviceInfo="";
    private volatile JSONObject lcd=new JSONObject();
    IpixelBridge(Activity activity){this.context=activity.getApplicationContext();attach(activity);prefs=context.getSharedPreferences("ipixel",Context.MODE_PRIVATE);handler.post(tick);}
    void resume(){
        if(!enabled())return;
        if(!permitted()&&!prefs.getBoolean("askedDisplayAccess",false)){
            prefs.edit().putBoolean("askedDisplayAccess",true).apply();
            requestAccess();
        }
        if(permitted()){
            try{LedDisplayService.enabled(context,true);}catch(RuntimeException e){status="Usługa LED: "+e.getMessage();}
            reconnectAt=0;
        }
    }
    private BluetoothAdapter adapter(){BluetoothManager m=(BluetoothManager)context.getSystemService(Context.BLUETOOTH_SERVICE);return m==null?null:m.getAdapter();}
    private boolean permitted(){return Build.VERSION.SDK_INT<31?context.checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)==PackageManager.PERMISSION_GRANTED:context.checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT)==PackageManager.PERMISSION_GRANTED&&context.checkSelfPermission(Manifest.permission.BLUETOOTH_SCAN)==PackageManager.PERMISSION_GRANTED;}
    @JavascriptInterface public void requestAccess(){handler.post(()->{Activity a=activity.get();if(a==null)return;if(Build.VERSION.SDK_INT>=31&&!permitted())a.requestPermissions(new String[]{Manifest.permission.BLUETOOTH_SCAN,Manifest.permission.BLUETOOTH_CONNECT},731);else if(Build.VERSION.SDK_INT<31&&context.checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)!=PackageManager.PERMISSION_GRANTED)a.requestPermissions(new String[]{Manifest.permission.ACCESS_FINE_LOCATION},731);});}
    @JavascriptInterface public String state(){try{JSONObject j=new JSONObject();j.put("adsEnabled",prefs.getBoolean("adsEnabled",false));j.put("ads",new JSONArray(prefs.getString("adsJson","[\"Życzymy miłej podróży\"]")));j.put("enabled",enabled());j.put("seconds",prefs.getInt("seconds",5));j.put("address",prefs.getString("address",""));j.put("status",status);j.put("connected",ready);j.put("text",shown);j.put("info",deviceInfo);j.put("access",permitted());JSONArray a=new JSONArray();synchronized(devices){for(Map.Entry<String,String> e:devices.entrySet())a.put(new JSONObject().put("address",e.getKey()).put("name",e.getValue()));}j.put("devices",a);return j.toString();}catch(Exception e){return "{}";}}
    @JavascriptInterface public void configure(boolean enabled,int seconds){prefs.edit().putBoolean("enabled",enabled).putInt("seconds",seconds==10?10:5).apply();handler.post(()->{nextPage=0;try{LedDisplayService.enabled(context,enabled&&permitted());}catch(Exception e){status="Usługa LED: "+e.getMessage();}if(!enabled){stopScan();disconnect();status="Wyłączona";}else resume();});}
    @JavascriptInterface public void configureAds(boolean enabled,String json){try{JSONArray input=new JSONArray(json),out=new JSONArray();for(int i=0;i<Math.min(30,input.length());i++){String text=input.optString(i).trim();if(!text.isEmpty())out.put(text.substring(0,Math.min(120,text.length())));}if(out.length()==0)out.put("Życzymy miłej podróży");prefs.edit().putBoolean("adsEnabled",enabled).putString("adsJson",out.toString()).apply();}catch(Exception ignored){}}
    @JavascriptInterface public void scan(){handler.post(()->startScan(false));}
    private void startScan(boolean automatic){
        try{
            if(!permitted()){status="Przyznaj dostęp Bluetooth";return;}
            BluetoothAdapter a=adapter();
            if(a==null||!a.isEnabled()){status="Włącz Bluetooth na urządzeniu";return;}
            stopScan();
            synchronized(devices){devices.clear();}
            scanner=a.getBluetoothLeScanner();
            if(scanner==null)return;
            autoScan=automatic;
            scanner.startScan(scanCallback);
            status="Szukam tablicy iPixel…";
            handler.postDelayed(scanTimeout,10000);
        }catch(Exception e){stopScan();status="Skanowanie: "+e.getMessage();}
    }
    private final Runnable scanTimeout=this::stopScan;
    private final ScanCallback scanCallback=new ScanCallback(){
        @Override public void onScanResult(int type,ScanResult result){
            ScanRecord record=result.getScanRecord();
            if(record==null)return;
            String name=record.getDeviceName();
            List<android.os.ParcelUuid> services=record.getServiceUuids();
            boolean ipixel=services!=null&&services.contains(new android.os.ParcelUuid(SERVICE))
                ||name!=null&&name.toLowerCase(Locale.ROOT).contains("ipixel");
            String address=result.getDevice().getAddress();
            boolean remembered=address.equals(prefs.getString("address",""));
            if(ipixel||remembered||name!=null&&name.toUpperCase(Locale.ROOT).contains("LED")){
                synchronized(devices){devices.put(address,name==null?"Tablica iPixel":name);}
            }
            boolean ledName=name!=null&&name.toUpperCase(Locale.ROOT).startsWith("LED");
            if(ipixel||remembered||ledName)handler.post(()->{
                if(autoScan&&scanner!=null&&gatt==null&&enabled()&&!incompatible.contains(address))open(address);
            });
        }
        @Override public void onScanFailed(int code){handler.post(()->{stopScan();status="Błąd skanowania "+code;});}
    };
    private void stopScan(){
        handler.removeCallbacks(scanTimeout);
        if(scanner!=null){try{scanner.stopScan(scanCallback);}catch(Exception ignored){}scanner=null;}
        autoScan=false;
    }
    @JavascriptInterface public void connect(String address){handler.post(()->open(address));}
    private void open(String address){
        if(!enabled()||!permitted())return;
        try{
            BluetoothAdapter a=adapter();
            if(a==null||!a.isEnabled()){status="Bluetooth wyłączony";return;}
            stopScan();
            disconnect();
            BluetoothDevice d=a.getRemoteDevice(address);
            status="Łączenie z tablicą…";
            gatt=d.connectGatt(context,false,callback,BluetoothDevice.TRANSPORT_LE);
            BluetoothGatt attempt=gatt;
            handler.postDelayed(()->{if(!ready&&gatt==attempt){status="Ponawiam wyszukiwanie tablicy";disconnect();}},10000);
        }catch(Exception e){status="Połączenie: "+e.getMessage();}
    }
    private void discover(long now){
        if(!enabled()||!permitted()||gatt!=null||scanner!=null||now<reconnectAt)return;
        reconnectAt=now+12000;
        String saved=prefs.getString("address","");
        if(trySaved&&!saved.isEmpty()&&!incompatible.contains(saved))open(saved);
        else startScan(true);
        trySaved=!trySaved;
    }
    @JavascriptInterface public void test(){handler.post(()->{testUntil=System.currentTimeMillis()+15000;send("SRG TEST — DĘBICA");});}
    void publish(String json){try{lcd=new JSONObject(json);}catch(Exception ignored){}}
    boolean enabled(){return prefs.getBoolean("enabled",true);}
    private final BluetoothGattCallback callback=new BluetoothGattCallback(){
        @Override public void onConnectionStateChange(BluetoothGatt g,int code,int state){handler.post(()->{if(g!=gatt)return;if(code==BluetoothGatt.GATT_SUCCESS&&state==BluetoothProfile.STATE_CONNECTED){status="Odczytywanie usług…";g.discoverServices();}else{android.util.Log.i("SRG-iPixel","DISCONNECTED code="+code+" state="+state);status="Rozłączono ("+code+") — ponawiam połączenie";disconnect();reconnectAt=0;}});}
        @Override public void onServicesDiscovered(BluetoothGatt g,int code){handler.post(()->{if(g!=gatt)return;BluetoothGattService s=g.getService(SERVICE);BluetoothGattCharacteristic n=s==null?null:s.getCharacteristic(NOTIFY);writer=s==null?null:s.getCharacteristic(WRITE);if(code!=0||writer==null||n==null){status="To urządzenie nie udostępnia protokołu iPixel";if(code==0)incompatible.add(g.getDevice().getAddress());disconnect();return;}g.setCharacteristicNotification(n,true);BluetoothGattDescriptor d=n.getDescriptor(CCC);if(d==null){status="Brak powiadomień tablicy";disconnect();return;}d.setValue(BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE);if(!g.writeDescriptor(d)){status="Nie włączono odpowiedzi tablicy";disconnect();}});}
        @Override public void onDescriptorWrite(BluetoothGatt g,BluetoothGattDescriptor d,int code){handler.post(()->{if(g!=gatt)return;if(code!=0){status="Błąd odpowiedzi Bluetooth "+code;disconnect();return;}if(!g.requestMtu(512))connected();});}
        @Override public void onMtuChanged(BluetoothGatt g,int mtu,int code){handler.post(()->{if(g!=gatt)return;if(code==0)chunkSize=Math.min(180,Math.max(20,mtu-3));connected();});}
        @Override public void onCharacteristicWrite(BluetoothGatt g,BluetoothGattCharacteristic c,int code){handler.post(()->{if(g!=gatt||packet==null)return;if(code!=0||offset>=packet.length)android.util.Log.i("SRG-iPixel","WRITE status="+code+" offset="+offset+" total="+packet.length);if(code!=0){packet=null;waitingAck=false;status="Błąd zapisu BLE "+code;return;}handler.postDelayed(()->writeNext(),12);});}
        @Override public void onCharacteristicChanged(BluetoothGatt g,BluetoothGattCharacteristic c){byte[] b=c.getValue().clone();handler.post(()->{if(g!=gatt)return;android.util.Log.i("SRG-iPixel","RX "+hex(b));if(b.length>=5&&b[2]==1&&(b[3]&255)==128){int type=b[4]&255;deviceInfo="Typ matrycy "+type;}if(b.length>=5&&(b[2]==8&&(b[3]&255)==128||b[2]==0&&b[3]==1||b[2]==2&&b[3]==0)){if((b[b.length-1]&255)==1||(b[b.length-1]&255)==3){waitingAck=false;status="Połączono — tablica potwierdziła odbiór";}else{waitingAck=false;status="Tablica zgłosiła błąd: "+hex(b);}}});}
    };
    private static String hex(byte[] b){StringBuilder s=new StringBuilder();for(byte x:b)s.append(String.format(Locale.ROOT,"%02x ",x));return s.toString();}
    private void connected(){if(ready)return;prefs.edit().putString("address",gatt.getDevice().getAddress()).apply();ready=true;lastPanel=0;panelKey="";testUntil=0;status="Połączono — czekam na dane";shown="";nextPage=System.currentTimeMillis()+1500;Calendar c=Calendar.getInstance();sendRaw(new byte[]{8,0,1,(byte)128,(byte)c.get(Calendar.HOUR_OF_DAY),(byte)c.get(Calendar.MINUTE),(byte)c.get(Calendar.SECOND),0});}
    private void send(String text){if(!ready){status="Najpierw połącz tablicę";return;}if(packet!=null||waitingAck)return;shown=text;waitingAck=true;txSerial++;sendRaw(IpixelText.encode(text,lcd.optBoolean("ledScroll",false)));}
    private void sendRaw(byte[] bytes){if(packet!=null||!ready)return;packet=bytes;offset=0;android.util.Log.i("SRG-iPixel","TX length="+bytes.length+" text="+shown);writeNext();}
    private void writeNext(){if(packet==null||gatt==null||writer==null)return;if(offset>=packet.length){packet=null;if(waitingAck){long serial=txSerial;handler.postDelayed(()->{if(waitingAck&&txSerial==serial){waitingAck=false;status="Brak potwierdzenia tablicy — ostatnia plansza niepewna";}},8000);}return;}byte[] part=Arrays.copyOfRange(packet,offset,Math.min(packet.length,offset+chunkSize));offset+=part.length;writer.setWriteType(BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT);writer.setValue(part);if(!gatt.writeCharacteristic(writer)){packet=null;waitingAck=false;status="Bluetooth odrzucił zapis";}}
    private long testUntil=0;
    private long stopPress=0,stopUntil=0;
    /** Duży STOP przez 5 s od wysłania na tablicę; stare naciśnięcia sprzed połączenia są pomijane. */
    private boolean showStop(){
        StopModuleState stop=StopUsbLink.get(context).state();
        long now=android.os.SystemClock.elapsedRealtime(),press=stop.pressId();
        if(press!=stopPress){stopPress=press;if(stop.justPressed(now))stopUntil=now+StopModuleState.LED_STOP_MS;}
        return now<stopUntil;
    }
    private String panelKey="";private long panelStarted=0,lastPanel=0;
    private final Runnable tick=new Runnable(){public void run(){if(closed)return;long now=System.currentTimeMillis();discover(now);if(ready&&enabled()&&now>=testUntil&&packet==null&&!waitingAck){JSONObject frame;try{JSONObject source=new JSONObject(lcd.toString());source.put("ledAds",new JSONObject().put("enabled",prefs.getBoolean("adsEnabled",false)).put("texts",new JSONArray(prefs.getString("adsJson","[\"Życzymy miłej podróży\"]"))));frame=cycle.frame(source,now);if(showStop())frame=new JSONObject().put("ledKind","stop").put("ledText","STOP").put("kursId",String.valueOf(stopPress));}catch(Exception e){frame=lcd;}String text=frame.optString("ledText");if(text.isEmpty())text=new java.text.SimpleDateFormat("HH:mm",Locale.ROOT).format(new Date());String key=frame.optString("ledKind")+text+frame.optBoolean("ledScroll")+frame.optString("lcdConfig")+frame.optString("kursId")+":"+frame.optInt("aktualnyIndeks")+":"+(frame.optJSONObject("lcdManual")==null?"":frame.optJSONObject("lcdManual").optString("id"));if(!key.equals(panelKey)){panelKey=key;panelStarted=now;lastPanel=0;}boolean moving=frame.optString("ledKind").equals("clock")||frame.optBoolean("ledScroll");if(now-lastPanel>=(moving?400:1000)&&(!text.equals(shown)||moving||lastPanel==0)){shown=text;waitingAck=true;txSerial++;sendRaw(IpixelPanel.draw(frame,now-panelStarted));lastPanel=now;}}handler.postDelayed(this,500);}};
    private void disconnect(){ready=false;writer=null;packet=null;waitingAck=false;if(gatt!=null){BluetoothGatt old=gatt;gatt=null;try{old.disconnect();old.close();}catch(Exception ignored){}}}
    public void close(){closed=true;handler.removeCallbacksAndMessages(null);stopScan();disconnect();}
}
