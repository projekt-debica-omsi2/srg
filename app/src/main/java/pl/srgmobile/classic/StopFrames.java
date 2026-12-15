package pl.srgmobile.classic;

import java.nio.charset.StandardCharsets;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Dekoder protokołu SRG STOP USB v0.2: SRGSTOP,1,NUMER,STOP,DRZWI,ZADANIE*CRC8 LF. */
final class StopFrames {
    static final class Frame {
        final long number;
        final boolean lamp, door, requested;
        Frame(long number, boolean lamp, boolean door, boolean requested) {
            this.number = number; this.lamp = lamp; this.door = door; this.requested = requested;
        }
    }

    interface Listener {
        void onFrame(Frame frame);
        void onBadCrc();
        void onMalformed();
    }

    private static final int MAX_LINE = 100;
    private static final Pattern CHECKED = Pattern.compile("(SRGSTOP,[^*]*)\\*([0-9A-Fa-f]{2})");
    private static final Pattern BODY = Pattern.compile("SRGSTOP,1,([0-9]{1,10}),([01]),([01]),([01])");

    private final Listener listener;
    private final StringBuilder line = new StringBuilder();
    private boolean overflow, synced;

    StopFrames(Listener listener) { this.listener = listener; }

    static int crc8(String text) {
        int crc = 0;
        for (byte value : text.getBytes(StandardCharsets.US_ASCII)) {
            crc ^= value & 0xff;
            for (int bit = 0; bit < 8; bit++) crc = ((crc & 0x80) != 0 ? (crc << 1) ^ 0x07 : crc << 1) & 0xff;
        }
        return crc;
    }

    /** Po otwarciu portu pierwsza linia bywa ucięta, więc nie liczy się jako błąd. */
    void reset() { line.setLength(0); overflow = false; synced = false; }

    void push(byte[] data) {
        for (byte raw : data) {
            int value = raw & 0xff;
            if (value == '\n') { finishLine(); continue; }
            if (overflow) continue;
            if (line.length() >= MAX_LINE) { overflow = true; continue; }
            line.append((char) value);
        }
    }

    private void finishLine() {
        String text = line.toString();
        boolean tooLong = overflow, first = !synced;
        line.setLength(0); overflow = false; synced = true;
        if (text.endsWith("\r")) text = text.substring(0, text.length() - 1);
        if (text.isEmpty() && !tooLong) return;
        Matcher checked = CHECKED.matcher(text);
        if (tooLong || !checked.matches()) { if (!first) listener.onMalformed(); return; }
        if (crc8(checked.group(1)) != Integer.parseInt(checked.group(2), 16)) {
            if (!first) listener.onBadCrc();
            return;
        }
        Matcher body = BODY.matcher(checked.group(1));
        if (!body.matches()) { listener.onMalformed(); return; }
        long number = Long.parseLong(body.group(1));
        boolean lamp = body.group(2).equals("1"), door = body.group(3).equals("1"), requested = body.group(4).equals("1");
        // Firmware kasuje żądanie przy otwartych drzwiach; inna kombinacja to uszkodzone dane.
        if (number > 0xffffffffL || door && requested) { listener.onMalformed(); return; }
        listener.onFrame(new Frame(number, lamp, door, requested));
    }
}
