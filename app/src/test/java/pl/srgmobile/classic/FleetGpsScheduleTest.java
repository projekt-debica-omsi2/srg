package pl.srgmobile.classic;
import org.junit.Test;
import static org.junit.Assert.*;
public class FleetGpsScheduleTest {
    @Test public void initialRefreshThenOneMinuteMaximumCadence() {
        FleetGpsSchedule s=new FleetGpsSchedule();
        assertTrue(s.due(1000));assertFalse(s.due(60999));assertTrue(s.due(61000));
        assertFalse(s.due(61001));assertTrue(s.due(1200000));
    }
    @Test public void consentResetAndMonotonicResetAllowFreshRequest() {
        FleetGpsSchedule s=new FleetGpsSchedule();s.due(10000);s.reset();assertTrue(s.due(10001));
        assertTrue(s.due(1));assertFalse(s.due(2));
    }
}
