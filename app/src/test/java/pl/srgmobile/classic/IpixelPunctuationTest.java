package pl.srgmobile.classic;
import java.lang.reflect.Field;
import java.util.Map;
import org.junit.Test;
import static org.junit.Assert.*;
public class IpixelPunctuationTest {
 @Test public void calendarAndStopPunctuationHasRealGlyphs() throws Exception {
  Field field=IpixelFont.class.getDeclaredField("GLYPHS");field.setAccessible(true);
  Map<?,?> glyphs=(Map<?,?>)field.get(null);
  for(char ch:new char[]{',','(',')'}){
   assertTrue(glyphs.containsKey(ch));String[] rows=(String[])glyphs.get(ch);
   assertEquals(7,rows.length);for(String row:rows)assertEquals(5,row.length());
   assertFalse(java.util.Arrays.equals(rows,(String[])glyphs.get('?')));
  }
 }
}
