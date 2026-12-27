package pl.matixi.mymonis;

import android.app.Activity;
import android.content.*;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.graphics.Color;
import android.view.*;
import android.widget.*;
import java.lang.reflect.*;
import java.util.*;

/** One recycled list of city/mode sections, using the original route cells. */
public final class NativeSections {
 private static final String TAG="monis.route.sections", PREF="monis.map.lines";
 private static Context app;
 private static SQLiteDatabase cachedDb;
 private static Map<String,Set<String>> cities=new HashMap<String,Set<String>>();
 private static final Map<String,Set<String>> variants=new LinkedHashMap<String,Set<String>>(64,.75f,true){protected boolean removeEldestEntry(Map.Entry<String,Set<String>> entry){return size()>2048;}};
 private static final ThreadLocal<String> directionCity=new ThreadLocal<String>();
 private static final ThreadLocal<String> directionMode=new ThreadLocal<String>();
 private static Field field(Object o,String n)throws Exception {
  Class<?> c=o.getClass();while(c!=null){try{Field f=c.getDeclaredField(n);f.setAccessible(true);return f;}catch(NoSuchFieldException e){c=c.getSuperclass();}}throw new NoSuchFieldException(n);
 }
 private static Object get(Object o,String n)throws Exception{return field(o,n).get(o);}
 private static SQLiteDatabase db()throws Exception {Object s=Class.forName("f4.c").getMethod("p").invoke(null);return (SQLiteDatabase)get(s,"a");}
 private static String text(Object row,String method)throws Exception{return ((String)row.getClass().getMethod(method).invoke(row)).trim();}
 private static int id(Context c,String type,String name){return c.getResources().getIdentifier(name,type,c.getPackageName());}
 private static int dp(Context c,int value){return Math.round(value*c.getResources().getDisplayMetrics().density);}
 // UI only. Keep the raw route number for storage, variant lookup and favourites.
 private static final java.util.regex.Pattern PREFIX=java.util.regex.Pattern.compile(
     "^(?:MKS|MPK|PKS|ZTM|MONIS|B[ĄA]K)[\\s\\u00a0:-]+(?=[A-Z]*[0-9])",java.util.regex.Pattern.CASE_INSENSITIVE|java.util.regex.Pattern.UNICODE_CASE);
 public static String display(String value){
  if(value==null)return null;
  return PREFIX.matcher(value.trim()).replaceFirst("");
 }
 private static boolean filtering(){return prefs().getBoolean("manualFilter21",false)&&prefs().getBoolean("active",false);}
 private static boolean cityTable;
 private static synchronized void metadata()throws Exception {
  SQLiteDatabase d=db();if(d!=null&&d==cachedDb)return;
  // Older .011 files do not include our optional city or train extensions.
  variants.clear();cityTable=false;cities=Collections.emptyMap();
  Cursor schema=null;
  try{schema=d.rawQuery("SELECT line,variant,city FROM SRG_CITY_ROUTES LIMIT 0",null);
  schema.moveToFirst();}catch(android.database.SQLException e){cachedDb=d;return;}finally{if(schema!=null)schema.close();}
  Map<String,Set<String>> loaded=new HashMap<String,Set<String>>();
  Map<String,String> modes=new HashMap<>();
  Cursor c=d.rawQuery("SELECT numer,war_trasy,transport FROM kierunki",null);
  try{while(c.moveToNext())modes.put(c.getString(0).trim()+"|"+c.getString(1),c.getString(2));}finally{c.close();}
  Set<String> trains=new HashSet<>();
  try{c=d.rawQuery("SELECT linieT FROM przystanki WHERE nazwa=? AND transport='T'",new String[]{"Dębica"});
  try{while(c.moveToNext())if(!c.isNull(0))for(String t:c.getString(0).split(","))trains.add(t.trim());}finally{c.close();}
  }catch(android.database.SQLException missing){}
  Set<String> defaults=new HashSet<>();
  c=d.rawQuery("SELECT line,variant,city FROM SRG_CITY_ROUTES",null);
  try{while(c.moveToNext()){
   String line=c.getString(0).trim(),mode=modes.get(line+"|"+c.getString(1)),city=c.getString(2);
   if(mode==null)continue;
   String k=line+"|"+mode;
   Set<String> names=loaded.get(k);
   if(names==null){names=new TreeSet<String>();loaded.put(k,names);}names.add(city);
   if("Dębica".equals(city)||("Rzeszów".equals(city)&&(line.startsWith("MPK ")||line.startsWith("PKS ")))||("Kolej".equals(city)&&trains.contains(line)))
    defaults.add(key(city,mode,line));
  }}finally{c.close();}
  if(!defaults.isEmpty()&&!trains.isEmpty()&&!prefs().getBoolean("debica20",false)){
   defaults.addAll(selected());
   prefs().edit().putStringSet("selected",defaults).putBoolean("active",true).putBoolean("debica20",true).apply();
  }
  cities=loaded;cityTable=true;cachedDb=d;variants.clear();
 }
 private static String title(String city,String mode){
  if(city.isEmpty())return "A".equals(mode)?"Autobusy":"Pozostałe linie";
  if("Kolej".equals(city)||"Małopolska".equals(city)&&!"A".equals(mode))return "Pociągi"+("Kolej".equals(city)?"":" — "+city);
  return ("A".equals(mode)?"Autobusy":"Tramwaje")+" — "+city;
 }
 private static String key(String city,String mode,String line){return city+"\t"+mode+"\t"+line;}
 private static int natural(String a,String b){
  int i=0,j=0;while(i<a.length()&&j<b.length()){
   char x=a.charAt(i),y=b.charAt(j);
   if(Character.isDigit(x)&&Character.isDigit(y)){
    int ai=i,bj=j;while(i<a.length()&&Character.isDigit(a.charAt(i)))i++;while(j<b.length()&&Character.isDigit(b.charAt(j)))j++;
    String an=a.substring(ai,i),bn=b.substring(bj,j);int c=an.length()-bn.length();if(c==0)c=an.compareTo(bn);if(c!=0)return c;
   }else{int c=Character.toLowerCase(x)-Character.toLowerCase(y);if(c!=0)return c;i++;j++;}
  }return (a.length()-i)-(b.length()-j);
 }
 private static SharedPreferences prefs(){return app.getSharedPreferences(PREF,0);}
 private static Set<String> selected(){return new HashSet<String>(prefs().getStringSet("selected",Collections.<String>emptySet()));}
 private static void choose(String key,boolean checked){Set<String> values=selected();if(checked)values.add(key);else values.remove(key);prefs().edit().putStringSet("selected",values).putBoolean("manualFilter21",true).putBoolean("active",true).apply();}
 public static String where(String sql){String city=directionCity.get();if(city==null||city.isEmpty()||!cityTable)return sql;String mode=directionMode.get();return "("+sql+") AND EXISTS (SELECT 1 FROM SRG_CITY_ROUTES r WHERE r.variant=kierunki.war_trasy AND r.line=kierunki.numer AND r.city='"+city.replace("'","''")+"')"+(mode==null?"":" AND transport='"+mode.replace("'","''")+"'");}
 private static void open(Activity a,Object item,String city){
  try {
   // f4.c.x loads the native direction list synchronously during Activity creation.
   Intent intent=new Intent().setClassName(a.getPackageName(),"com.taran.mybus.TracksListActivity");
   intent.putExtra("routeNumber",text(item,"d"));intent.putExtra("vehicleType",text(item,"e"));intent.putExtra("srgSectionCity",city);a.startActivity(intent);
  }catch(Exception e){android.util.Log.w("NativeSections","open",e);}
 }
 public static void enterDirections(Activity a){directionCity.set(a.getIntent().getStringExtra("srgSectionCity"));directionMode.set(a.getIntent().getStringExtra("vehicleType"));}
 public static void leaveDirections(){directionCity.remove();directionMode.remove();}
 public static List directions(Activity activity,Object storage,String route,boolean basic)throws Exception {
  enterDirections(activity);try{return (List)storage.getClass().getMethod("x",String.class,boolean.class).invoke(storage,route,basic);}finally{leaveDirections();}
 }
 private static final class Group {
  String city,mode,title;List<Object> items=new ArrayList<Object>();Set<String> numbers=new HashSet<String>();ArrayAdapter nativeAdapter;
  Group(String c,String m){city=c;mode=m;title=title(c,m);}
 }
 private static final class Row {Group group;int start=-1;Row(Group g,int i){group=g;start=i;}}
 private static final class Sections extends BaseAdapter {
  final Activity activity;final List<Row> rows=new ArrayList<Row>();final int columns;
  Sections(Activity a)throws Exception {
   activity=a;metadata();int width=a.getResources().getDisplayMetrics().widthPixels;columns=Math.max(1,width/Math.round(dp(a,145)*Math.max(1f,a.getResources().getConfiguration().fontScale)));
   Map<String,Group> groups=new TreeMap<String,Group>();
   String search=((EditText)get(a,"u")).getText().toString().trim().toLowerCase(Locale.ROOT);
   Class<?> adapter=Class.forName("com.taran.mybus.RouteListActivity$e");Constructor<?> constructor=adapter.getConstructors()[0];
   for(String name:new String[]{"n","o","p"})for(Object item:(List<?>)get(a,name)) {
    String line=text(item,"d"),mode=text(item,"e");if(!line.toLowerCase(Locale.ROOT).contains(search))continue;
    Set<String> names=cities.get(line+"|"+mode);if(names==null)names=Collections.singleton("");
    for(String city:names){String k=("Dębica".equals(city)?"0":"1")+city+"|"+mode;Group g=groups.get(k);if(g==null){g=new Group(city,mode);groups.put(k,g);}if(g.numbers.add(line))g.items.add(item);}
   }
   rows.add(new Row(null,-2));
   for(Group g:groups.values()){
    Collections.sort(g.items,new Comparator<Object>(){public int compare(Object a,Object b){try{return natural(display(text(a,"d")),display(text(b,"d")));}catch(Exception e){return 0;}}});
    int layout=id(a,"layout","A".equals(g.mode)?"route_item_a_fav":"route_item_t_fav");
    g.nativeAdapter=(ArrayAdapter)constructor.newInstance(a,a,layout,g.items);
    rows.add(new Row(g,-1));for(int i=0;i<g.items.size();i+=columns)rows.add(new Row(g,i));
   }
  }
  public int getCount(){return rows.size();}public Object getItem(int i){return rows.get(i);}public long getItemId(int i){return i;}
  public int getViewTypeCount(){return 3;}public int getItemViewType(int i){return rows.get(i).start==-2?0:rows.get(i).start==-1?1:2;}
  public boolean isEnabled(int i){return false;}
  public View getView(int position,View convert,ViewGroup parent){
   final Row row=rows.get(position);
   if(row.start==-2){
    CheckBox all=convert instanceof CheckBox?(CheckBox)convert:new CheckBox(activity);all.setText("Wszystkie linie");all.setTextColor(Color.WHITE);all.setPadding(dp(activity,10),dp(activity,6),dp(activity,10),dp(activity,6));all.setOnCheckedChangeListener(null);all.setChecked(!filtering());all.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener(){public void onCheckedChanged(CompoundButton v,boolean b){prefs().edit().putBoolean("manualFilter21",true).putBoolean("active",!b).apply();notifyDataSetChanged();}});return all;
   }
   if(row.start==-1){
    TextView header=convert instanceof TextView?(TextView)convert:new TextView(activity);header.setText(row.group.title);header.setTextSize(18);header.setTextColor(Color.WHITE);header.setPadding(dp(activity,10),dp(activity,10),dp(activity,10),dp(activity,10));header.setBackgroundResource(id(activity,"drawable","gradient_tab"));
    int icon=id(activity,"drawable","A".equals(row.group.mode)?"bus_simple_white":"tram_simple_white");header.setCompoundDrawablesWithIntrinsicBounds(icon,0,0,0);header.setCompoundDrawablePadding(dp(activity,10));header.setTag("section:"+row.group.title);return header;
   }
   LinearLayout line=convert instanceof LinearLayout?(LinearLayout)convert:new LinearLayout(activity);line.setOrientation(0);line.removeAllViews();
   final Set<String> chosen=selected();
   for(int col=0;col<columns;col++){
    final int index=row.start+col;LinearLayout cell=new LinearLayout(activity);cell.setGravity(Gravity.CENTER_VERTICAL);cell.setPadding(0,dp(activity,5),0,dp(activity,5));line.addView(cell,new LinearLayout.LayoutParams(0,-2,1));if(index>=row.group.items.size())continue;
    try{
     final Object item=row.group.items.get(index);final String number=text(item,"d");final String selection=key(row.group.city,row.group.mode,number);
     CheckBox check=new CheckBox(activity);if(android.os.Build.VERSION.SDK_INT>=21)check.setButtonTintList(new android.content.res.ColorStateList(new int[][]{new int[]{android.R.attr.state_checked},new int[]{}},new int[]{0xffa4e42b,Color.WHITE}));check.setContentDescription("Pokaż na mapie: "+row.group.title+", "+display(number));check.setChecked(chosen.contains(selection));check.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener(){public void onCheckedChanged(CompoundButton b,boolean checked){choose(selection,checked);notifyDataSetChanged();}});cell.addView(check,new LinearLayout.LayoutParams(dp(activity,36),dp(activity,48)));
     View nativeCell=row.group.nativeAdapter.getView(index,null,cell);cell.addView(nativeCell,new LinearLayout.LayoutParams(0,-2,1));
     View numberView=nativeCell.findViewById(id(activity,"id","tvRoute"));ViewGroup.LayoutParams numberParams=numberView.getLayoutParams();numberParams.width=Math.max(dp(activity,50),activity.getResources().getDisplayMetrics().widthPixels/columns-dp(activity,80));numberView.setLayoutParams(numberParams);if(numberView instanceof TextView)((TextView)numberView).setText(display(number));numberView.setContentDescription(row.group.title+", linia "+display(number));numberView.setOnClickListener(new View.OnClickListener(){public void onClick(View v){open(activity,item,row.group.city);}});
    }catch(Exception e){android.util.Log.w("NativeSections","cell",e);}
   }
   return line;
  }
 }
 public static void refresh(Activity a){
  try{
   app=a.getApplicationContext();metadata();ViewGroup content=(ViewGroup)a.findViewById(android.R.id.content);ListView list=(ListView)content.findViewWithTag(TAG);
   if(list==null){ScrollView original=findScroll(content);if(original==null)return;ViewGroup parent=(ViewGroup)original.getParent();int index=parent.indexOfChild(original);ViewGroup.LayoutParams params=original.getLayoutParams();original.setVisibility(View.GONE);list=new ListView(a);list.setTag(TAG);list.setDividerHeight(0);parent.addView(list,index,params);}
   int first=list.getFirstVisiblePosition(),top=list.getChildCount()>0?list.getChildAt(0).getTop():0;list.setAdapter(new Sections(a));list.setSelectionFromTop(first,top);
  }catch(Exception e){android.util.Log.w("NativeSections","refresh",e);}
 }
 private static ScrollView findScroll(View view){if(view instanceof ScrollView)return (ScrollView)view;if(view instanceof ViewGroup){ViewGroup g=(ViewGroup)view;for(int i=0;i<g.getChildCount();i++){ScrollView found=findScroll(g.getChildAt(i));if(found!=null)return found;}}return null;}
 private static synchronized Set<String> vehicleKeys(String line,String variant,String mode)throws Exception {
  metadata();String cacheKey=line+"\t"+variant+"\t"+mode;Set<String> keys=variants.get(cacheKey);if(keys!=null)return keys;
  keys=new HashSet<String>();Cursor cursor=db().rawQuery("SELECT DISTINCT r.city,k.transport FROM SRG_CITY_ROUTES r JOIN kierunki k ON k.numer=r.line AND k.war_trasy=r.variant WHERE r.line=? AND r.variant=?",new String[]{line,variant});
  try{while(cursor.moveToNext())keys.add(key(cursor.getString(0),cursor.getString(1),line));}finally{cursor.close();}
  // Older on-board timetable variants may no longer be in the downloaded RJ.
  // Infer a city only when this line/mode has exactly one possible city.
  if(keys.isEmpty()){Set<String> names=cities.get(line+"|"+mode);if(names!=null&&names.size()==1)keys.add(key(names.iterator().next(),mode,line));}
  variants.put(cacheKey,keys);return keys;
 }
 private static boolean mksSource(Object vehicle)throws Exception {
  if(((Number)get(vehicle,"a")).longValue()<0)return false;
  Object transport=Class.forName("g4.e").getMethod("u",Context.class).invoke(null,app);String base=String.valueOf(get(transport,"c"));
  // Combined rewrites every non-MKS vehicle ID to negative. This is stronger
  // provenance than trying to guess a city from an obsolete variant number.
  return base.contains("rj.mks.debica.pl")||base.contains("/combined/")||base.contains("/regional/")||base.contains("/wszystko/");
 }
 public static List filterVehicles(List vehicles,Context context){
  try{
   app=context.getApplicationContext();
   if(vehicles==null)return null;
   if(app==null)return vehicles;
   if(!filtering())return vehicles;
   metadata();
   Set<String> allowed=selected();List<Object> result=new ArrayList<Object>();
   for(Object vehicle:vehicles){
    String line=String.valueOf(get(vehicle,"c")).trim(),variant=String.valueOf(get(vehicle,"d")).trim();
    boolean match=false;
     if(!cityTable){for(String k:allowed)if(k.endsWith("\t"+line)){match=true;break;}}
     else
    if(mksSource(vehicle))match=allowed.contains(key("Dębica","A",line));
    else for(String candidate:vehicleKeys(line,variant,String.valueOf(get(vehicle,"u")).trim()))if(allowed.contains(candidate)){match=true;break;}
    if(match)result.add(vehicle);
   }return result;
  }catch(Exception e){android.util.Log.w("NativeSections","vehicles",e);return vehicles;}
 }
}
