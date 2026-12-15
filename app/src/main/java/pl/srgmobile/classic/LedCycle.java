package pl.srgmobile.classic;
import org.json.*;
import java.text.SimpleDateFormat;
import java.util.*;

/** Native clock/cycle: does not depend on WebView timer execution in the background. */
final class LedCycle {
 private String key="";private long started;private long adCycle=Long.MIN_VALUE;private String adText="";private final Random random=new Random();
 JSONObject frame(JSONObject source,long now) throws JSONException {
  JSONObject s=new JSONObject(source.toString()),config=s.optJSONObject("lcdConfig");
  JSONObject ads=s.optJSONObject("ledAds");boolean adsEnabled=ads!=null&&ads.optBoolean("enabled");
  String signature=String.valueOf(ads)+s.optString("kursId")+":"+s.optInt("aktualnyIndeks")+":"+String.valueOf(config);
  if(!signature.equals(key)||now<started){key=signature;started=now;adCycle=Long.MIN_VALUE;adText="";}
  boolean adSelected=false;String type="clock",text="";JSONObject manual=s.optJSONObject("lcdManual");
  boolean active=s.optBoolean("kursAktywny")&&!s.optString("kursId").isEmpty();
  long departure=s.optLong("courseDepartureAt",0);
  JSONObject layover=s.optJSONObject("layover");
  if(layover!=null&&now>=layover.optLong("from",Long.MAX_VALUE)&&now<layover.optLong("until"))
   departure=layover.optLong("until");
  long minutes=active&&departure>now?(departure-now-1)/60000+1:0;
  boolean valid=active&&manual!=null&&manual.optLong("expiresAt")>now
   &&manual.optString("courseKey",s.optString("kursId")).equals(s.optString("kursId"))
   &&manual.optInt("anchorIndex",s.optInt("aktualnyIndeks"))==s.optInt("aktualnyIndeks")
   &&Arrays.asList("next","current").contains(manual.optString("type"));
  if(valid){type=manual.optString("type");text=manual.optString("name");started=now;}
  else if(minutes>0){type="departure";started=now;}
  else if(active&&s.optBoolean("additional"))type="route";
  else if(active&&config!=null){
   JSONArray steps=config.optJSONArray("steps");List<JSONObject> enabled=new ArrayList<>();long total=0;
   if(steps!=null)for(int i=0;i<steps.length();i++){JSONObject step=steps.optJSONObject(i);if(step==null)continue;String t=step.optString("type");int sec=Math.max(0,Math.min(300,step.optInt("seconds")));if(sec==0||!Arrays.asList("route","clock","transfers","advert","namedays","year").contains(t))continue;if(t.equals("transfers")){JSONObject tr=s.optJSONObject("przesiadka");if(tr==null||tr.optJSONArray("przewoznicy")==null||tr.optJSONArray("przewoznicy").length()==0)continue;}enabled.add(step);total+=sec*1000L;}
   long normal=total==0?10000:total,span=normal+(adsEnabled?10000:0),elapsed=(now-started)%span;
   if(adsEnabled&&elapsed>=normal){type="advert";selectAd(ads,(now-started)/span);adSelected=true;}
   else for(JSONObject step:enabled){long ms=step.optInt("seconds")*1000L;if(elapsed<ms){type=step.optString("type");break;}elapsed-=ms;}
  }
  if(minutes==0&&!valid&&adsEnabled&&(!active||s.optBoolean("additional")||config==null)&&(now-started)%20000>=10000){type="advert";selectAd(ads,(now-started)/20000);adSelected=true;}
  if(type.equals("transfers"))type="clock";
  if(type.equals("clock"))text=new SimpleDateFormat("HH:mm",Locale.ROOT).format(new Date(now));
  else if(type.equals("departure"))text=Long.toString(minutes);
  else if(type.equals("next")||type.equals("current")){if(!valid){JSONObject stop=s.optJSONObject(type.equals("next")?"nastepny":"aktualny");text=stop==null?"":stop.optString("nazwa");}text=(type.equals("next")?"NASTĘPNY PRZYSTANEK: ":"PRZYSTANEK: ")+text;}
  else if(type.equals("advert")){if(!adSelected)selectAd(ads==null?new JSONObject():ads,(now-started)/10000);text=adText;}
  else if(type.equals("namedays"))text=String.join("  ",DisplayCalendar.names(now));
  else if(type.equals("year"))text=DisplayCalendar.year(now);
  else text=s.optString("kierunek");
  s.put("ledKind",type).put("ledText",text).put("ledScroll",type.equals("year")||type.equals("advert")||(!type.equals("departure")&&!type.equals("clock")&&(config==null||config.optBoolean("scrollEnabled",true))));
  return s;
 }
 private void selectAd(JSONObject ads,long index){
  if(index==adCycle&&!adText.isEmpty())return;
  JSONArray texts=ads.optJSONArray("texts");adText=texts==null||texts.length()==0?"Życzymy miłej podróży":texts.optString(random.nextInt(texts.length()),"Życzymy miłej podróży");adCycle=index;
 }
}
