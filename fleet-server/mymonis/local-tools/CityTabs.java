package pl.matixi.mymonis;
import android.app.Activity;
/** Compatibility shim: all lines share the original native list and map selector. */
public final class CityTabs {
 public static String where(String sql) { return sql; }
 public static void filter(Activity activity) {}
 public static void mount(Activity activity) {}
}
