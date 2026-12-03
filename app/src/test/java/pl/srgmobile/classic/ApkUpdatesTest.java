package pl.srgmobile.classic;
import org.junit.Test;
import static org.junit.Assert.*;
public class ApkUpdatesTest {
 @Test public void hostedCatalogMatchesInstalledSignatureAndNeverCrossesEditions() throws Exception {
  org.json.JSONObject item=new org.json.JSONObject().put("package","pl.srgmobile.testgps").put("signerSha256","old-key").put("versionCode",200).put("minSdk",26).put("file","SRGMobile-TestGPS-1.5.2-legacy.apk").put("sha256","a".repeat(64));
  org.json.JSONObject other=new org.json.JSONObject(item.toString()).put("signerSha256","new-key").put("versionCode",300);
  org.json.JSONObject catalog=new org.json.JSONObject().put("apps",new org.json.JSONArray().put(other).put(item));
  assertEquals(200,ApkUpdates.selectCatalog(catalog,"pl.srgmobile.testgps","old-key",100,34).getInt("versionCode"));
  assertNull(ApkUpdates.selectCatalog(catalog,"pl.srgmobile.classic.lcd23","old-key",100,34));
  assertNull(ApkUpdates.selectCatalog(catalog,"pl.srgmobile.testgps","missing-key",100,34));
  assertNull(ApkUpdates.selectCatalog(catalog,"pl.srgmobile.testgps","old-key",200,34));
  assertNull(ApkUpdates.selectCatalog(catalog,"pl.srgmobile.testgps","old-key",100,25));
  item.put("file","../escape.apk");assertNull(ApkUpdates.selectCatalog(catalog,"pl.srgmobile.testgps","old-key",100,34));
 }
 private org.json.JSONObject asset(String name) throws Exception{return new org.json.JSONObject().put("name",name).put("browser_download_url","https://github.com/projekt-debica-omsi2/srg/releases/download/v1.4.97/"+name);}
 @Test public void previousIsSeparateFromLatestAndFromOtherEditions() throws Exception{
  org.json.JSONArray assets=new org.json.JSONArray().put(asset("SRGMobile-TestGPS-1.4.97.apk")).put(asset("SRGMobile-TestGPS-previous-1.4.96.apk")).put(asset("SRGMobile-Public-previous-1.4.96.apk"));
  org.json.JSONArray releases=new org.json.JSONArray().put(new org.json.JSONObject().put("assets",assets));
  org.json.JSONObject old=ApkUpdates.select(releases,"pl.srgmobile.testgps","1.4.95-testgps");assertTrue(old.has("latest"));assertFalse(old.has("previous"));
  org.json.JSONObject current=ApkUpdates.select(releases,"pl.srgmobile.testgps","1.4.97-testgps");assertFalse(current.has("latest"));assertEquals("SRGMobile-TestGPS-previous-1.4.96.apk",current.getJSONObject("previous").getString("name"));
  org.json.JSONObject rollback=ApkUpdates.select(releases,"pl.srgmobile.testgps","1.4.97-rollback-1.4.96-testgps");assertFalse(rollback.has("latest"));assertFalse(rollback.has("previous"));
 }
 @Test public void separatesInstalledEditions(){
  assertTrue(ApkUpdates.matchesEdition("SRGMobile-1.4.93.apk","pl.srgmobile.classic.lcd23"));
  assertFalse(ApkUpdates.matchesEdition("SRGMobile-Public-1.4.93.apk","pl.srgmobile.classic.lcd23"));
  assertFalse(ApkUpdates.matchesEdition("SRGMobile-TestGPS-1.4.93.apk","pl.srgmobile.classic.lcd23"));
  assertTrue(ApkUpdates.matchesEdition("SRGMobile-Public-1.4.93.apk","pl.srgmobile.publicapp"));
  assertTrue(ApkUpdates.matchesEdition("SRGMobile-TestGPS-1.4.93.apk","pl.srgmobile.testgps"));
  assertFalse(ApkUpdates.matchesEdition("SRGMobile-1.4.93.apk","pl.srgmobile.testgps"));
 }
 @Test public void comparesNumericalVersions(){
  assertTrue(ApkUpdates.newer("SRGMobile-1.4.100.apk","1.4.92-testgps"));
  assertFalse(ApkUpdates.newer("v1.4.91","1.4.92"));assertFalse(ApkUpdates.newer("v1.4.92","1.4.92"));
  assertFalse(ApkUpdates.newer("no-version","1.4.92"));
 }
}
