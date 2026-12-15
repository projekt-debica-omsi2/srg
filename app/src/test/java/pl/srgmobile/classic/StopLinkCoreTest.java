package pl.srgmobile.classic;

import static org.junit.Assert.*;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.json.JSONObject;
import org.junit.Test;

/** Łączenie, ponowne podłączenie, restart aplikacji i podział portów z R&G na symulowanej magistrali USB. */
public class StopLinkCoreTest {
    private static final int CP210X = 0x10C4, CH340 = 0x1A86;

    private final class Bus implements StopLinkCore.Usb {
        final Map<Integer, StopLinkCore.Device> plugged = new LinkedHashMap<>();
        final Set<Integer> allowed = new HashSet<>(), sending = new HashSet<>(), rg = new HashSet<>();
        final List<Integer> asked = new ArrayList<>(), opened = new ArrayList<>();
        JSONObject saved; boolean auto = true, service;
        int openId = -1;

        @Override public List<StopLinkCore.Device> devices() {
            List<StopLinkCore.Device> out = new ArrayList<>();
            for (StopLinkCore.Device device : plugged.values()) if (!rg.contains(device.id)) out.add(device);
            return out;
        }
        @Override public boolean allowed(int id) { return allowed.contains(id); }
        @Override public void ask(int id) { asked.add(id); }
        @Override public void open(int id) { assertEquals("Najwyżej jeden port", -1, openId); openId = id; opened.add(id); }
        @Override public void close() { openId = -1; }
        @Override public void save(JSONObject device, boolean value) { saved = device; auto = value; }
        @Override public void service(boolean on) { service = on; }
        @Override public void changed() { }
    }

    private final Bus bus = new Bus();
    private long now = 100000, number;
    private int lamp, door, requested;
    private StopLinkCore link = start();

    private StopLinkCore start() {
        StopLinkCore core = new StopLinkCore(bus, () -> now, () -> now, bus.saved, bus.auto);
        core.resumed(true);
        return core;
    }
    private StopLinkCore.Device device(int id, int vid, String serial) {
        return new StopLinkCore.Device(id, vid, 60000, "CP2102 USB to UART", serial, "adapter " + id);
    }
    private void plug(int id, int vid, String serial, boolean module) {
        bus.plugged.put(id, device(id, vid, serial));
        if (module) bus.sending.add(id);
        link.attached();
    }
    private void unplug(int id) {
        bus.plugged.remove(id); bus.allowed.remove(id); bus.sending.remove(id); bus.rg.remove(id);
        link.detached(id);
    }
    /** Upływ czasu: moduł nadaje co 200 ms, aplikacja sprawdza stan co 300 ms. */
    private void run(long ms) {
        for (long end = now + ms; now < end; ) {
            now += 100;
            if (now % 200 == 0) {
                String body = "SRGSTOP,1," + number++ + "," + lamp + "," + door + "," + requested;
                byte[] frame = (body + String.format("*%02X\n", StopFrames.crc8(body))).getBytes(StandardCharsets.US_ASCII);
                if (bus.openId != -1 && bus.sending.contains(bus.openId)) link.received(frame, now, now);
            }
            if (now % 300 == 0) link.tick();
        }
    }
    private JSONObject snapshot() throws Exception { return link.snapshot(); }
    private void connectModule() { plug(1, CP210X, "0001", true); bus.allowed.add(1); run(1500); assertTrue(link.isModule(1)); }

    @Test public void withoutModuleNothingIsShownOrAsked() throws Exception {
        run(60000);
        assertFalse(snapshot().getBoolean("lost"));
        assertFalse(snapshot().getBoolean("configured"));
        assertTrue(bus.asked.isEmpty());
        assertFalse(bus.service);
    }

    @Test public void moduleIsFoundByFramesAndRemembered() throws Exception {
        plug(1, CP210X, "0001", true);
        run(5000);
        assertEquals("Jedno pytanie o zgodę", List.of(1), bus.asked);
        assertEquals(-1, bus.openId);
        bus.allowed.add(1); link.permission(1, true);
        run(1500);
        assertTrue(link.isModule(1));
        assertTrue(snapshot().getBoolean("fresh"));
        assertEquals("0001", bus.saved.getString("serial"));
        assertTrue(bus.service);
    }

    @Test public void systemGrantOnAttachNeedsNoSecondQuestion() {
        plug(1, CP210X, "0001", true);
        run(900);
        bus.allowed.add(1);
        run(3000);
        assertTrue(link.isModule(1));
        assertTrue(bus.asked.isEmpty());
    }

    @Test public void refusalIsNotRepeatedUntilUserConnects() {
        plug(1, CP210X, "0001", true);
        run(3000);
        link.permission(1, false);
        run(120000);
        assertEquals(1, bus.asked.size());
        link.assign(1);
        assertEquals(2, bus.asked.size());
        bus.allowed.add(1); link.permission(1, true);
        run(1500);
        assertTrue(link.isModule(1));
    }

    @Test public void questionWaitsForVisibleScreen() {
        link.resumed(false);
        plug(1, CP210X, "0001", true);
        run(20000);
        assertTrue(bus.asked.isEmpty());
        link.resumed(true);
        run(600);
        assertEquals(1, bus.asked.size());
    }

    @Test public void otherCp2102IsReleasedForRgBoards() {
        plug(1, CP210X, "0001", false);
        bus.allowed.add(1);
        assertTrue("W trakcie sprawdzania R&G nie łączy się samo", link.mayBeModule(device(1, CP210X, "0001")));
        run(StopLinkCore.PROBE_MS + 1500);
        assertEquals(-1, bus.openId);
        assertFalse(link.mayBeModule(device(1, CP210X, "0001")));
        run(60000);
        assertEquals("Obcy adapter sprawdzony tylko raz", 1, bus.opened.size());
        assertNull(bus.saved);
    }

    @Test public void portUsedByRgIsNeverTouched() {
        link.openedElsewhere(1); bus.rg.add(1); bus.allowed.add(1);
        plug(1, CP210X, "0001", true);
        run(30000);
        bus.rg.remove(1);
        run(30000);
        assertTrue("Także po chwilowym zerwaniu R&G", bus.opened.isEmpty());
    }

    @Test public void moduleAndCh340BoardConverterWorkTogether() {
        bus.allowed.add(2);
        plug(2, CH340, "", false);
        connectModule();
        assertEquals(List.of(1), bus.opened);
        assertFalse(link.mayBeModule(device(2, CH340, "")));
        assertFalse(link.isModule(2));
        assertTrue(link.mayBeModule(device(1, CP210X, "0001")));
    }

    @Test public void twoUnknownCp2102NeedManualChoice() throws Exception {
        bus.allowed.add(1); bus.allowed.add(2);
        plug(1, CP210X, "0001", false); plug(2, CP210X, "0001", true);
        run(20000);
        assertTrue(bus.opened.isEmpty());
        assertEquals("choose", snapshot().getString("phase"));
        link.assign(2);
        run(1500);
        assertTrue(link.isModule(2));
        // Po restarcie oba wyglądają tak samo; zapamiętany moduł rozstrzygają ramki.
        bus.openId = -1; bus.opened.clear();
        link = start();
        run(8000);
        assertTrue(link.isModule(2));
        assertEquals(List.of(1, 2), bus.opened);
        assertFalse(link.mayBeModule(device(1, CP210X, "0001")));
    }

    @Test public void wrongManualChoiceIsReportedAndNotSaved() throws Exception {
        plug(2, CH340, "", false); bus.allowed.add(2);
        link.assign(2);
        run(StopLinkCore.MANUAL_PROBE_MS + 1000);
        assertEquals("rejected", snapshot().getString("phase"));
        assertEquals(-1, bus.openId);
        assertNull(bus.saved);
    }

    @Test public void staleStopDisappearsAndPortIsReopened() throws Exception {
        connectModule();
        lamp = 1; requested = 1; run(400);
        assertTrue(link.state.requested(now));
        bus.sending.remove(1);
        run(1600);
        assertFalse(link.state.requested(now));
        assertTrue(snapshot().getBoolean("lost"));
        assertEquals("silent", snapshot().getString("phase"));
        assertTrue("Milczący moduł nadal nie należy do R&G", link.isModule(1));
        run(9000);
        assertTrue(bus.opened.size() >= 2);
        requested = 0; bus.sending.add(1);
        run(9000);
        assertTrue(snapshot().getBoolean("fresh"));
        assertFalse(snapshot().getBoolean("lost"));
        assertFalse(link.state.requested(now));
    }

    @Test public void replugReconnectsWithNewDeviceId() throws Exception {
        connectModule();
        unplug(1);
        run(5000);
        assertTrue(snapshot().getBoolean("lost"));
        assertFalse(link.isModule(1));
        bus.allowed.add(7);
        plug(7, CP210X, "0001", true);
        run(1500);
        assertTrue(link.isModule(7));
        assertTrue(snapshot().getBoolean("fresh"));
        assertTrue(bus.asked.isEmpty());
    }

    @Test public void portErrorIsRetriedWithoutAsking() throws Exception {
        connectModule();
        link.failed("Utracono połączenie USB.");
        assertEquals(-1, bus.openId);
        run(StopLinkCore.RETRY_MS + 1500);
        assertTrue(snapshot().getBoolean("fresh"));
        assertTrue(bus.asked.isEmpty());
    }

    @Test public void appRestartResumesSavedModule() throws Exception {
        connectModule();
        bus.openId = -1;
        link = start();
        assertTrue(link.mayBeModule(device(1, CP210X, "0001")));
        assertFalse("Bez fałszywego alarmu zaraz po starcie", snapshot().getBoolean("lost"));
        run(1500);
        assertTrue(link.isModule(1));
        assertTrue(snapshot().getBoolean("fresh"));
    }

    @Test public void savedButAbsentModuleIsReportedAfterGrace() throws Exception {
        connectModule();
        unplug(1);
        link = start();
        run(StopLinkCore.START_GRACE_MS + 600);
        assertTrue(snapshot().getBoolean("lost"));
    }

    @Test public void disconnectStaysOffAndKeepsRgAway() throws Exception {
        connectModule();
        link.disconnect();
        run(60000);
        assertEquals(-1, bus.openId);
        assertEquals(1, bus.opened.size());
        assertFalse(snapshot().getBoolean("lost"));
        assertFalse(bus.service);
        assertTrue(link.mayBeModule(device(1, CP210X, "0001")));
        link = start();
        run(60000);
        assertEquals("Wyłączenie przetrwa restart", 1, bus.opened.size());
        link.assign(1);
        run(1500);
        assertTrue(link.isModule(1));
    }

    @Test public void forgottenModuleReturnsOnlyAfterReplug() throws Exception {
        connectModule();
        link.forget();
        run(60000);
        assertNull(bus.saved);
        assertFalse(snapshot().getBoolean("lost"));
        assertEquals(1, bus.opened.size());
        assertTrue("R&G nie przejmie ESP32", link.mayBeModule(device(1, CP210X, "0001")));
        unplug(1); bus.allowed.add(8);
        plug(8, CP210X, "0001", true);
        run(1500);
        assertTrue(link.isModule(8));
    }

    @Test public void serviceEndsLongAfterModuleIsGone() {
        connectModule();
        unplug(1);
        run(StopLinkCore.SERVICE_KEEP_MS - 5000);
        assertTrue(bus.service);
        run(10000);
        assertFalse(bus.service);
    }

    @Test public void ledStopFollowsOnlyNewPresses() throws Exception {
        connectModule();
        assertEquals(0, link.state.pressId());
        lamp = 1; requested = 1; run(400);
        assertEquals(1, link.state.pressId());
        assertTrue(link.state.justPressed(now));
        lamp = 0; run(6000);
        assertEquals("Podtrzymane żądanie to nie nowe naciśnięcie", 1, link.state.pressId());
        assertFalse(link.state.justPressed(now));
        // Żądanie zastane po ponownym połączeniu mogło powstać dawno temu.
        door = 1; requested = 0; run(400);
        link.failed("Utracono połączenie USB.");
        door = 0; requested = 1; run(StopLinkCore.RETRY_MS + 1500);
        assertTrue(link.state.requested(now));
        assertEquals(1, link.state.pressId());
        requested = 0; run(400); requested = 1; run(400);
        assertEquals(2, link.state.pressId());
        assertEquals(2, snapshot().getLong("pressId"));
        assertTrue(snapshot().getBoolean("justPressed"));
    }
}
