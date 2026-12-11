package pl.matixi.mymonis;
import android.app.Activity;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.view.View;
import android.view.ViewGroup;
import android.widget.*;
import java.lang.reflect.*;
import java.util.*;
public final class CityTabs {
 private static String selected="";
 private static SQLiteDatabase database;
 private static final String TAG="monis.city.tabs";
 private static Object field(Object o,String n)throws Exception{Field f=o.getClass().getDeclaredField(n);f.setAccessible(true);return f.get(o);}
 private static SQLiteDatabase db()throws Exception{
  Class<?> c=Class.forName("f4.c");Object singleton=c.getMethod("p").invoke(null);return (SQLiteDatabase)field(singleton,"a");
 }
 private static Set<String> values(String col,String city)throws Exception {
  SQLiteDatabase d=db();HashSet<String> out=new HashSet<String>();
  Cursor c=d.rawQuery("SELECT DISTINCT "+col+" FROM SRG_CITY_ROUTES"+(city.length()==0?"":" WHERE city=?"),city.length()==0?null:new String[]{city});
  try{while(c.moveToNext())out.add(c.getString(0));}finally{c.close();}return out;
 }
 public static String where(String sql){
  try{
   if(selected.length()==0||db()!=database)return sql;
   return "("+sql+") AND war_trasy IN (SELECT variant FROM SRG_CITY_ROUTES WHERE city='"+selected.replace("'","''")+"')";
  }catch(Exception e){return sql;}
 }
 public static void filter(Activity a){
  try{
   if(db()!=database){database=db();selected=values("city","").contains("Dębica")?"Dębica":"";}
   if(selected.length()==0)return;
   Set<String> allowed=new HashSet<String>();
   Cursor cur=db().rawQuery("SELECT DISTINCT r.line,k.transport FROM SRG_CITY_ROUTES r JOIN kierunki k ON k.numer=r.line AND k.war_trasy=r.variant WHERE r.city=?",new String[]{selected});
   try{while(cur.moveToNext())allowed.add(cur.getString(0)+"|"+cur.getString(1));}finally{cur.close();}
   for(String n:new String[]{"n","o","p"}){
    List<?> rows=(List<?>)field(a,n);
    Iterator<?> it=rows.iterator();
    while(it.hasNext()){
     Object row=it.next();String line=(String)row.getClass().getMethod("d").invoke(row);
     String mode=(String)row.getClass().getMethod("e").invoke(row);
     if(!allowed.contains(line+"|"+mode))it.remove();
    }
   }
  }catch(Exception e){android.util.Log.w("MonisCityTabs","filter",e);}
 }
 private static void reload(Activity a){
  try{Method m=a.getClass().getDeclaredMethod("f");m.setAccessible(true);m.invoke(a);}catch(Exception e){android.util.Log.w("MonisCityTabs","reload",e);}
 }
 public static void mount(final Activity a){
  try{
   final Set<String> names=values("city","");if(names.size()<2)return;
   final ViewGroup content=(ViewGroup)a.findViewById(android.R.id.content);
   if(content.findViewWithTag(TAG)!=null)return;
   final View old=content.getChildAt(0);if(old==null)return;content.removeView(old);
   LinearLayout column=new LinearLayout(a);column.setOrientation(1);
   final HorizontalScrollView scroll=new HorizontalScrollView(a);scroll.setTag(TAG);scroll.setHorizontalScrollBarEnabled(false);
   final LinearLayout bar=new LinearLayout(a);bar.setOrientation(0);scroll.addView(bar);
   List<String> sorted=new ArrayList<String>(names);Collections.sort(sorted);sorted.add(0,"");
   for(final String name:sorted){
    final TextView tab=new TextView(a);tab.setText(name.length()==0?"Wszystkie":name);tab.setTextSize(16);tab.setTextColor(0xffeeeeee);tab.setGravity(17);
    int pad=(int)(14*a.getResources().getDisplayMetrics().density);tab.setPadding(pad,pad/2,pad,pad/2);
    int bg=a.getResources().getIdentifier("button_route_a_selector","drawable",a.getPackageName());
    if(bg!=0)tab.setBackgroundResource(bg);
    tab.setSelected(selected.equals(name));tab.setContentDescription("Miasto: "+tab.getText());bar.addView(tab);
    tab.setOnClickListener(new View.OnClickListener(){public void onClick(View v){
     selected=name;
     for(int i=0;i<bar.getChildCount();i++){View t=bar.getChildAt(i);t.setSelected(t==tab);t.setAlpha(t==tab?1f:.65f);}
     reload(a);
    }});
   }
   column.addView(scroll,new LinearLayout.LayoutParams(-1,-2));column.addView(old,new LinearLayout.LayoutParams(-1,0,1));content.addView(column,new ViewGroup.LayoutParams(-1,-1));
  }catch(Exception e){android.util.Log.w("MonisCityTabs","mount",e);}
 }
}
