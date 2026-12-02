package pl.srgmobile.classic;
import org.junit.Test;
import static org.junit.Assert.*;
import java.time.*;
public class DisplayCalendarTest {
 private long at(String date){return LocalDate.parse(date).atTime(12,0).atZone(ZoneId.of("Europe/Warsaw")).toInstant().toEpochMilli();}
 @Test public void countsLeapAndNormalYear(){assertEquals("336 dzień roku, do końca roku pozostało 29 dni",DisplayCalendar.year(at("2026-12-02")));assertEquals("366 dzień roku, do końca roku pozostało 0 dni",DisplayCalendar.year(at("2028-12-31")));}
 @Test public void everyDateHasTwoNames(){for(LocalDate d=LocalDate.of(2028,1,1);d.getYear()==2028;d=d.plusDays(1))assertEquals(d.toString(),2,DisplayCalendar.names(at(d.toString())).length);}
}
