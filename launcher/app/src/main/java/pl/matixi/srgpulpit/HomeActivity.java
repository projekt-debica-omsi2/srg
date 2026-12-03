package pl.matixi.srgpulpit;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.AutomaticZenRule;
import android.app.NotificationManager;
import android.app.role.RoleManager;
import android.content.BroadcastReceiver;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.pm.ResolveInfo;
import android.graphics.Color;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.net.Uri;
import android.provider.Settings;
import android.service.notification.ZenPolicy;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/** Local native launcher. No device administrator, AccessibilityService, root or network. */
public class HomeActivity extends Activity {
    private SharedPreferences prefs;
    private NotificationManager notifications;
    private TextView clock, status, profile;
    private CheckBox quiet, immersive;
    private LinearLayout content;
    private String battery = "";
    private boolean registered;
    private boolean settingsScreen;
    private final java.util.Map<String,Button> modeButtons=new java.util.LinkedHashMap<>();
    private AlertDialog setupDialog;
    private TextView setupStatus;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private static final List<String> SRG_PACKAGES = Arrays.asList(
        "pl.srgmobile.classic.lcd23", "pl.srgmobile.testgps", "pl.srgmobile.test", "pl.srgmobile.publicapp");
    private final Runnable ticker = new Runnable() {
        public void run() {
            clock.setText(battery + new SimpleDateFormat("HH:mm:ss", Locale.ROOT).format(new Date()));
            handler.postDelayed(this, 1000);
        }
    };
    private final BroadcastReceiver receiver = new BroadcastReceiver() {
        public void onReceive(Context c, Intent i) {
            int level=i.getIntExtra(BatteryManager.EXTRA_LEVEL,-1),scale=i.getIntExtra(BatteryManager.EXTRA_SCALE,-1);
            boolean present=i.getBooleanExtra(BatteryManager.EXTRA_PRESENT,false);
            battery=present&&level>=0&&scale>0
                ?Math.min(100,Math.round(level*100f/scale))+"%"+(i.getIntExtra(BatteryManager.EXTRA_STATUS,0)==BatteryManager.BATTERY_STATUS_CHARGING?" ⚡":"")+"   ":"";
            if(clock!=null)clock.setText(battery+new SimpleDateFormat("HH:mm:ss",Locale.ROOT).format(new Date()));
        }
    };

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        prefs=getSharedPreferences("shell",MODE_PRIVATE);
        notifications=getSystemService(NotificationManager.class);
        settingsScreen=this instanceof ShellSettingsActivity;
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(16),dp(12),dp(16),dp(12));root.setBackgroundColor(settingsScreen?Color.rgb(7,16,12):Color.TRANSPARENT);
        LinearLayout header=new LinearLayout(this);header.setGravity(Gravity.CENTER_VERTICAL);
        if(settingsScreen)header.addView(button("‹",this::finish),new LinearLayout.LayoutParams(dp(48),dp(52)));
        TextView title=text(settingsScreen?"Ustawienia":"SRG Pulpit",22);title.setSingleLine(true);title.setEllipsize(android.text.TextUtils.TruncateAt.END);
        header.addView(title,new LinearLayout.LayoutParams(0,dp(52),1));
        clock=text("",16);clock.setGravity(Gravity.END|Gravity.CENTER_VERTICAL);header.addView(clock);
        root.addView(header);
        ScrollView scroll=new ScrollView(this);scroll.setFillViewport(true);
        content=new LinearLayout(this);content.setOrientation(LinearLayout.VERTICAL);scroll.addView(content);
        root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        profile=text("",19);content.addView(profile);
        LinearLayout modes=new LinearLayout(this);
        modeButton(modes,"Sterownik","driver");modeButton(modes,"Multimedia","media");modeButton(modes,"Android","normal");
        content.addView(modes);
        if(settingsScreen){
            content.addView(button("Aktualizacje aplikacji",()->startActivity(new Intent(this,UpdatesActivity.class))));
            content.addView(button("Wybierz wersję SRG",()->launchSrg(true)));
        }else{
            content.addView(new View(this),new LinearLayout.LayoutParams(1,0,1));
            LinearLayout dock=new LinearLayout(this);dock.setGravity(Gravity.CENTER);
            dock.setBackgroundColor(0x88101c15);
            Button srgIcon=desktopIcon("SRGMobile",getDrawable(R.drawable.ic_launcher),()->launchSrg(false));
            srgIcon.setOnLongClickListener(v->{launchSrg(true);return true;});
            dock.addView(srgIcon,new LinearLayout.LayoutParams(0,dp(112),1));
            dock.addView(desktopIcon("Ustawienia",getDrawable(android.R.drawable.ic_menu_preferences),()->startActivity(new Intent(this,ShellSettingsActivity.class))),new LinearLayout.LayoutParams(0,dp(112),1));
            dock.addView(desktopIcon("Aplikacje",getDrawable(android.R.drawable.ic_menu_sort_by_size),()->pickApp(false)),new LinearLayout.LayoutParams(0,dp(112),1));
            dock.addView(desktopIcon("Multimedia",getDrawable(android.R.drawable.ic_media_play),()->pickApp(true)),new LinearLayout.LayoutParams(0,dp(112),1));
            content.addView(dock);
        }
        if(!settingsScreen){
            quiet=new CheckBox(this);quiet.setChecked(prefs.getBoolean("quiet",false));
        }else{
        quiet=new CheckBox(this);quiet.setText("Wyciszaj powiadomienia w trybie Sterownik");quiet.setTextColor(Color.WHITE);
        quiet.setChecked(prefs.getBoolean("quiet",false));quiet.setEnabled(Build.VERSION.SDK_INT>=29);
        quiet.setOnCheckedChangeListener((b,value)->{
            prefs.edit().putBoolean("quiet",value).apply();applyQuiet();
            if(value&&!access())openSettings(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS);
        });content.addView(quiet);
        content.addView(text("Wyciszanie w profilu Sterownik pozostaje aktywne także po otwarciu innej aplikacji. Zmień profil na Multimedia lub Android, aby je zakończyć. Alarmy i multimedia pozostają dozwolone.",14));
        immersive=new CheckBox(this);immersive.setText("Pełny ekran pulpitu");immersive.setTextColor(Color.WHITE);immersive.setChecked(prefs.getBoolean("immersive",true));
        immersive.setOnCheckedChangeListener((b,value)->{prefs.edit().putBoolean("immersive",value).apply();fullscreen();});content.addView(immersive);
        content.addView(button("Konfiguracja uprawnień",this::showSetup));
        content.addView(button("Ustaw jako ekran główny",this::requestHome));
        content.addView(button("Zmień domyślny pulpit Androida",()->openSettings(Settings.ACTION_HOME_SETTINGS)));
        content.addView(button("Ustawienia Androida",()->openSettings(Settings.ACTION_SETTINGS)));
        }
        status=text("",14);status.setVisibility(settingsScreen?View.VISIBLE:View.GONE);content.addView(status);
        if(settingsScreen)setContentView(root);
        else{
            android.widget.FrameLayout background=new android.widget.FrameLayout(this);background.setBackgroundColor(Color.rgb(7,16,12));
            android.widget.ImageView wallpaper=new android.widget.ImageView(this);wallpaper.setImageResource(R.drawable.srg_wallpaper);wallpaper.setScaleType(android.widget.ImageView.ScaleType.FIT_CENTER);wallpaper.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            background.addView(wallpaper,new android.widget.FrameLayout.LayoutParams(-1,-1));background.addView(root,new android.widget.FrameLayout.LayoutParams(-1,-1));setContentView(background);
        }
        try {Intent initial=registerReceiver(receiver,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));registered=true;if(initial!=null)receiver.onReceive(this,initial);}catch(RuntimeException ignored){}
        updateMode();
        if(!prefs.getBoolean("setupSeenV2",false))handler.postDelayed(()->{if(!isFinishing())showSetup();},400);
    }

    private int dp(int value){return Math.round(value*getResources().getDisplayMetrics().density);}
    private TextView text(String value,int sp){TextView v=new TextView(this);v.setText(value);v.setTextSize(sp);v.setTextColor(Color.WHITE);v.setPadding(0,dp(8),0,dp(8));return v;}
    private Button button(String label,Runnable action){Button b=new Button(this);b.setText(label);b.setAllCaps(false);b.setTextSize(17);b.setMinHeight(dp(54));b.setOnClickListener(v->action.run());return b;}
    private Button desktopIcon(String label,android.graphics.drawable.Drawable icon,Runnable action){
        Button b=button(label,action);b.setTextSize(13);b.setPadding(dp(4),dp(8),dp(4),dp(8));b.setMinWidth(0);b.setGravity(Gravity.CENTER);b.setBackgroundResource(android.R.drawable.list_selector_background);b.setTextColor(Color.WHITE);
        icon.setBounds(0,0,dp(52),dp(52));b.setCompoundDrawables(null,icon,null,null);b.setCompoundDrawablePadding(dp(6));return b;
    }
    private void modeButton(LinearLayout row,String name,String value){
        Button b=button(name,()->{prefs.edit().putString("mode",value).apply();updateMode();});b.setTextSize(13);
        modeButtons.put(value,b);b.setTextColor(Color.WHITE);row.addView(b,new LinearLayout.LayoutParams(0,dp(64),1));
    }
    private void updateMode(){
        String mode=prefs.getString("mode","normal");
        for(java.util.Map.Entry<String,Button> entry:modeButtons.entrySet())entry.getValue().setBackgroundTintList(android.content.res.ColorStateList.valueOf(entry.getKey().equals(mode)?0xff14783d:0xff24372d));
        profile.setText("Tryb: "+(mode.equals("driver")?"Sterownik":mode.equals("media")?"Multimedia":"Android"));
        applyQuiet();
    }
    private boolean access(){return notifications!=null&&notifications.isNotificationPolicyAccessGranted();}
    private void applyQuiet(){
        if(Build.VERSION.SDK_INT<29){status.setText("Wyciszanie profilu wymaga Androida 10 lub nowszego.");return;}
        if(!access()){status.setText(prefs.getBoolean("quiet",false)?"Nadaj SRG Pulpit dostęp do funkcji Nie przeszkadzać w ustawieniach Androida.":"Wyciszanie wyłączone.");return;}
        try {
            String id=prefs.getString("rule","");AutomaticZenRule rule=id.isEmpty()?null:notifications.getAutomaticZenRule(id);
            if(rule==null&&QuietConditionService.wanted(this)){
                rule=new AutomaticZenRule("SRG Pulpit — Sterownik",new ComponentName(this,QuietConditionService.class),QuietConditionService.uri(this),NotificationManager.INTERRUPTION_FILTER_PRIORITY,true);
                rule.setZenPolicy(new ZenPolicy.Builder().disallowAllSounds().allowMedia(true).allowAlarms(true).hideAllVisualEffects().build());
                id=notifications.addAutomaticZenRule(rule);if(id==null)throw new IllegalStateException("Nie utworzono reguły");prefs.edit().putString("rule",id).apply();
            }
            if(rule!=null)QuietConditionService.refresh(this);
            status.setText(rule!=null&&!rule.isEnabled()?"Reguła SRG jest wyłączona w ustawieniach Androida.":QuietConditionService.wanted(this)?"Wyciszanie profilu Sterownik włączone. Wyjątki systemowe mogą pozostać widoczne.":"Wyciszanie profilu Sterownik wyłączone.");
        }catch(RuntimeException e){status.setText("Nie włączono wyciszania: "+e.getMessage());}
    }
    private void fullscreen(){
        getWindow().getDecorView().setSystemUiVisibility(prefs.getBoolean("immersive",true)
            ?View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY|View.SYSTEM_UI_FLAG_FULLSCREEN|View.SYSTEM_UI_FLAG_HIDE_NAVIGATION|View.SYSTEM_UI_FLAG_LAYOUT_STABLE|View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN|View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION:View.SYSTEM_UI_FLAG_VISIBLE);
    }
    @Override public void onWindowFocusChanged(boolean value){super.onWindowFocusChanged(value);if(value)fullscreen();}
    @Override protected void onResume(){super.onResume();if(clock!=null){handler.removeCallbacks(ticker);ticker.run();fullscreen();updateMode();refreshSetup();}}
    @Override protected void onPause(){handler.removeCallbacks(ticker);super.onPause();}
    @Override protected void onNewIntent(Intent intent){super.onNewIntent(intent);setIntent(intent);}
    @Override public void onBackPressed(){if(settingsScreen){finish();return;}if(prefs.getString("mode","normal").equals("driver")){prefs.edit().putString("mode","normal").apply();updateMode();}else super.onBackPressed();}
    @Override protected void onDestroy(){handler.removeCallbacksAndMessages(null);if(registered)unregisterReceiver(receiver);super.onDestroy();}

    private void requestHome(){
        if(Build.VERSION.SDK_INT>=29){RoleManager roles=getSystemService(RoleManager.class);if(roles!=null&&roles.isRoleAvailable(RoleManager.ROLE_HOME)&&!roles.isRoleHeld(RoleManager.ROLE_HOME)){startActivityForResult(roles.createRequestRoleIntent(RoleManager.ROLE_HOME),10);return;}}
        openSettings(Settings.ACTION_HOME_SETTINGS);
    }
    private boolean isHome(){
        if(Build.VERSION.SDK_INT>=29){RoleManager r=getSystemService(RoleManager.class);if(r!=null)return r.isRoleHeld(RoleManager.ROLE_HOME);}
        ResolveInfo r=getPackageManager().resolveActivity(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME),android.content.pm.PackageManager.MATCH_DEFAULT_ONLY);
        return r!=null&&r.activityInfo!=null&&getPackageName().equals(r.activityInfo.packageName);
    }
    private void refreshSetup(){
        if(setupStatus==null)return;
        setupStatus.setText("Ekran główny: "+(isHome()?"ustawiony":"do wybrania")+"\nWyciszanie: "+(Build.VERSION.SDK_INT<29?"wymaga Androida 10+":access()?"dostęp nadany":"wymaga Twojej zgody")+"\nPełny ekran i niegasnący ekran: dostępne bez dodatkowych pozwoleń.");
    }
    private void showSetup(){
        if(setupDialog!=null&&setupDialog.isShowing()){refreshSetup();return;}
        prefs.edit().putBoolean("setupSeenV2",true).apply();
        LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(dp(16),0,dp(16),0);
        setupStatus=text("",16);box.addView(setupStatus);
        box.addView(button("1. Wybierz SRG jako pulpit",this::requestHome));
        Button dnd=button("2. Zezwól na wyciszanie",()->{
            if(!settingsScreen){
                prefs.edit().putBoolean("quiet",true).apply();quiet.setChecked(true);
                if(!access())openSettings(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS);
            }else{
                boolean already=quiet.isChecked();quiet.setChecked(true);
                if(already&&!access())openSettings(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS);
            }
            applyQuiet();refreshSetup();
        });dnd.setEnabled(Build.VERSION.SDK_INT>=29);box.addView(dnd);
        box.addView(text("Android pokaże własne ekrany zatwierdzenia. Na liście dostępu do Nie przeszkadzać wybierz SRG Pulpit i zezwól. Wyciszanie działa dopiero w profilu Sterownik.",14));
        box.addView(button("3. Ustawienia pracy w tle",()->{
            try{startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,Uri.parse("package:"+getPackageName())));}
            catch(RuntimeException e){openSettings(Settings.ACTION_SETTINGS);}
        }));
        box.addView(text("Jeżeli tablet usypia aplikacje, w ustawieniach baterii wybierz „Bez ograniczeń” lub odpowiednik. Nazwa zależy od producenta. SRGMobile ma osobne ustawienia GPS i Bluetooth. Ten pulpit nie potrzebuje dostępu do lokalizacji, mikrofonu ani wszystkich plików.",14));
        ScrollView scroll=new ScrollView(this);scroll.addView(box);
        setupDialog=new AlertDialog.Builder(this).setTitle("Konfiguracja SRG Pulpit").setView(scroll).setPositiveButton("Gotowe / później",null).create();
        setupDialog.setOnDismissListener(d->{setupDialog=null;setupStatus=null;});
        refreshSetup();setupDialog.show();
    }
    private void openSettings(String action){try{startActivity(new Intent(action));}catch(RuntimeException e){Toast.makeText(this,"Nie można otworzyć tych ustawień.",Toast.LENGTH_LONG).show();}}
    private void launchSrg(boolean choose){
        List<String> installed=new ArrayList<>();
        for(String pkg:SRG_PACKAGES)if(getPackageManager().getLaunchIntentForPackage(pkg)!=null)installed.add(pkg);
        String selected=prefs.getString("srg","");
        if(!choose&&installed.contains(selected)){launch(selected);return;}
        if(installed.isEmpty()){new AlertDialog.Builder(this).setMessage("Najpierw zainstaluj SRGMobile. SRG Pulpit jest osobną aplikacją.").setPositiveButton("OK",null).show();return;}
        if(installed.size()==1&&!choose){prefs.edit().putString("srg",installed.get(0)).apply();launch(installed.get(0));return;}
        String[] names=new String[installed.size()];for(int i=0;i<names.length;i++){String pkg=installed.get(i);try{names[i]=getPackageManager().getApplicationLabel(getPackageManager().getApplicationInfo(pkg,0)).toString()+"\n"+pkg;}catch(Exception e){names[i]=pkg;}}
        new AlertDialog.Builder(this).setTitle("Wybierz SRGMobile").setItems(names,(d,i)->{prefs.edit().putString("srg",installed.get(i)).apply();launch(installed.get(i));}).setNegativeButton("Anuluj",null).show();
    }
    private void launch(String pkg){try{Intent launch=getPackageManager().getLaunchIntentForPackage(pkg);if(launch!=null)startActivity(launch);else Toast.makeText(this,"Aplikacja nie jest dostępna.",Toast.LENGTH_SHORT).show();}catch(RuntimeException e){Toast.makeText(this,"Nie można uruchomić aplikacji.",Toast.LENGTH_SHORT).show();}}
    private void pickApp(boolean media){
        List<ResolveInfo> apps=getPackageManager().queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER),0);
        apps.removeIf(a->a.activityInfo.packageName.equals(getPackageName()));
        apps.sort((a,b)->String.CASE_INSENSITIVE_ORDER.compare(a.loadLabel(getPackageManager()).toString(),b.loadLabel(getPackageManager()).toString()));
        if(media)apps.removeIf(a->{int category=a.activityInfo.applicationInfo.category;String s=a.loadLabel(getPackageManager()).toString().toLowerCase(Locale.ROOT);return category!=ApplicationInfo.CATEGORY_AUDIO&&category!=ApplicationInfo.CATEGORY_VIDEO&&!s.matches(".*(radio|music|muzyk|spotify|youtube|vlc|podcast).*" );});
        LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(dp(12),0,dp(12),0);
        EditText search=new EditText(this);search.setSingleLine(true);search.setHint("Szukaj aplikacji");box.addView(search);
        ListView list=new ListView(this);box.addView(list,new LinearLayout.LayoutParams(-1,dp(320)));
        List<ResolveInfo> visible=new ArrayList<>(apps);ArrayAdapter<String> adapter=new ArrayAdapter<>(this,android.R.layout.simple_list_item_1);list.setAdapter(adapter);
        Runnable filter=()->{visible.clear();adapter.clear();String q=search.getText().toString().toLowerCase(Locale.ROOT);for(ResolveInfo app:apps){String name=app.loadLabel(getPackageManager()).toString();if(name.toLowerCase(Locale.ROOT).contains(q)){visible.add(app);adapter.add(name);}}};filter.run();
        search.addTextChangedListener(new TextWatcher(){public void beforeTextChanged(CharSequence s,int a,int c,int f){}public void onTextChanged(CharSequence s,int a,int b,int c){filter.run();}public void afterTextChanged(Editable e){}});
        AlertDialog dialog=new AlertDialog.Builder(this).setTitle(media?"Multimedia":"Aplikacje").setView(box).setNegativeButton("Zamknij",null).create();
        list.setOnItemClickListener((parent,view,position,id)->{ResolveInfo app=visible.get(position);dialog.dismiss();try{startActivity(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER).setComponent(new ComponentName(app.activityInfo.packageName,app.activityInfo.name)));}catch(RuntimeException e){Toast.makeText(this,"Nie można uruchomić aplikacji.",Toast.LENGTH_SHORT).show();}});
        if(apps.isEmpty())search.setHint("Nie znaleziono aplikacji");dialog.show();
    }
}
