package pl.srgmobile.classic;
import org.junit.Test;
import static org.junit.Assert.*;
public class BatteryBridgeTest {
    @Test public void normalizesNonHundredScale() {
        assertEquals(75, BatteryBridge.percent(150,200));
        assertEquals(0, BatteryBridge.percent(0,100));
        assertEquals(100, BatteryBridge.percent(100,100));
        assertEquals(33, BatteryBridge.percent(1,3));
    }
    @Test public void unknownReadingsAreNotShownAsZeroBattery() {
        assertEquals(-1, BatteryBridge.percent(-1,100));
        assertEquals(-1, BatteryBridge.percent(1,0));
        assertEquals(-1, BatteryBridge.percent(1,-1));
        assertEquals(100, BatteryBridge.percent(1000,100));
    }
}
