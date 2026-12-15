package pl.srgmobile.classic;

import static org.junit.Assert.*;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Random;
import org.json.JSONObject;
import org.junit.Test;

public class StopModuleStateTest {
    private long now = 1000;
    private final StopModuleState state = new StopModuleState();

    private static String frame(long number, int lamp, int door, int requested) {
        String body = "SRGSTOP,1," + number + "," + lamp + "," + door + "," + requested;
        return body + String.format("*%02X\n", StopFrames.crc8(body));
    }
    private void send(String text) { state.receive(text.getBytes(StandardCharsets.ISO_8859_1), now, now); }
    private JSONObject json() throws Exception { return state.json(now); }
    private static byte[] log() throws Exception {
        try (InputStream in = StopModuleStateTest.class.getResourceAsStream("/srg-stop-usb-log.txt")) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buffer = new byte[8192]; int n;
            while ((n = in.read(buffer)) != -1) out.write(buffer, 0, n);
            return out.toByteArray();
        }
    }
    private static int lines(byte[] data) { int n = 0; for (byte b : data) if (b == '\n') n++; return n; }

    @Test public void crcMatchesStandardVectorAndRealFrames() {
        assertEquals(0xF4, StopFrames.crc8("123456789"));
        assertEquals(0xBC, StopFrames.crc8("SRGSTOP,1,892,0,0,0"));
        assertEquals(0x06, StopFrames.crc8("SRGSTOP,1,893,1,0,1"));
        assertEquals(0xD2, StopFrames.crc8("SRGSTOP,1,1037,0,0,1"));
        assertEquals(0x66, StopFrames.crc8("SRGSTOP,1,1083,0,1,0"));
        assertEquals(0x6B, StopFrames.crc8("SRGSTOP,1,1097,0,0,0"));
    }

    /** Log użytkownika: 2720 linii, w dwóch miejscach 64 zakłócone bajty w miejscu ramek 1643-1644 i 1667-1668. */
    private void assertRealLog() throws Exception {
        assertEquals(2718, json().getInt("valid"));
        assertEquals(0, json().getInt("badCrc"));
        assertEquals(2, json().getInt("malformed"));
        assertEquals(4, json().getInt("missed"));
        assertEquals(2730, json().getLong("number"));
    }

    @Test public void realLogIsDecoded() throws Exception {
        byte[] log = log();
        assertEquals(2720, lines(log));
        state.opened();
        state.receive(log, now, now);
        assertRealLog();
    }

    @Test public void fragmentationDoesNotChangeTheResult() throws Exception {
        byte[] log = log();
        Random random = new Random(7);
        state.opened();
        for (int at = 0; at < log.length; ) {
            int end = Math.min(log.length, at + 1 + random.nextInt(40));
            state.receive(Arrays.copyOfRange(log, at, end), now, now);
            at = end;
        }
        assertRealLog();
    }

    @Test public void damagedFramesAreCountedAndNeverUsed() throws Exception {
        state.opened();
        send(frame(1, 0, 0, 0));
        send(frame(2, 1, 0, 1).replace(",1,0,1*", ",1,0,0*"));
        send("szum\n" + "x".repeat(500) + "\n");
        send(frame(3, 0, 1, 1));
        assertEquals(1, json().getInt("badCrc"));
        assertEquals(3, json().getInt("malformed"));
        assertEquals(1, json().getInt("valid"));
        assertFalse(state.requested(now));
        send(frame(4, 1, 0, 1));
        assertTrue(state.requested(now));
        assertEquals(2, json().getInt("missed"));
    }

    @Test public void cutFirstLineAndBootTextAreNotErrors() throws Exception {
        state.opened();
        send("P,1,7,0,0,0*00\r\nrst:0x1 (POWERON_RESET)\nets Jun 8 2016\n" + frame(0, 0, 0, 0).replace("\n", "\r\n"));
        assertEquals(1, json().getInt("valid"));
        assertEquals(0, json().getInt("badCrc") + json().getInt("malformed"));
    }

    @Test public void requestFollowsOnlyTheModule() {
        state.opened();
        send(frame(1, 1, 0, 1));
        assertTrue(state.requested(now));
        send(frame(2, 0, 0, 1));
        assertTrue("Puszczenie przycisku nie kasuje STOP", state.requested(now));
        send(frame(3, 0, 1, 0));
        assertFalse("Otwarcie drzwi kasuje STOP", state.requested(now));
    }

    @Test public void staleRequestIsNotConfirmed() {
        state.opened();
        send(frame(1, 1, 0, 1));
        now += StopModuleState.FRESH_MS;
        assertTrue(state.requested(now));
        now++;
        assertFalse(state.fresh(now));
        assertFalse(state.requested(now));
    }

    @Test public void reconnectNeedsNewFrameAndDetectsRestart() throws Exception {
        state.opened();
        send(frame(50, 1, 0, 1));
        state.closed();
        assertFalse(state.requested(now));
        send(frame(51, 1, 0, 1));
        assertEquals("Po zamknięciu portu dane są ignorowane", 1, json().getInt("valid"));
        state.opened();
        assertFalse("Stary STOP nie wraca po ponownym otwarciu", state.requested(now));
        send(frame(90, 0, 0, 1));
        assertTrue(state.requested(now));
        assertEquals("Przerwa w połączeniu to nie zgubione ramki", 0, json().getInt("missed"));
        send(frame(0, 0, 0, 0));
        assertFalse(state.requested(now));
        assertTrue(json().getJSONArray("history").toString().contains("ponownie"));
    }

    @Test public void counterWrapsAround() throws Exception {
        state.opened();
        send(frame(4294967295L, 0, 0, 0) + frame(0, 0, 0, 0));
        assertEquals(2, json().getInt("valid"));
        assertEquals(0, json().getInt("missed"));
        assertFalse(json().getJSONArray("history").toString().contains("ponownie"));
    }

    @Test public void historyIsBounded() throws Exception {
        for (int i = 0; i < 200; i++) state.note(i, "zdarzenie " + i);
        assertEquals(60, json().getJSONArray("history").length());
        assertEquals("zdarzenie 199", json().getJSONArray("history").getJSONObject(0).getString("text"));
    }

    @Test public void portHasOneOwner() {
        Object rg = new Object(), stop = new Object();
        assertTrue(UsbOwners.claim(7, rg));
        assertFalse(UsbOwners.claim(7, stop));
        assertTrue(UsbOwners.usedByOther(7, stop));
        UsbOwners.release(7, stop);
        assertTrue("Obcy nie zwolni portu", UsbOwners.usedByOther(7, stop));
        UsbOwners.release(7, rg);
        assertTrue(UsbOwners.claim(7, stop));
        UsbOwners.release(7, stop);
    }
}
