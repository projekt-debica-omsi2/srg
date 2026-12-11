package pl.matixi.probe;
import android.app.Instrumentation;import android.os.Bundle;import android.content.Context;import android.graphics.Bitmap;import android.content.SharedPreferences;import java.lang.reflect.*;
public class NativeSectionsProbe extends Instrumentation {
 public void onCreate(Bundle b){super.onCreate(b);start();}
 static Field field(Object obj,String name)throws Exception{Class<?> c=obj.getClass();while(c!=null){try{Field f=c.getDeclaredField(name);f.setAccessible(true);return f;}catch(NoSuchFieldException e){c=c.getSuperclass();}}throw new NoSuchFieldException(name);}
 public void onStart(){Bundle result=new Bundle();try{
  Context ctx=getTargetContext();startActivitySync(ctx.getPackageManager().getLaunchIntentForPackage(ctx.getPackageName()).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK));waitForIdleSync();Thread.sleep(1500);
  ClassLoader cl=ctx.getClassLoader();Class<?> outer=cl.loadClass("com.taran.mybus.n"),vehicle=cl.loadClass("com.taran.mybus.n$a"),markers=cl.loadClass("com.taran.mybus.j"),marker=cl.loadClass("com.taran.mybus.j$n");Object network=outer.getConstructor().newInstance();
  Constructor<?> ctor=vehicle.getConstructors()[0];Class<?>[] types=ctor.getParameterTypes();Object[] args=new Object[types.length];
  for(int i=0;i<types.length;i++){Class<?> t=types[i];if(t==outer)args[i]=network;else if(t==long.class)args[i]=1L;else if(t==int.class)args[i]=0;else if(t==String.class)args[i]="";else if(t.getName().endsWith("LatLng"))args[i]=t.getConstructor(double.class,double.class).newInstance(50.05492,21.43617);}
  Object v=ctor.newInstance(args);field(v,"b").setInt(v,777);field(v,"c").set(v,"MONIS");field(v,"d").set(v,"test");field(v,"e").set(v,"T");field(v,"n").set(v,"RZESZÓW");field(v,"p").set(v,"");field(v,"q").set(v,"");field(v,"u").set(v,"A");field(v,"y").set(v,"R-05 TEST");
  Class<?> prefsClass=cl.loadClass("d4.c");Object prefs=prefsClass.getMethod("k",Context.class).invoke(null,ctx);SharedPreferences sp=(SharedPreferences)field(prefs,"a").get(prefs);sp.edit().putBoolean("showVehicleServiceLabel",true).commit();
  Object parent=markers.getConstructor().newInstance();Object m=marker.getConstructor(markers,Context.class,vehicle).newInstance(parent,ctx,v);Bitmap waiting=(Bitmap)marker.getMethod("k",Boolean.class).invoke(m,false);if(waiting==null)throw new AssertionError("waiting bitmap");
  if(!field(m,"q").getBoolean(m))throw new AssertionError("native duty disabled");field(v,"f").setInt(v,123);Bitmap running=(Bitmap)marker.getMethod("k",Boolean.class).invoke(m,false);if(running==null)throw new AssertionError("running bitmap");
  cityTest(ctx,cl);
  Object liveTransport=cl.loadClass("g4.e").getMethod("u",Context.class).invoke(null,ctx);Object savedBase=field(liveTransport,"c").get(liveTransport);field(liveTransport,"c").set(liveTransport,"http://10.0.2.2:8790/mymonis/combined/SchedulesService.svc");
  try {java.util.List<?> live=(java.util.List<?>)liveTransport.getClass().getMethod("B",String.class,String.class,String.class,String.class,String.class,String.class).invoke(liveTransport,"","","","","","");int mksCount=0;for(Object item:live)if(field(item,"a").getLong(item)>=0)mksCount++;result.putInt("liveMksParsed",mksCount);if(mksCount<2)throw new AssertionError("native parser only saw "+mksCount+" MKS vehicles");}finally{field(liveTransport,"c").set(liveTransport,savedBase);}
  waitForIdleSync();android.graphics.Bitmap shot=getUiAutomation().takeScreenshot();java.io.FileOutputStream pic=new java.io.FileOutputStream(new java.io.File(ctx.getFilesDir(),"sections.png"));shot.compress(android.graphics.Bitmap.CompressFormat.PNG,100,pic);pic.close(); Bundle ready=new Bundle();ready.putString("screenshotReady","yes");sendStatus(2,ready);Thread.sleep(3000);
  result.putLong("heapUsedMB",(Runtime.getRuntime().totalMemory()-Runtime.getRuntime().freeMemory())/1048576);result.putString("cityTabs","sections + old MKS RJ GPS + city/line filtering + reset + directions + search PASS");
  result.putString("rendered","waiting + running + native duty");result.putString("size",waiting.getWidth()+"x"+waiting.getHeight()+" / "+running.getWidth()+"x"+running.getHeight());finish(-1,result);
 }catch(Throwable e){result.putString("error",android.util.Log.getStackTraceString(e));finish(0,result);}}

 private void cityTest(final Context ctx,final ClassLoader cl)throws Exception{
  java.io.File file=new java.io.File(ctx.getFilesDir(),"city-fixture.sqlite");
  java.io.InputStream in=getContext().getAssets().open("fixture.sqlite");java.io.FileOutputStream out=new java.io.FileOutputStream(file);byte[] b=new byte[65536];int n;while((n=in.read(b))>0)out.write(b,0,n);in.close();out.close();
  Class<?> storage=cl.loadClass("f4.c");Object obj=storage.getMethod("p").invoke(null);field(obj,"a").set(obj,android.database.sqlite.SQLiteDatabase.openDatabase(file.getPath(),null,0));
  final android.app.Activity activity=startActivitySync(new android.content.Intent().setClassName(ctx.getPackageName(),"com.taran.mybus.RouteListActivity").addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK));waitForIdleSync();
  final Throwable[] error=new Throwable[1];
  runOnMainSync(new Runnable(){public void run(){try{
   if(activity.findViewById(android.R.id.content).findViewWithTag("monis.city.tabs")!=null)throw new AssertionError("city tabs visible");
   android.widget.ListView list=(android.widget.ListView)activity.findViewById(android.R.id.content).findViewWithTag("monis.route.sections");if(list==null)throw new AssertionError("sections missing");
   android.widget.ListAdapter adapter=list.getAdapter();java.util.List<?> rows=(java.util.List<?>)field(adapter,"rows").get(adapter);
   java.util.Set<String> titles=new java.util.HashSet<String>();int warsaw=-1,warsawColumn=0;
   for(int i=0;i<rows.size();i++){Object row=rows.get(i);Object group=field(row,"group").get(row);int start=field(row,"start").getInt(row);if(group==null)continue;String title=(String)field(group,"title").get(group);if(start==-1)titles.add(title);if(start>=0&&title.equals("Autobusy — Warszawa")){java.util.List<?> items=(java.util.List<?>)field(group,"items").get(group);int columns=field(adapter,"columns").getInt(adapter);for(int j=start;j<Math.min(items.size(),start+columns);j++)if(items.get(j).getClass().getMethod("d").invoke(items.get(j)).toString().trim().equals("102")){warsaw=i;warsawColumn=j-start;}}}
   for(String title:new String[]{"Autobusy — Dębica","Autobusy — Warszawa","Autobusy — Kraków","Tramwaje — Warszawa","Pociągi"})if(!titles.contains(title))throw new AssertionError("missing "+title+" in "+titles);
   ctx.getSharedPreferences("monis.map.lines",0).edit().clear().commit();
   android.widget.LinearLayout view=(android.widget.LinearLayout)adapter.getView(warsaw,null,list);android.widget.LinearLayout cell=(android.widget.LinearLayout)view.getChildAt(warsawColumn);android.widget.CheckBox check=(android.widget.CheckBox)cell.getChildAt(0);check.setChecked(true);
   if(!ctx.getSharedPreferences("monis.map.lines",0).getBoolean("active",false))throw new AssertionError("selection inactive");
   java.util.Set<String> selected=ctx.getSharedPreferences("monis.map.lines",0).getStringSet("selected",null);if(selected==null||!selected.contains("Warszawa\tA\t102"))throw new AssertionError("selection not saved: "+selected);
   Class<?> helper=cl.loadClass("pl.matixi.mymonis.NativeSections");Class<?> vehicle=cl.loadClass("com.taran.mybus.n$a");Constructor<?> constructor=vehicle.getConstructors()[0];Class<?>[] types=constructor.getParameterTypes();Object[] args=new Object[types.length];Object network=cl.loadClass("com.taran.mybus.n").getConstructor().newInstance();
   for(int j=0;j<types.length;j++){Class<?> type=types[j];if(type.isInstance(network))args[j]=network;else if(type==long.class)args[j]=1L;else if(type==int.class)args[j]=0;else if(type==String.class)args[j]="";else if(type.getName().endsWith("LatLng"))args[j]=type.getConstructor(double.class,double.class).newInstance(50.0,21.0);}
   Object bus=constructor.newInstance(args);field(bus,"a").setLong(bus,-102L);field(bus,"c").set(bus,"102");field(bus,"d").set(bus,"city-waw");field(bus,"u").set(bus,"A");
   Method filter=helper.getMethod("filterVehicles",java.util.List.class,Context.class);
   if(((java.util.List<?>)filter.invoke(null,java.util.Arrays.asList(bus),ctx)).size()!=1)throw new AssertionError("selected Warszawa102 hidden");
   field(bus,"d").set(bus,"city-krk");if(((java.util.List<?>)filter.invoke(null,java.util.Arrays.asList(bus),ctx)).size()!=0)throw new AssertionError("Krakow102 leaked");
   Object transport=cl.loadClass("g4.e").getMethod("u",Context.class).invoke(null,ctx);Object oldBase=field(transport,"c").get(transport);field(transport,"c").set(transport,"http://matixi.pl:8790/mymonis/wszystko/SchedulesService.svc");
   ctx.getSharedPreferences("monis.map.lines",0).edit().putStringSet("selected",new java.util.HashSet<String>(java.util.Arrays.asList("Dębica\tA\t1"))).commit();
   field(bus,"a").setLong(bus,55L);field(bus,"c").set(bus,"1");field(bus,"d").set(bus,"unknown-old-rj");field(bus,"u").set(bus,"A");
   if(((java.util.List<?>)filter.invoke(null,java.util.Arrays.asList(bus),ctx)).size()!=1)throw new AssertionError("old MKS RJ GPS hidden");
   field(bus,"c").set(bus,"2");if(((java.util.List<?>)filter.invoke(null,java.util.Arrays.asList(bus),ctx)).size()!=0)throw new AssertionError("wrong MKS line visible");
   field(bus,"a").setLong(bus,-56L);field(bus,"c").set(bus,"1");field(bus,"d").set(bus,"city-tram1");field(bus,"u").set(bus,"T");if(((java.util.List<?>)filter.invoke(null,java.util.Arrays.asList(bus),ctx)).size()!=0)throw new AssertionError("Warszawa tram1 leaked into Debica1");
   field(transport,"c").set(transport,oldBase);
   android.widget.CheckBox all=(android.widget.CheckBox)adapter.getView(0,null,list);all.setChecked(true);if(((java.util.List<?>)filter.invoke(null,java.util.Arrays.asList(bus),ctx)).size()!=1)throw new AssertionError("all lines not restored");
   Object storageObj=cl.loadClass("f4.c").getMethod("p").invoke(null);activity.getIntent().putExtra("srgSectionCity","Warszawa");
   java.util.List<?> directions=(java.util.List<?>)helper.getMethod("directions",android.app.Activity.class,Object.class,String.class,boolean.class).invoke(null,activity,storageObj,"102",true);if(directions.size()!=1)throw new AssertionError("city directions mixed");
   String unchanged=(String)helper.getMethod("where",String.class).invoke(null,"numer='102'");if(!unchanged.equals("numer='102'"))throw new AssertionError("city query leaked");
   ((android.widget.EditText)field(activity,"u").get(activity)).setText("102");
   android.widget.ListView filtered=(android.widget.ListView)activity.findViewById(android.R.id.content).findViewWithTag("monis.route.sections");java.util.List<?> filteredRows=(java.util.List<?>)field(filtered.getAdapter(),"rows").get(filtered.getAdapter());for(Object row:filteredRows){Object group=field(row,"group").get(row);if(group==null)continue;for(Object item:(java.util.List<?>)field(group,"items").get(group))if(!item.getClass().getMethod("d").invoke(item).toString().trim().contains("102"))throw new AssertionError("search includes wrong line");}
   ((android.widget.EditText)field(activity,"u").get(activity)).setText("");android.widget.ListAdapter finalAdapter=list.getAdapter();java.util.List<?> finalRows=(java.util.List<?>)field(finalAdapter,"rows").get(finalAdapter);for(int i=0;i<finalRows.size();i++){Object row=finalRows.get(i);Object group=field(row,"group").get(row);if(group!=null&&field(row,"start").getInt(row)==-1&&field(group,"title").get(group).equals("Pociągi")){list.setSelection(i);break;}}

  }catch(Throwable e){error[0]=e;}}});
  if(error[0]!=null)throw new Exception(error[0]);
 }
}
