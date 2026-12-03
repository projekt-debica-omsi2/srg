package pl.srgmobile.classic;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import com.google.zxing.BarcodeFormat;
import com.google.zxing.integration.android.IntentIntegrator;
import com.google.zxing.integration.android.IntentResult;
import com.journeyapps.barcodescanner.BarcodeEncoder;
import org.json.JSONObject;

/** Local QR display/scanner; only the configured fleet server can redeem a token. */
final class FleetMigration {
    private static final int REQUEST = 49121;
    private final Activity activity;
    private final FleetBridge fleet;
    FleetMigration(Activity activity, FleetBridge fleet) { this.activity=activity; this.fleet=fleet; }
    void scan() {
        new IntentIntegrator(activity).setRequestCode(REQUEST)
            .setDesiredBarcodeFormats(IntentIntegrator.QR_CODE)
            .setPrompt("Zeskanuj kod migracji ze starego telefonu")
            .setBeepEnabled(false).setOrientationLocked(false).initiateScan();
    }
    void show(JSONObject response) {
        try {
            String code=new JSONObject().put("type","srg-fleet-migration-v1")
                .put("server",fleet.migrationServer()).put("number",response.getString("number"))
                .put("token",response.getString("migrationToken"))
                .put("expiresAt",response.getLong("expiresAt")).toString();
            LinearLayout box=new LinearLayout(activity);box.setOrientation(LinearLayout.VERTICAL);
            int width=Math.min(activity.getResources().getDisplayMetrics().widthPixels-64,600);
            ImageView image=new ImageView(activity);
            image.setImageBitmap(new BarcodeEncoder().encodeBitmap(code,BarcodeFormat.QR_CODE,600,600));
            image.setAdjustViewBounds(true);box.addView(image,new LinearLayout.LayoutParams(width,width));
            TextView label=new TextView(activity);label.setText("Numer "+response.getString("number")+
                "\nKod jednorazowy. Ważny do: "+android.text.format.DateFormat.format("dd.MM.yyyy HH:mm",response.getLong("expiresAt"))+
                "\nNowy kod unieważnia poprzedni. Po migracji stary telefon utraci ten numer.");box.addView(label);
            AlertDialog dialog=new AlertDialog.Builder(activity).setTitle("Migracja numeru taborowego")
                .setView(box).setPositiveButton("Zamknij",null).create();
            dialog.show();
            // An open dialog never keeps showing an expired code.
            Runnable rotate=()->{if(dialog.isShowing()){dialog.dismiss();fleet.migrationCreate();}};
            image.postDelayed(rotate,Math.max(1000,response.getLong("expiresAt")-System.currentTimeMillis()));
            dialog.setOnDismissListener(d->image.removeCallbacks(rotate));
        } catch(Exception e) { message("Nie udało się utworzyć kodu QR"); }
    }
    boolean onResult(int requestCode,int resultCode,Intent data) {
        if(requestCode!=REQUEST)return false;
        IntentResult result=IntentIntegrator.parseActivityResult(resultCode,data);
        if(result==null||result.getContents()==null)return true;
        try {
            String contents=result.getContents();if(contents.length()>2048)throw new IllegalArgumentException();
            JSONObject qr=new JSONObject(contents);
            if(!"srg-fleet-migration-v1".equals(qr.optString("type"))||
                !fleet.migrationServer().equals(qr.optString("server"))) {
                message("Kod pochodzi z innego serwera lub nie jest kodem migracji SRG");return true;
            }
            if(qr.getLong("expiresAt")<=System.currentTimeMillis()){message("Kod wygasł. Wygeneruj nowy na starym telefonie.");return true;}
            String token=qr.getString("token");if(!token.matches("[A-Za-z0-9_-]{32,128}"))throw new IllegalArgumentException();
            new AlertDialog.Builder(activity).setTitle("Przenieść numer "+qr.optString("number")+"?")
                .setMessage("Stary telefon utraci ten numer. Przeniesiesz rezerwację i nazwę profilu; kurs wybierzesz na nowym urządzeniu.")
                .setNegativeButton("Anuluj",null).setPositiveButton("Przenieś",(d,w)->fleet.claimMigration(token)).show();
        } catch(Exception e) { message("Nieprawidłowy kod migracji"); }
        return true;
    }
    private void message(String text){new AlertDialog.Builder(activity).setMessage(text).setPositiveButton("OK",null).show();}
}
