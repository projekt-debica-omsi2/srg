package pl.srgmobile.classic;
import org.junit.Test;
import org.json.*;
import static org.junit.Assert.*;
public class LedCycleTest {
 @Test public void terminalLayoverCountsToNextCourse() throws Exception {
  LedCycle cycle=new LedCycle();
  JSONObject state=source().put("layover",new JSONObject().put("from",100000).put("until",280000));
  assertNotEquals("departure",cycle.frame(state,99999).getString("ledKind"));
  assertEquals("3",cycle.frame(state,100000).getString("ledText"));
  assertNotEquals("departure",cycle.frame(state,280000).getString("ledKind"));
 }
 @Test public void departureUsesWholeMinutesAndEndsAtDeparture() throws Exception {
  LedCycle cycle=new LedCycle();
  JSONObject state=source().put("aktualnyIndeks",0).put("courseDepartureAt",3660001);
  assertEquals("62",cycle.frame(state,0).getString("ledText"));
  JSONObject lastMinute=cycle.frame(state,3660000);
  assertEquals("departure",lastMinute.getString("ledKind"));
  assertEquals("1",lastMinute.getString("ledText"));
  assertFalse(lastMinute.getBoolean("ledScroll"));
  assertEquals("route",cycle.frame(state,3660001).getString("ledKind"));
 }
 private JSONObject source() throws Exception{return new JSONObject("{kursAktywny:true,kursId:'c',aktualnyIndeks:1,kierunek:'Dębica',lcdConfig:{scrollEnabled:true,steps:[{type:'route',seconds:12},{type:'clock',seconds:10}]}}");}
 @Test public void cyclesWithoutAnyNewWebViewPublications() throws Exception{LedCycle c=new LedCycle();JSONObject s=source();assertEquals("route",c.frame(s,100000).getString("ledKind"));assertEquals("clock",c.frame(s,112000).getString("ledKind"));assertEquals("route",c.frame(s,122000).getString("ledKind"));assertFalse(s.has("ledKind"));}
 @Test public void gpsInterruptExpiresEvenWhenWebViewFrozen() throws Exception{LedCycle c=new LedCycle();JSONObject s=source();c.frame(s,100000);s.put("lcdManual",new JSONObject("{courseKey:'c',anchorIndex:1,type:'next',name:'Pilzno',expiresAt:120000}"));assertEquals("NASTĘPNY PRZYSTANEK: Pilzno",c.frame(s,113000).getString("ledText"));assertEquals("route",c.frame(s,120000).getString("ledKind"));s.getJSONObject("lcdManual").put("courseKey","old");assertEquals("route",c.frame(s,121000).getString("ledKind"));}
 @Test public void clockKeepsRealTimeAndConfigurationChangesRestartCycle() throws Exception{LedCycle c=new LedCycle();JSONObject s=new JSONObject();String a=c.frame(s,0).getString("ledText"),b=c.frame(s,60000).getString("ledText");assertNotEquals(a,b);s=source();c.frame(s,100000);s.getJSONObject("lcdConfig").getJSONArray("steps").getJSONObject(0).put("seconds",30);assertEquals("route",c.frame(s,125000).getString("ledKind"));}
 @Test public void advertLastsTenSecondsAndIsStableWithinItsSlot() throws Exception{LedCycle c=new LedCycle();JSONObject s=source();s.put("ledAds",new JSONObject("{enabled:true,texts:['Życzymy miłej podróży']}"));c.frame(s,100000);JSONObject first=c.frame(s,122000);assertEquals("advert",first.getString("ledKind"));assertEquals("Życzymy miłej podróży",first.getString("ledText"));assertEquals(first.getString("ledText"),c.frame(s,131999).getString("ledText"));assertEquals("route",c.frame(s,132000).getString("ledKind"));}
 @Test public void gpsInterruptPreemptsAdvertAndToggleStopsIt() throws Exception{LedCycle c=new LedCycle();JSONObject s=source();s.put("ledAds",new JSONObject("{enabled:true,texts:['A','B']}"));c.frame(s,100000);assertEquals("advert",c.frame(s,122000).getString("ledKind"));s.put("lcdManual",new JSONObject("{courseKey:'c',anchorIndex:1,type:'next',name:'Pilzno',expiresAt:130000}"));assertEquals("next",c.frame(s,123000).getString("ledKind"));s.remove("lcdManual");s.getJSONObject("ledAds").put("enabled",false);assertEquals("route",c.frame(s,124000).getString("ledKind"));}
}
