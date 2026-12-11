package pl.matixi.probe;
import android.app.Instrumentation;import android.os.Bundle;import android.content.Context;import android.graphics.Bitmap;import android.content.SharedPreferences;import java.lang.reflect.*;
public class NativeProbe extends Instrumentation {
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
  waitForIdleSync();android.graphics.Bitmap shot=getUiAutomation().takeScreenshot();java.io.FileOutputStream pic=new java.io.FileOutputStream(new java.io.File(ctx.getFilesDir(),"city-tabs.png"));shot.compress(android.graphics.Bitmap.CompressFormat.PNG,100,pic);pic.close();
  result.putString("cityTabs","mount + Warszawa filter + two cities line102 distinct variants PASS");
  result.putString("rendered","waiting + running + native duty");result.putString("size",waiting.getWidth()+"x"+waiting.getHeight()+" / "+running.getWidth()+"x"+running.getHeight());finish(-1,result);
 }catch(Throwable e){result.putString("error",android.util.Log.getStackTraceString(e));finish(0,result);}}

 private void cityTest(final Context ctx,final ClassLoader cl)throws Exception{
  java.io.File file=new java.io.File(ctx.getFilesDir(),"city-fixture.sqlite");
  java.io.InputStream in=getContext().getAssets().open("fixture.sqlite");java.io.FileOutputStream out=new java.io.FileOutputStream(file);byte[] b=new byte[65536];int n;while((n=in.read(b))>0)out.write(b,0,n);in.close();out.close();
  Class<?> storage=cl.loadClass("f4.c");Object obj=storage.getMethod("p").invoke(null);field(obj,"a").set(obj,android.database.sqlite.SQLiteDatabase.openDatabase(file.getPath(),null,0));
  final android.app.Activity activity=startActivitySync(new android.content.Intent().setClassName(ctx.getPackageName(),"com.taran.mybus.RouteListActivity").addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK));waitForIdleSync();
  final Throwable[] error=new Throwable[1];
  runOnMainSync(new Runnable(){public void run(){try{
   android.view.View v=activity.findViewById(android.R.id.content).findViewWithTag("monis.city.tabs");if(v==null)throw new AssertionError("city tabs missing");
   android.view.ViewGroup bar=(android.view.ViewGroup)((android.widget.HorizontalScrollView)v).getChildAt(0);boolean clicked=false;
   for(int i=0;i<bar.getChildCount();i++){android.widget.TextView t=(android.widget.TextView)bar.getChildAt(i);if("Warszawa".equals(t.getText().toString())){t.performClick();clicked=true;}}
   if(!clicked)throw new AssertionError("Warszawa tab missing");
   java.util.List<?> busRows=(java.util.List<?>)field(activity,"n").get(activity);
   for(Object row:busRows)if("1".equals(row.getClass().getMethod("d").invoke(row)))throw new AssertionError("bus1 from another city leaked into Warsaw tram1");
   Class<?> filter=cl.loadClass("pl.matixi.mymonis.CityTabs");String sql=(String)filter.getMethod("where",String.class).invoke(null,"numer='102'");if(!sql.contains("Warszawa"))throw new AssertionError(sql);
   Object dbOwner=cl.loadClass("f4.c").getMethod("p").invoke(null);java.util.List<?> rows=(java.util.List<?>)dbOwner.getClass().getMethod("x",String.class,boolean.class).invoke(dbOwner,"102",true);if(rows.size()!=1)throw new AssertionError("expected one Warszawa102 variant, got "+rows.size());
  }catch(Throwable e){error[0]=e;}}});
  if(error[0]!=null)throw new Exception(error[0]);
 }
}
