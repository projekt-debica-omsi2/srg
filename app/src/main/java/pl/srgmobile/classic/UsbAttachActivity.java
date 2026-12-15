package pl.srgmobile.classic;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;

/**
 * Niewidoczny odbiorca podłączenia CP210x. Wybranie w oknie Androida „zawsze” daje trwałą zgodę na USB,
 * więc pytanie nie wraca po każdym podłączeniu ani restarcie tabletu.
 */
public final class UsbAttachActivity extends Activity {
    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        StopUsbLink.get(this);
        if (!MainActivity.alive()) {
            Intent open = getPackageManager().getLaunchIntentForPackage(getPackageName());
            if (open != null) startActivity(open);
        }
        finish();
    }
}
