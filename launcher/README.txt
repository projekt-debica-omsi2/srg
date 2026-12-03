SRG Pulpit — osobna natywna aplikacja Android (pl.matixi.srgpulpit), wersja 0.4.0.

Funkcje: ekran główny HOME (wybierany przez użytkownika), lokalna tapeta MONIS, ikona uruchamiająca wybraną zainstalowaną edycję SRG, osobny ekran ustawień, lista aplikacji i multimedia, zegar/bateria, pełny ekran. Nie wymusza pełnego ekranu w cudzych aplikacjach.

Profile Sterownik/Multimedia/Android. Wyciszanie w profilu Sterownik jest opcjonalne i wymaga zgody Androida 10+. Reguła pozostaje aktywna po uruchomieniu innej aplikacji i kończy się po zmianie profilu, niezależnie od własnego trybu sterownika wewnątrz SRGMobile. Alarmy/media oraz systemowe wyjątki DND pozostają dozwolone. Bez administratora urządzenia, Accessibility i roota.

Aktualizator w Ustawienia → Aktualizacje aplikacji. Łączy się z serwerem wyłącznie po kliknięciu Sprawdź/Pobierz. Katalog aktualizacji jest treścią JSON dostarczaną jako srg-apps-updates.js (ograniczenie rozszerzeń istniejącego hostingu); aplikacja parsuje JSON, nie wykonuje skryptu. Sprawdza SHA256, rzeczywistą tożsamość/pakiet, numer instalacyjny, minimalny Android i podpis zgodny z zainstalowaną aplikacją. Instaluje tylko aktualizacje już obecnych edycji; bez odinstalowania, zmiany edycji i downgrade. Android wymaga zatwierdzenia każdej instalacji. Własny pulpit instalowany ostatni. Anulowanie zatrzymuje kolejkę i pozwala wznowić.

Kompilacja: JDK17, Android SDK35, Gradle8.9+; z katalogu repo: gradle -p launcher :app:assembleDebug.
Podpisy: dotychczasowe prywatne wydania launchera były podpisane tym samym lokalnym kluczem. Aktualizacje muszą zachować podpis. CI sprawdza kompilację i nie publikuje APK podpisanego losowym kluczem debug. Nie umieszczać keystore ani haseł w repozytorium.

Po zatwierdzonym opublikowaniu nowego APK uruchomić build-update-catalog.py. SRG_DOWNLOADS wskazuje katalog publicznych plików, ANDROID_HOME/SRG_AAPT określają SDK/aapt. Skrypt wybiera najwyższe versionCode osobno dla każdego znanego pakietu, pomija rollback/previous i zapisuje katalog atomowo. Nie dodaje linków na stronie.

Testy natywnego UI: test-emulator.py, wyłącznie emulator-5554, wymagany zainstalowany launcher i SRG. ADB/ANDROID_HOME można podać przez środowisko. Test nie zmienia domyślnej aplikacji HOME. Fizyczny tablet musi zostać sprawdzony osobno.
