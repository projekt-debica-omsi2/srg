package pl.srgmobile.classic;

import java.util.concurrent.ConcurrentHashMap;

/** Jeden adapter USB ma w aplikacji najwyżej jednego właściciela: R&G, IBIS albo moduł STOP. */
final class UsbOwners {
    private static final ConcurrentHashMap<Integer, Object> owners = new ConcurrentHashMap<>();
    private UsbOwners() { }
    static boolean claim(int deviceId, Object owner) { return owners.putIfAbsent(deviceId, owner) == null; }
    static void release(int deviceId, Object owner) { owners.remove(deviceId, owner); }
    static boolean usedByOther(int deviceId, Object owner) {
        Object current = owners.get(deviceId);
        return current != null && current != owner;
    }
}
