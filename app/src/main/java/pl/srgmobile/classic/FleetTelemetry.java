package pl.srgmobile.classic;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

final class FleetTelemetry {
    static JSONObject payload(String snapshot) throws JSONException {
        if (snapshot != null) return new JSONObject(snapshot);
        return new JSONObject().put("duty", JSONObject.NULL).put("tripNo", JSONObject.NULL)
            .put("direction", "Bez kursu").put("currentStop", "—").put("nextStop", "—")
            .put("delay", "—").put("route", new JSONArray());
    }
    static void fix(JSONObject p, double lat, double lon, float accuracy, long age, long now) throws JSONException {
        if (age < 0) age = Long.MAX_VALUE;
        p.put("lat", lat).put("lon", lon).put("accuracy", accuracy).put("ageMs", age)
            .put("capturedAt", age == Long.MAX_VALUE ? JSONObject.NULL : now-age).put("cached", age>30000);
    }
    static boolean fresh(JSONObject p, long now) {
        long captured=p.optLong("capturedAt",0),age=now-captured;
        double lat=p.optDouble("lat",Double.NaN),lon=p.optDouble("lon",Double.NaN);
        return !p.optBoolean("cached")&&captured>0&&age>=0&&age<=30000
            &&Double.isFinite(lat)&&Double.isFinite(lon)&&Math.abs(lat)<=90&&Math.abs(lon)<=180;
    }
}
