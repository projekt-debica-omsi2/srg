package pl.srgmobile.classic;

import static org.junit.Assert.*;
import org.junit.Test;

public class GoogleNavigationTest {
    @Test public void singleStopStartsTurnByTurn() {
        String[] uris = GoogleNavigation.uris("50.05,21.41");
        assertEquals("google.navigation:mode=d&q=50.05,21.41", uris[0]);
        assertTrue(uris[1].endsWith("destination=50.05%2C21.41"));
    }

    @Test public void courseKeepsOrderWithLastStopAsDestination() {
        String[] uris = GoogleNavigation.uris("50.1,21.1|50.2,21.2|50.3,21.3");
        assertEquals(1, uris.length);
        assertTrue(uris[0].contains("destination=50.3%2C21.3&waypoints=50.1%2C21.1%7C50.2%2C21.2"));
    }

    @Test public void rejectsAnythingThatIsNotCoordinates() {
        assertEquals(0, GoogleNavigation.uris(null).length);
        assertEquals(0, GoogleNavigation.uris("").length);
        assertEquals(0, GoogleNavigation.uris("50.1,21.1&q=x").length);
        assertEquals(0, GoogleNavigation.uris("1,1|1,1|1,1|1,1|1,1|1,1|1,1|1,1|1,1|1,1|1,1").length);
    }
}
