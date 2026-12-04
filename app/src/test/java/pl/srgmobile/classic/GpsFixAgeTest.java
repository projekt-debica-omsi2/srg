package pl.srgmobile.classic;
import org.junit.Test;
import static org.junit.Assert.*;
public class GpsFixAgeTest {
 @Test public void delayedCallbackCannotMakeAnOldMeasurementFresh(){
  assertFalse(GpsFixAge.fresh(60000000000L,1000000000L));
  assertEquals(59000L,GpsFixAge.millis(60000000000L,1000000000L));
 }
 @Test public void futureAndMissingMeasurementsAreRejected(){
  assertFalse(GpsFixAge.fresh(10000000000L,0));
  assertFalse(GpsFixAge.fresh(10000000000L,10000000001L));
  assertTrue(GpsFixAge.fresh(10000000000L,9000000000L));
 }
 @Test public void nativeRecoveryContinuesWithoutWebviewButDoesNotLoopWhileFresh(){
  assertTrue(GpsFixAge.recover(100000,1000000000L,-1));
  assertFalse(GpsFixAge.recover(114999,1000000000L,100000));
  assertTrue(GpsFixAge.recover(115000,1000000000L,100000));
  assertFalse(GpsFixAge.recover(115000,114000000000L,100000));
 }
}
