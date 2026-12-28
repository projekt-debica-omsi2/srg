# MyBus dla Dębicy i Rzeszowa

Aplikacje łączą się z dotychczasowym portem TCP 8790 na komputerze 192.168.0.138. Serwer pośredniczy w dozwolonych metodach XML dla pasażerów. Katalog pobrań, aktywne rozkłady, flota i panel administratora pozostają na tym komputerze.

Na 192.168.0.132 zadanie SRG-MyBus-Passenger uruchamia passenger_node.py po starcie Windows na koncie usługi lokalnej. Port TCP 8795 jest dostępny w sieci lokalnej tylko dla .138. Nie wymaga reguły przekierowania w routerze. Węzeł pobiera profile przez POBIERZ_PROFIL.bat i sprawdza manifest, podpis HMAC oraz zawartość plików przed przełączeniem. Klucz oraz środowisko wdrożeniowe pozostają poza repozytorium.

Plik passenger-forward.enabled w katalogu mymonis serwera floty włącza przekazywanie zapytań. Po jego przemianowaniu żądania obsługuje lokalna kopia. Niedostępność węzła uruchamia tymczasową obsługę lokalną. Nagłówek X-MyBus-Node o wartości passenger potwierdza odpowiedź węzła. Samo HTTP 200 na /healthz potwierdza dostępność procesu.

## Sprawdzenie

Uruchom w katalogu mymonis skrypt `SPRAWDZ_REGION.bat --only-map --stops --host http://matixi.pl:8790`. Przystanki testowe odpowiadają identyfikatorom z grudnia 2026. Po zmianie katalogu zweryfikuj ich numery. Testy offline uruchamia `python -B -m unittest discover -s tests`.

Domyślny odstęp między publikacjami dużych baz wynosi 7 dni (profileIntervalDays). Odświeżanie GPS przebiega oddzielnie. Po starcie część pojazdów może pojawić się przy następnym odświeżeniu. Bieżące pozycje i prognozy pochodzą z dostępnych zgłoszeń. Dla kolei wyliczenie położenia z czasów PLK jest oznaczone jako szacunkowe. TripUpdates FlixBus dostarczają prognozy dla dopasowanych kursów.

## Android 22

Profil 10005 „Dębica i Rzeszów · szybki start” ma osobną bazę dołączoną do APK. Serwerowe identyfikatory są zachowane, dlatego mapa i przystanki mogą używać tego samego adresu /wszystko/ co pełny profil 10004. Początkowa baza jest migawką z dnia budowania. Pełny rozkład do pobrania jest dostępny w profilu „Wszystko”.

`python mobile_seed.py KATALOG_MYMONIS region.gz` buduje zasób z aktywnego profilu przy użyciu Pythona 3.13. Wersja 22 zawiera lokalne i dalekobieżne linie autobusowe oraz kursy kolejowe przejeżdżające przez Dębicę lub Rzeszów. W kodzie aplikacji FastStart.prepare działa w zadaniu w tle przed sprawdzaniem połączenia. Wybór szybkiego profilu pomija sprawdzanie i pobieranie pełnej bazy przy wznowieniu aktywności.
