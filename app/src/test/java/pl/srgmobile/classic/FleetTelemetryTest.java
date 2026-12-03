package pl.srgmobile.classic;
import org.json.*;
import org.junit.Test;
import static org.junit.Assert.*;
public class FleetTelemetryTest {
    @Test public void sendsRealNativeFixWithoutCourseOrWebViewSnapshot() throws Exception {
        JSONObject p=FleetTelemetry.payload(null);FleetTelemetry.fix(p,50.05,21.4,4,500,1000000);
        assertTrue(p.isNull("duty"));assertEquals("Bez kursu",p.getString("direction"));
        assertEquals(0,p.getJSONArray("route").length());assertTrue(FleetTelemetry.fresh(p,1000000));
        assertEquals(999500,p.getLong("capturedAt"));
    }
    @Test public void oldFixIsNeverMadeFreshByHeartbeatOrProbe() throws Exception {
        JSONObject p=FleetTelemetry.payload(null);FleetTelemetry.fix(p,50,21,4,600000,1000000);
        assertTrue(p.getBoolean("cached"));assertFalse(FleetTelemetry.fresh(p,1000000));
        assertFalse(FleetTelemetry.fresh(p,1005000));assertEquals(400000,p.getLong("capturedAt"));
    }
    @Test public void preservesCourseAndRejectsFutureInvalidOrMissingFix() throws Exception {
        JSONObject p=FleetTelemetry.payload("{duty:'S-24',direction:'Grudna',route:[{name:'A'}]}");
        assertFalse(FleetTelemetry.fresh(p,1000000));FleetTelemetry.fix(p,50,21,4,0,1000000);
        assertEquals("S-24",p.getString("duty"));assertEquals(1,p.getJSONArray("route").length());
        assertFalse(FleetTelemetry.fresh(p,999999));assertFalse(FleetTelemetry.fresh(p,1030001));
        p.put("lat",95);assertFalse(FleetTelemetry.fresh(p,1000000));
    }
}
