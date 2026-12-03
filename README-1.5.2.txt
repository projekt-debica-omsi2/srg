SRGMobile 1.5.2

- Natywna kontrola GPS co minutę, niezależna od timerów WebView. Odnawia odbiór i próbuje pobrać świeży odczyt, jeśli poprzedni jest nieaktualny. Wymaga włączonego GPS, uprawnienia dokładnej lokalizacji, udostępniania i zarezerwowanego numeru. Wyłączenie GPS/panic/udostępniania anuluje dodatkowy odczyt. Brak sygnału nie oznacza nowej pozycji.
- Regularne wysyłanie stanu nadal co 5 sekund podczas kursu i co 15 sekund bez kursu. Świeży natywny GPS może być wysłany bez kursu i bez aktualnego snapshotu WebView. Stary GPS zachowuje rzeczywisty wiek.
- Poprawiony zapis zgody na połączenie z zatwierdzonym serwerem HTTP matixi.pl:8790 / 81.162.211.211:8790 także poza edycją TestGPS.
- Opcjonalny natywny tryb sterownika: pełny ekran, przypięcie aplikacji, własna reguła Nie przeszkadzać tylko na pierwszym planie. Powrót na pulpit zwalnia tę regułę, nie zmienia ręcznego DND użytkownika. Multimedia i alarmy są dozwolone. Android wymaga osobnej zgody; wyjątki systemowe mogą pozostać widoczne. Wyciszanie od Androida 10, pełny ekran od minimalnego Androida 8.
- Natywny odczyt baterii: ikonka, procent i ładowanie przy zegarze, bez usług Google; brak baterii ukrywa wskaźnik.
- Osobny natywny launcher SRG Pulpit w katalogu launcher/: tapeta, ikony SRG/aplikacji/ustawień, profile, konfiguracja uprawnień, natywny aktualizator z zachowaniem edycji i kontrolą podpisu.

Testy: JUnit harmonogramu i świeżości telemetrycznej, regresje automatycznych przystanków/cache, rozdzielenia Public i kompilacja; wcześniejsze testy emulatora dla DND, baterii i launchera. Prawdziwy odbiornik satelitarny na odłączonym tablecie nie był testowany. Aktualizacja zaczyna działać na danym sterowniku dopiero po instalacji.

Format TXT zamiast .011 jest osobnym, odłożonym zadaniem dla 1.5.10. Nie jest częścią tego wydania. Lokalne edytory i surowe ślady GPS nie zostały dodane do repozytorium.
