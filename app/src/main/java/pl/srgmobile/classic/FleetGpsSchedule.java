package pl.srgmobile.classic;

/** Monotonic watchdog cadence, independent of WebView timers and the phone's clock. */
final class FleetGpsSchedule {
    static final long INTERVAL_MS = 60 * 1000L;
    private long last = -1;
    synchronized boolean due(long now) {
        if (last < 0 || now < last || now - last >= INTERVAL_MS) { last = now; return true; }
        return false;
    }
    synchronized void reset() { last = -1; }
}
