package pl.srgmobile.classic;

/** Use satellite measurement time, not callback or network arrival time. */
final class GpsFixAge {
    static final long FRESH_MS=30000L;
    static final long RECOVERY_MS=15000L;
    static long millis(long nowNanos,long fixNanos) {
        if(fixNanos<=0||fixNanos>nowNanos)return Long.MAX_VALUE;
        return (nowNanos-fixNanos)/1000000L;
    }
    static boolean fresh(long nowNanos,long fixNanos) {return millis(nowNanos,fixNanos)<=FRESH_MS;}
    static boolean recover(long nowMillis,long fixNanos,long lastAttemptMillis) {
        return !fresh(nowMillis*1000000L,fixNanos)&&(lastAttemptMillis<0||nowMillis<lastAttemptMillis||nowMillis-lastAttemptMillis>=RECOVERY_MS);
    }
}
