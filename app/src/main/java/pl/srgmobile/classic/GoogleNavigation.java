package pl.srgmobile.classic;

/** Adresy Google Maps dla listy punktów "lat,lon|lat,lon". Ostatni adres działa też w przeglądarce. */
final class GoogleNavigation {
    private GoogleNavigation() {}

    static String[] uris(String points) {
        if (points == null || !points.matches("-?\\d{1,2}(\\.\\d+)?,-?\\d{1,3}(\\.\\d+)?(\\|-?\\d{1,2}(\\.\\d+)?,-?\\d{1,3}(\\.\\d+)?){0,9}"))
            return new String[0];
        int last = points.lastIndexOf('|');
        String web = "https://www.google.com/maps/dir/?api=1&travelmode=driving&dir_action=navigate&destination="
                + points.substring(last + 1).replace(",", "%2C");
        if (last < 0) return new String[]{"google.navigation:mode=d&q=" + points, web};
        return new String[]{web + "&waypoints=" + points.substring(0, last).replace(",", "%2C").replace("|", "%7C")};
    }
}
