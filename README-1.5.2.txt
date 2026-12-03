SRGMobile 1.5.2

- Natywna kontrola GPS co minutę, niezależna od timerów WebView. Odnawia odbiór i próbuje pobrać świeży odczyt, jeśli poprzedni jest nieaktualny. Wymaga włączonego GPS, uprawnienia dokładnej lokalizacji, udostępniania i zarezerwowanego numeru. Wyłączenie GPS/panic/udostępniania anuluje dodatkowy odczyt. Brak sygnału nie oznacza nowej pozycji.
- Regularne wysyłanie stanu nadal co 5 sekund podczas kursu i co 15 sekund bez kursu. Świeży natywny GPS może być wysłany bez kursu i bez aktualnego snapshotu WebView. Stary GPS zachowuje rzeczywisty wiek.
- Poprawiony zapis zgody na połączenie z zatwierdzonym serwerem HTTP matixi.pl:8790 / 81.162.211.211:8790 także poza edycją TestGPS.
- Opcjonalny natywny tryb sterownika: pełny ekran, przypięcie aplikacji, własna reguła Nie przeszkadzać tylko na pierwszym planie. Powrót na pulpit zwalnia tę regułę, nie zmienia ręcznego DND użytkownika. Multimedia i alarmy są dozwolone. Android wymaga osobnej zgody; wyjątki systemowe mogą pozostać widoczne. Wyciszanie od Androida 10, pełny ekran od minimalnego Androida 8.
- Natywny odczyt baterii: ikonka, procent i ładowanie przy zegarze, bez usług Google; brak baterii ukrywa wskaźnik.
- Osobny natywny launcher SRG Pulpit w katalogu launcher/: tapeta, ikony SRG/aplikacji/ustawień, profile, konfiguracja uprawnień, natywny aktualizator z zachowaniem edycji i kontrolą podpisu.

Testy: JUnit harmonogramu i świeżości telemetrycznej, regresje automatycznych przystanków/cache, rozdzielenia Public i kompilacja; wcześniejsze testy emulatora dla DND, baterii i launchera. Prawdziwy odbiornik satelitarny na odłączonym tablecie nie był testowany. Aktualizacja zaczyna działać na danym sterowniku dopiero po instalacji.

Format TXT zamiast .011 jest osobnym, odłożonym zadaniem dla 1.5.10. Nie jest częścią tego wydania. Lokalne edytory i surowe ślady GPS nie zostały dodane do repozytorium.

Po odzyskaniu internetu sterownik od razu ponawia wysyłanie najnowszego stanu kursu i świeżego GPS. Bez świeżej pozycji wysyła stan kursu i prosi o nowy pomiar; starych współrzędnych nie oznacza jako aktualne. Zwykłe ponawianie co 5/15 sekund pozostaje aktywne także przy awarii samego serwera.
Migracja numeru: Ustawienia → Serwer / GPS → Migracja numeru taborowego.
Na starym urządzeniu pokaż QR; na nowym, bez rezerwacji i z włączonym połączeniem z tym samym serwerem, zeskanuj go i potwierdź.
QR wygasa po 24 godzinach; wygenerowanie kolejnego unieważnia poprzedni. Otwarty ekran QR odświeża go po wygaśnięciu.
Serwer przenosi numer i nazwę profilu atomowo. Stare urządzenie traci uprawnienia, a po następnym żądaniu wyłącza udostępnianie. Nie przenosimy starego GPS ani aktywnego kursu.
Migracja wymaga internetu podczas generowania i odebrania kodu. Stary telefon może być offline podczas skanowania.
Odchyłka sterownika: brakujące godziny między potwierdzonymi punktami są szacowane proporcjonalnie do zapisanych czasów przejazdu po drogach OSRM/OSM. Odchyłka korzysta z tego samego oszacowania. Godziny źródłowe pozostają bez zmian, a brak danych drogowych pozostaje nieznany. Pamięć czasów przejazdu jest dołączona do aplikacji i działa offline; nie zawiera bieżących korków.
Aktualizacje starszego TestGPS 1.4.98: nie wolno podmieniać podpisu ani usuwać danych. Pakiet SRGMobile-TestGPS-1.5.2-legacy.apk zachowuje jego podpis. Nowszy aktualizator najpierw sprawdza srg-controller-updates.js i dobiera ten sam pakiet, certyfikat, wymagany Android i wyższy versionCode. Weryfikacja rzeczywistego podpisu pobranego APK pozostaje obowiązkowa. Katalog buduje tools/build_controller_update_catalog.py po dodaniu APK do folderu downloads.
