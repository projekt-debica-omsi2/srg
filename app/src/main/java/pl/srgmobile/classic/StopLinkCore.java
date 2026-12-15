package pl.srgmobile.classic;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.LongSupplier;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Decyzje o porcie modułu STOP: wybór adaptera, zgoda, rozpoznanie po ramkach, zanik danych i powrót.
 * Bez klas Androida, więc testowalne na komputerze. Metody zmieniające stan woła jeden wątek StopUsbLink;
 * isModule, mayBeModule i snapshot mogą być czytane z innych wątków.
 */
final class StopLinkCore {
    static final class Device {
        final int id, vid, pid; final String product, serial, name;
        Device(int id, int vid, int pid, String product, String serial, String name) {
            this.id = id; this.vid = vid; this.pid = pid;
            this.product = product == null ? "" : product; this.serial = serial == null ? "" : serial; this.name = name;
        }
        boolean cp210x() { return vid == 0x10C4; }
        JSONObject identity() {
            try { return new JSONObject().put("vid", vid).put("pid", pid).put("product", product).put("serial", serial); }
            catch (JSONException e) { throw new IllegalStateException(e); }
        }
    }

    interface Usb {
        List<Device> devices();
        boolean allowed(int id);
        void ask(int id);
        /** Otwiera port do odczytu; dane trafiają później do received(). */
        void open(int id) throws Exception;
        void close();
        void save(JSONObject device, boolean auto);
        void service(boolean on);
        void changed();
    }

    static final long PROBE_MS = 3500, MANUAL_PROBE_MS = 8000, SILENT_MS = 5000, RETRY_MS = 3000,
            REPROBE_MS = 10000, SYSTEM_GRANT_MS = 1500, START_GRACE_MS = 5000, SERVICE_KEEP_MS = 600000, IDLE_MS = 2000;

    final StopModuleState state = new StopModuleState();
    private final Usb usb;
    private final LongSupplier clock, wall;
    private final long startedAt;

    private volatile JSONObject saved;
    private volatile boolean auto;
    private volatile int confirmedId = -1;
    private volatile String phase = "idle", message = "Nie podłączono modułu.", deviceName = "";
    private final Set<Integer> foreign = ConcurrentHashMap.newKeySet(), modules = ConcurrentHashMap.newKeySet();
    private final Map<Integer, Long> rejectedAt = new ConcurrentHashMap<>();

    private final Set<Integer> asked = new HashSet<>(), denied = new HashSet<>();
    private final Map<Integer, Long> seenAt = new HashMap<>();
    private boolean resumed, serviceWanted;
    private int activeId = -1, manualId = -1;
    private long openedAt, nextTry, lostAt;

    StopLinkCore(Usb usb, LongSupplier clock, LongSupplier wall, JSONObject saved, boolean auto) {
        this.usb = usb; this.clock = clock; this.wall = wall; this.saved = saved; this.auto = auto;
        startedAt = clock.getAsLong();
    }

    // ---- Podział portów z tablicami R&G i IBIS ----

    /** Port potwierdzony ramkami SRGSTOP jest zajęty do odłączenia, także gdy moduł chwilowo milczy. */
    boolean isModule(int id) { return id == confirmedId; }

    /** Nierozpoznany CP210x: R&G nie może go otworzyć samo, ręczny wybór pozostaje możliwy. */
    boolean mayBeModule(Device device) {
        if (modules.contains(device.id)) return true;
        if (foreign.contains(device.id) || rejectedAt.containsKey(device.id)) return false;
        return auto && device.cp210x() || matchesSaved(device);
    }

    /** R&G lub IBIS otworzyły ten adapter: moduł STOP nie sięgnie po niego do odłączenia. */
    void openedElsewhere(int id) { foreign.add(id); }

    // ---- Stan do pokazania ----

    private boolean lost(long now) {
        return saved != null && auto && !state.fresh(now) && (state.lastFrameAt() > 0 || now - startedAt > START_GRACE_MS);
    }

    String signature() {
        long now = clock.getAsLong();
        return phase + message + deviceName + auto + (saved != null) + lost(now) + state.signature(now);
    }

    JSONObject snapshot() throws JSONException {
        long now = clock.getAsLong();
        return state.json(now).put("configured", saved != null).put("auto", auto).put("lost", lost(now))
                .put("phase", phase).put("message", message).put("device", deviceName);
    }

    private void status(String newPhase, String text) { phase = newPhase; message = text; usb.changed(); }
    private void note(String text) { state.note(wall.getAsLong(), text); }

    // ---- Zdarzenia ----

    void resumed(boolean value) {
        resumed = value;
        // Po powrocie ekranu można uruchomić usługę, której Android nie pozwolił wystartować w tle.
        if (value && confirmedId != -1) keepService();
    }

    void received(byte[] data, long at, long wallAt) { state.receive(data, at, wallAt); usb.changed(); }

    void attached() { nextTry = 0; }

    void permission(int id, boolean granted) {
        if (granted) { denied.remove(id); return; }
        denied.add(id);
        if (manualId == id) manualId = -1;
        note("Android odmówił dostępu do USB");
    }

    void detached(int id) {
        seenAt.remove(id); asked.remove(id); denied.remove(id); foreign.remove(id); modules.remove(id); rejectedAt.remove(id);
        if (manualId == id) manualId = -1;
        if (activeId == id) close();
        if (confirmedId == id) {
            release();
            note("Odłączono moduł STOP");
            status("lost", "Moduł odłączony. Czekam na ponowne podłączenie.");
        }
        nextTry = 0;
    }

    /** Błąd portu: zamknij, pamiętaj potwierdzony moduł i spróbuj ponownie. */
    void failed(String text) {
        boolean wasModule = activeId != -1 && activeId == confirmedId;
        close();
        nextTry = clock.getAsLong() + RETRY_MS;
        if (wasModule) { note(text); status("lost", text); }
        else status("idle", text);
    }

    void assign(int id) {
        if (id == confirmedId && activeId == id) return;
        close(); release();
        setAuto(true); manualId = id; nextTry = 0;
        rejectedAt.remove(id); foreign.remove(id); denied.remove(id); asked.remove(id);
        tick();
    }

    void busy() { status("busy", "Ten port jest używany przez tablice R&G lub IBIS. Najpierw rozłącz go tam."); }

    void disconnect() {
        setAuto(false); manualId = -1; close(); release();
        note("Rozłączono ręcznie");
        status("off", "Automatyczne łączenie wyłączone. Użyj Połącz, aby je włączyć.");
    }

    void forget() {
        int current = confirmedId != -1 ? confirmedId : activeId;
        if (current != -1) foreign.add(current);
        saved = null; setAuto(true); manualId = -1; close(); release();
        note("Usunięto zapamiętany moduł");
        status("idle", "Moduł zapomniany. Zostanie wykryty po ponownym podłączeniu.");
    }

    private void setAuto(boolean value) { auto = value; usb.save(saved, auto); }

    // ---- Cykl pracy ----

    void tick() {
        long now = clock.getAsLong();
        if (activeId != -1) {
            if (confirmedId == activeId) watchLive(now); else watchProbe(now);
        } else {
            if (confirmedId == -1 && serviceWanted && now - lostAt > SERVICE_KEEP_MS) stopService();
            if (auto && now >= nextTry) search(now);
        }
        usb.changed();
    }

    private void watchProbe(long now) {
        boolean manual = manualId == activeId;
        if (state.framesSinceOpen() >= 2) { confirm(); return; }
        if (now - openedAt <= (manual ? MANUAL_PROBE_MS : PROBE_MS)) return;
        rejectedAt.put(activeId, now);
        manualId = -1;
        close();
        if (manual) status("rejected", "Na wybranym porcie nie ma ramek SRGSTOP. To nie jest moduł STOP albo moduł nie nadaje.");
        else status("idle", "Podłączony adapter nie nadaje ramek SRGSTOP.");
    }

    private void confirm() {
        confirmedId = activeId; manualId = -1;
        modules.add(confirmedId);
        for (Device device : usb.devices()) if (device.id == confirmedId) {
            deviceName = device.name;
            saved = device.identity();
        }
        usb.save(saved, auto);
        note("Połączono z modułem STOP");
        keepService();
        status("live", "Odbieram dane z ESP32.");
    }

    private void watchLive(long now) {
        if (state.fresh(now)) {
            if (!phase.equals("live")) {
                note("Ramki znów są aktualne");
                status("live", "Odbieram dane z ESP32.");
            }
            return;
        }
        if (phase.equals("live")) {
            note("Brak aktualnych ramek");
            status("silent", "Moduł podłączony, ale nie nadaje aktualnych ramek.");
        }
        if (now - Math.max(openedAt, state.lastFrameAt()) > SILENT_MS) failed("Brak danych z ESP32. Ponawiam połączenie.");
    }

    private void search(long now) {
        List<Device> all = usb.devices();
        Set<Integer> present = new HashSet<>();
        for (Device device : all) { present.add(device.id); seenAt.putIfAbsent(device.id, now); }
        for (Integer id : new ArrayList<>(seenAt.keySet())) if (!present.contains(id)) detached(id);
        Device chosen = choose(all, now);
        if (chosen == null) {
            // Nowe urządzenie i tak zeruje nextTry, więc bez kandydata wystarczy rzadkie sprawdzanie.
            nextTry = now + IDLE_MS;
            if (all.isEmpty() && !phase.equals("lost"))
                status("idle", saved == null ? "Nie podłączono modułu." : "Czekam na podłączenie modułu.");
            return;
        }
        if (!usb.allowed(chosen.id)) { askPermission(chosen.id, now); return; }
        activeId = chosen.id;
        openedAt = now;
        state.opened();
        if (activeId != confirmedId) status("probing", "Sprawdzam, czy to moduł STOP…");
        try { usb.open(chosen.id); }
        catch (Exception e) {
            if (manualId == chosen.id) manualId = -1;
            failed("Nie otwarto portu USB: " + e.getMessage());
        }
    }

    private Device choose(List<Device> all, long now) {
        List<Device> matching = new ArrayList<>(), unknown = new ArrayList<>();
        for (Device device : all) {
            if (device.id == manualId || device.id == confirmedId) return device;
            if (foreign.contains(device.id)) continue;
            Long rejected = rejectedAt.get(device.id);
            boolean known = matchesSaved(device);
            // Zapamiętany moduł mógł się dłużej uruchamiać, więc sprawdź go ponownie.
            if (rejected != null && !(known && now - rejected > REPROBE_MS)) continue;
            if (known) matching.add(device); else if (device.cp210x()) unknown.add(device);
        }
        // Jednakowe CP2102 często mają ten sam numer seryjny. Rozstrzygają ramki, sprawdzane po kolei.
        if (!matching.isEmpty()) return matching.get(0);
        if (unknown.size() == 1) return unknown.get(0);
        if (unknown.size() > 1) status("choose", "Wykryto kilka podobnych adapterów. Wybierz moduł STOP i użyj Połącz.");
        return null;
    }

    private void askPermission(int id, long now) {
        if (denied.contains(id)) { status("denied", "Brak zgody na USB. Użyj Połącz, aby zapytać ponownie."); return; }
        if (asked.contains(id)) return;
        // Przy podłączeniu Android sam może zapytać o otwarcie aplikacji i od razu nadać zgodę.
        if (!resumed || manualId != id && now - seenAt.get(id) < SYSTEM_GRANT_MS) return;
        asked.add(id);
        status("permission", "Zezwól na dostęp do USB.");
        usb.ask(id);
    }

    private void close() {
        if (activeId != -1) usb.close();
        activeId = -1;
        state.closed();
    }

    /** Port przestaje należeć do modułu: po odłączeniu, rozłączeniu ręcznym albo zmianie wyboru. */
    private void release() {
        if (confirmedId != -1) lostAt = clock.getAsLong();
        confirmedId = -1;
        if (!auto || saved == null) stopService();
    }

    private void keepService() { serviceWanted = true; usb.service(true); }
    private void stopService() { if (serviceWanted) { serviceWanted = false; usb.service(false); } }

    // ---- Rozpoznanie zapamiętanego urządzenia ----

    private boolean matchesSaved(Device device) {
        JSONObject known = saved;
        if (known == null) return false;
        // Numer seryjny jest dostępny dopiero po zgodzie na USB.
        String serial = known.optString("serial");
        return known.optInt("vid") == device.vid && known.optInt("pid") == device.pid
                && known.optString("product").equals(device.product)
                && (serial.isEmpty() || device.serial.isEmpty() || serial.equals(device.serial));
    }
}
