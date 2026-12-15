package pl.srgmobile.classic;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.WebView;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;
import org.json.JSONObject;

/**
 * Przepływ dekoder -> ekran kierowcy -> serwer LCD na urządzeniu, bez fizycznego ESP32.
 * Ramki trafiają do dekodera zamiast z portu USB; samego USB ten test nie sprawdza.
 * adb shell am instrument -w pl.srgmobile.testgps.test/pl.srgmobile.classic.StopModuleProbe
 */
public final class StopModuleProbe extends Instrumentation {
    private WebView web;
    private StopUsbLink link;
    private long number;
    private final StringBuilder report = new StringBuilder();

    @Override public void onCreate(Bundle arguments) { super.onCreate(arguments); start(); }

    @Override public void onStart() {
        Bundle result = new Bundle();
        int code = Activity.RESULT_OK;
        try { run(); } catch (Throwable e) { code = Activity.RESULT_CANCELED; report.append("FAIL ").append(e).append('\n'); }
        result.putString(REPORT_KEY_STREAMRESULT, "\n" + report);
        finish(code, result);
    }

    private void run() throws Exception {
        Context context = getTargetContext();
        context.getSharedPreferences("stop-usb", Context.MODE_PRIVATE).edit().clear().commit();
        link = StopUsbLink.get(context);
        Activity activity = startActivitySync(new Intent(context, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        web = find(activity.getWindow().getDecorView());
        waitFor("strona", "typeof window.stopUsbState==='function'&&!!document.getElementById('courseStopRequest')", 60000);
        js("document.querySelectorAll('.view').forEach(v=>v.classList.toggle('active',v.id==='course'))");

        check("bez modułu brak ostrzeżeń", badge().equals("hidden"));
        link.core.state.opened();
        send(0, 0, 0); settle();
        check("żądanie 0 nie pokazuje STOP", badge().equals("hidden"));
        send(1, 0, 1); settle();
        check("żądanie 1 pokazuje STOP", badge().equals("STOP"));
        check("naciśnięcie uruchamia duży STOP na LED", link.state().justPressed(SystemClock.elapsedRealtime()));
        byte[] led = IpixelPanel.draw(new JSONObject().put("ledKind", "stop").put("ledText", "STOP"), 0);
        try (FileOutputStream out = new FileOutputStream(new File(context.getExternalFilesDir(null), "stop-led.png"))) { out.write(led, 15, led.length - 15); }
        check("LCD dostaje żądanie", lcd().getBoolean("requested"));
        screenshot("stop-kierowca.png");
        send(0, 0, 1); settle();
        check("puszczenie przycisku nie kasuje STOP", badge().equals("STOP"));
        send(0, 1, 0); settle();
        check("otwarcie drzwi kasuje STOP", badge().equals("hidden") && !lcd().getBoolean("requested"));

        java.lang.reflect.Field saved = StopLinkCore.class.getDeclaredField("saved");
        saved.setAccessible(true);
        saved.set(link.core, new JSONObject("{\"vid\":4292,\"pid\":60000,\"product\":\"TEST\",\"serial\":\"TEST\"}"));
        send(1, 0, 1); settle();
        check("skonfigurowany moduł pokazuje STOP", badge().equals("STOP"));
        SystemClock.sleep(2500);
        check("utrata danych nie zostawia STOP", badge().equals("STOP: BRAK DANYCH"));
        check("LCD bez nieaktualnego STOP", !lcd().getBoolean("fresh") && !lcd().getBoolean("requested"));
        screenshot("stop-brak-danych.png");
        js("document.querySelectorAll('.view').forEach(v=>v.classList.toggle('active',v.id==='stopInputs'))");
        for (int i = 0; i < 5; i++) { send(1, 0, 1); SystemClock.sleep(200); }
        settle();
        check("diagnostyka pokazuje numer ramki", js("document.getElementById('stopDiagNumber').textContent").equals("\"" + (number - 1) + "\""));
        check("historia nie jest pusta", !js("document.querySelectorAll('#stopDiagHistory time').length").equals("0"));
        screenshot("stop-diagnostyka.png");
        saved.set(link.core, null);
        link.core.state.closed();
        context.getSharedPreferences("stop-usb", Context.MODE_PRIVATE).edit().clear().commit();
    }

    private void send(int lamp, int door, int requested) {
        String body = "SRGSTOP,1," + number++ + "," + lamp + "," + door + "," + requested;
        byte[] line = (body + String.format("*%02X\n", StopFrames.crc8(body))).getBytes(StandardCharsets.US_ASCII);
        link.core.state.receive(line, SystemClock.elapsedRealtime(), System.currentTimeMillis());
    }
    private void settle() { SystemClock.sleep(700); }
    private void check(String name, boolean ok) {
        report.append(ok ? "PASS " : "FAIL ").append(name).append('\n');
        if (!ok) throw new AssertionError(name + " · " + badge() + " · " + link.snapshot());
    }
    private String badge() {
        return js("(()=>{const b=document.getElementById('courseStopRequest');return b.hidden?'hidden':b.textContent})()").replace("\"", "");
    }
    private JSONObject lcd() throws Exception {
        try (InputStream in = new URL("http://127.0.0.1:47283/api/state").openStream()) {
            ByteArrayOutputStream out = new ByteArrayOutputStream(); byte[] buffer = new byte[4096]; int n;
            while ((n = in.read(buffer)) != -1) out.write(buffer, 0, n);
            return new JSONObject(out.toString("UTF-8")).getJSONObject("stopRequest");
        }
    }
    private String js(String script) {
        AtomicReference<String> value = new AtomicReference<>("");
        CountDownLatch done = new CountDownLatch(1);
        runOnMainSync(() -> web.evaluateJavascript(script, result -> { value.set(result); done.countDown(); }));
        try { done.await(10, TimeUnit.SECONDS); } catch (InterruptedException ignored) { }
        return value.get();
    }
    private void waitFor(String name, String script, long limit) {
        long end = SystemClock.elapsedRealtime() + limit;
        while (!js(script).equals("true")) {
            if (SystemClock.elapsedRealtime() > end) throw new AssertionError("Brak: " + name);
            SystemClock.sleep(300);
        }
    }
    private void screenshot(String name) throws Exception {
        Bitmap image = getUiAutomation().takeScreenshot();
        if (image == null) { report.append("SKIP zrzut ").append(name).append('\n'); return; }
        try (FileOutputStream out = new FileOutputStream(new File(getTargetContext().getExternalFilesDir(null), name))) {
            image.compress(Bitmap.CompressFormat.PNG, 100, out);
        }
    }
    private static WebView find(View view) {
        if (view instanceof WebView) return (WebView) view;
        if (view instanceof ViewGroup) for (int i = 0; i < ((ViewGroup) view).getChildCount(); i++) {
            WebView found = find(((ViewGroup) view).getChildAt(i));
            if (found != null) return found;
        }
        return null;
    }
}
