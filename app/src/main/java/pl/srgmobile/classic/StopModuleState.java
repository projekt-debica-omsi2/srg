package pl.srgmobile.classic;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import java.util.ArrayDeque;

/** Ostatni stan modułu STOP, liczniki i historia. Czas monotoniczny podaje wywołujący. */
final class StopModuleState implements StopFrames.Listener {
    static final long FRESH_MS = 1200;
    /** Tak długo tablice LED pokazują duży STOP po naciśnięciu przycisku. */
    static final long LED_STOP_MS = 5000;
    private static final int HISTORY_LIMIT = 60;

    private static final class Event {
        final long at; final String text;
        Event(long at, String text) { this.at = at; this.text = text; }
    }

    private final StopFrames frames = new StopFrames(this);
    private final ArrayDeque<Event> history = new ArrayDeque<>();
    private StopFrames.Frame last;
    private long lastAt, valid, badCrc, malformed, missed, now, wall;
    private long pressId, pressAt;
    private int sinceOpen;
    private boolean open, firstAfterOpen;

    synchronized void opened() { open = true; firstAfterOpen = true; sinceOpen = 0; frames.reset(); }
    synchronized void closed() { open = false; sinceOpen = 0; }

    synchronized void receive(byte[] data, long monotonicMs, long wallMs) {
        if (!open) return;
        now = monotonicMs; wall = wallMs;
        frames.push(data);
    }

    @Override public void onFrame(StopFrames.Frame frame) {
        if (last != null && frame.number != ((last.number + 1) & 0xffffffffL)) {
            if (frame.number <= last.number) note(wall, "ESP32 uruchomiło się ponownie");
            else if (!firstAfterOpen) missed += frame.number - last.number - 1;
        }
        if (last == null || last.lamp != frame.lamp) note(wall, "Lampka STOP: " + (frame.lamp ? "świeci" : "zgaszona"));
        if (last == null || last.door != frame.door) note(wall, "Drzwi: " + (frame.door ? "otwarte" : "zamknięte"));
        if (last == null || last.requested != frame.requested) note(wall, "Żądanie zatrzymania: " + (frame.requested ? "TAK" : "NIE"));
        // Pierwsza ramka po połączeniu może pokazywać stare żądanie, więc nie jest nowym naciśnięciem.
        if (last != null && !firstAfterOpen && !last.requested && frame.requested) pressed(now);
        last = frame; lastAt = now; valid++; sinceOpen++; firstAfterOpen = false;
    }
    // Przed pierwszą poprawną ramką może nadawać bootloader ESP32 albo zupełnie inne urządzenie.
    @Override public void onBadCrc() { if (sinceOpen > 0) badCrc++; }
    @Override public void onMalformed() { if (sinceOpen > 0) malformed++; }

    synchronized void note(long wallMs, String text) {
        history.addFirst(new Event(wallMs, text));
        if (history.size() > HISTORY_LIMIT) history.removeLast();
    }

    synchronized void pressed(long monotonicMs) { pressId++; pressAt = monotonicMs; }
    synchronized long pressId() { return pressId; }
    synchronized boolean justPressed(long monotonicMs) { return pressId > 0 && monotonicMs - pressAt < LED_STOP_MS; }

    synchronized int framesSinceOpen() { return sinceOpen; }
    synchronized boolean fresh(long monotonicMs) { return open && sinceOpen > 0 && monotonicMs - lastAt <= FRESH_MS; }
    synchronized long lastFrameAt() { return lastAt; }
    synchronized boolean requested(long monotonicMs) { return fresh(monotonicMs) && last.requested; }

    /** Zmiana tej wartości oznacza, że ekran kierowcy musi dostać nowy stan. */
    synchronized String signature(long monotonicMs) {
        return pressId + (fresh(monotonicMs) ? ":1" + last.lamp + last.door + last.requested : ":0");
    }

    synchronized JSONObject json(long monotonicMs) throws JSONException {
        JSONArray events = new JSONArray();
        for (Event event : history) events.put(new JSONObject().put("at", event.at).put("text", event.text));
        JSONObject out = new JSONObject().put("fresh", fresh(monotonicMs)).put("valid", valid).put("badCrc", badCrc)
                .put("malformed", malformed).put("missed", missed).put("history", events)
                .put("pressId", pressId).put("justPressed", justPressed(monotonicMs));
        if (last != null) out.put("number", last.number).put("ageMs", Math.max(0, monotonicMs - lastAt))
                .put("lamp", last.lamp).put("door", last.door).put("requested", last.requested);
        return out;
    }
}
