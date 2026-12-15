package pl.srgmobile.classic;

import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbDeviceConnection;
import android.hardware.usb.UsbManager;
import android.os.Build;
import android.os.SystemClock;
import android.webkit.JavascriptInterface;
import com.hoho.android.usbserial.driver.UsbSerialDriver;
import com.hoho.android.usbserial.driver.UsbSerialPort;
import com.hoho.android.usbserial.driver.UsbSerialProber;
import com.hoho.android.usbserial.util.SerialInputOutputManager;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Port USB modułu SRG STOP (ESP32 + CP2102, 115200 8N1). Wyłącznie odczyt: nic nie wysyła i nie rusza DTR/RTS.
 * Działa poza WebView, więc odbiera też przy wygaszonym ekranie. Decyzje podejmuje StopLinkCore.
 */
final class StopUsbLink implements StopLinkCore.Usb {
    interface Screen { void show(String json); }

    private static final long TICK_MS = 300;
    private static StopUsbLink instance;

    static synchronized StopUsbLink get(Context context) {
        if (instance == null) instance = new StopUsbLink(context.getApplicationContext());
        return instance;
    }

    private final Context context;
    private final UsbManager manager;
    private final SharedPreferences prefs;
    private final String permissionAction;
    private final ScheduledExecutorService queue = Executors.newSingleThreadScheduledExecutor(task -> {
        Thread thread = new Thread(task, "SRG-STOP-USB"); thread.setDaemon(true); return thread;
    });
    final StopLinkCore core;
    private volatile Screen screen;

    // Tylko wątek queue.
    private UsbSerialPort port;
    private UsbDeviceConnection connection;
    private SerialInputOutputManager io;
    private int ownedId = -1, generation;
    private String shown = "";

    private StopUsbLink(Context context) {
        this.context = context;
        manager = (UsbManager) context.getSystemService(Context.USB_SERVICE);
        prefs = context.getSharedPreferences("stop-usb", Context.MODE_PRIVATE);
        JSONObject saved = null;
        try { String text = prefs.getString("device", null); if (text != null) saved = new JSONObject(text); }
        catch (JSONException ignored) { }
        core = new StopLinkCore(this, SystemClock::elapsedRealtime, System::currentTimeMillis, saved, prefs.getBoolean("auto", true));
        permissionAction = context.getPackageName() + ".STOP_USB_PERMISSION";
        IntentFilter filter = new IntentFilter(permissionAction);
        filter.addAction(UsbManager.ACTION_USB_DEVICE_ATTACHED);
        filter.addAction(UsbManager.ACTION_USB_DEVICE_DETACHED);
        if (Build.VERSION.SDK_INT >= 33) context.registerReceiver(receiver, filter, Context.RECEIVER_NOT_EXPORTED);
        else context.registerReceiver(receiver, filter);
        queue.scheduleWithFixedDelay(() -> {
            try { core.tick(); }
            catch (RuntimeException e) { core.failed("Błąd USB: " + e.getClass().getSimpleName()); }
        }, 0, TICK_MS, TimeUnit.MILLISECONDS);
    }

    private final BroadcastReceiver receiver = new BroadcastReceiver() {
        @Override public void onReceive(Context c, Intent intent) {
            UsbDevice device = intent.getParcelableExtra(UsbManager.EXTRA_DEVICE);
            if (device == null) return;
            int id = device.getDeviceId();
            if (permissionAction.equals(intent.getAction())) {
                boolean granted = intent.getBooleanExtra(UsbManager.EXTRA_PERMISSION_GRANTED, false);
                queue.execute(() -> core.permission(id, granted));
            } else if (UsbManager.ACTION_USB_DEVICE_DETACHED.equals(intent.getAction())) queue.execute(() -> core.detached(id));
            else queue.execute(core::attached);
        }
    };

    // ---- Pytania z R&G, LCD i ekranu ----

    boolean isModule(int deviceId) { return core.isModule(deviceId); }
    boolean mayBeModule(UsbDevice device) { return core.mayBeModule(describe(device)); }
    void openedElsewhere(int deviceId) { core.openedElsewhere(deviceId); }
    StopModuleState state() { return core.state; }
    boolean receiving() { return core.state.fresh(SystemClock.elapsedRealtime()); }

    JSONObject passengerState() throws JSONException {
        long now = SystemClock.elapsedRealtime();
        return new JSONObject().put("fresh", core.state.fresh(now)).put("requested", core.state.requested(now));
    }

    String snapshot() {
        try { return core.snapshot().toString(); } catch (JSONException e) { return "{}"; }
    }

    void attach(Screen target) { screen = target; queue.execute(() -> { shown = ""; changed(); }); }
    void detach(Screen target) { if (screen == target) screen = null; }
    void resumed(boolean value) { queue.execute(() -> core.resumed(value)); }

    public final class Bridge {
        @JavascriptInterface public String state() { return snapshot(); }
        @JavascriptInterface public String devices() {
            JSONArray out = new JSONArray();
            try {
                for (StopLinkCore.Device device : StopUsbLink.this.devices())
                    out.put(new JSONObject().put("id", device.id).put("name", device.name));
            } catch (JSONException ignored) { }
            return out.toString();
        }
        @JavascriptInterface public void connect(int id) {
            queue.execute(() -> { if (UsbOwners.usedByOther(id, StopUsbLink.this)) core.busy(); else core.assign(id); });
        }
        /** Próba tablic LED bez modułu. Nie zmienia danych z ESP32. */
        @JavascriptInterface public void testLed() {
            queue.execute(() -> { core.state.pressed(SystemClock.elapsedRealtime()); changed(); });
        }
        @JavascriptInterface public void disconnect() { queue.execute(core::disconnect); }
        @JavascriptInterface public void forget() { queue.execute(core::forget); }
    }

    // ---- StopLinkCore.Usb ----

    /** Bez adapterów otwartych przez R&G lub IBIS. */
    @Override public List<StopLinkCore.Device> devices() {
        List<StopLinkCore.Device> out = new ArrayList<>();
        for (UsbSerialDriver driver : UsbSerialProber.getDefaultProber().findAllDrivers(manager))
            if (!UsbOwners.usedByOther(driver.getDevice().getDeviceId(), this)) out.add(describe(driver.getDevice()));
        return out;
    }

    private static StopLinkCore.Device describe(UsbDevice device) {
        String serial;
        try { serial = device.getSerialNumber(); } catch (SecurityException e) { serial = null; }
        String product = device.getProductName();
        String name = (product == null ? "Adapter USB" : product)
                + String.format(Locale.ROOT, " · %04X:%04X", device.getVendorId(), device.getProductId())
                + (serial == null || serial.isEmpty() ? "" : " · nr " + serial) + " · " + device.getDeviceName();
        return new StopLinkCore.Device(device.getDeviceId(), device.getVendorId(), device.getProductId(), product, serial, name);
    }

    private UsbSerialDriver driver(int id) {
        for (UsbSerialDriver driver : UsbSerialProber.getDefaultProber().findAllDrivers(manager))
            if (driver.getDevice().getDeviceId() == id) return driver;
        return null;
    }

    @Override public boolean allowed(int id) {
        UsbSerialDriver driver = driver(id);
        return driver != null && manager.hasPermission(driver.getDevice());
    }

    @Override public void ask(int id) {
        UsbSerialDriver driver = driver(id);
        if (driver == null) return;
        PendingIntent reply = PendingIntent.getBroadcast(context, 0, new Intent(permissionAction).setPackage(context.getPackageName()),
                PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0));
        manager.requestPermission(driver.getDevice(), reply);
    }

    @Override public void open(int id) throws Exception {
        UsbSerialDriver driver = driver(id);
        if (driver == null) throw new IOException("urządzenie zniknęło");
        if (!UsbOwners.claim(id, this)) throw new IOException("port jest używany przez tablice R&G lub IBIS");
        ownedId = id;
        int current = ++generation;
        connection = manager.openDevice(driver.getDevice());
        if (connection == null) throw new IOException("Android nie otworzył urządzenia");
        port = driver.getPorts().get(0);
        // Sterownik CP210x otwiera port z nieaktywnymi DTR i RTS. Nie wolno ich dalej zmieniać: resetują ESP32.
        port.open(connection);
        port.setParameters(115200, 8, UsbSerialPort.STOPBITS_1, UsbSerialPort.PARITY_NONE);
        io = new SerialInputOutputManager(port, new SerialInputOutputManager.Listener() {
            @Override public void onNewData(byte[] data) {
                long at = SystemClock.elapsedRealtime(), wall = System.currentTimeMillis();
                queue.execute(() -> { if (generation == current) core.received(data, at, wall); });
            }
            @Override public void onRunError(Exception e) {
                queue.execute(() -> { if (generation == current) core.failed("Utracono połączenie USB."); });
            }
        });
        io.start();
    }

    @Override public void close() {
        generation++;
        if (io != null) { io.setListener(null); io.stop(); io = null; }
        if (port != null) { try { port.close(); } catch (Exception ignored) { } port = null; }
        if (connection != null) { connection.close(); connection = null; }
        if (ownedId != -1) { UsbOwners.release(ownedId, this); ownedId = -1; }
    }

    @Override public void save(JSONObject device, boolean auto) {
        prefs.edit().putString("device", device == null ? null : device.toString()).putBoolean("auto", auto).apply();
    }

    @Override public void service(boolean on) { StopUsbService.run(context, on); }

    @Override public void changed() {
        Screen target = screen;
        if (target == null) return;
        String current = core.signature();
        if (current.equals(shown)) return;
        shown = current;
        target.show(snapshot());
    }
}