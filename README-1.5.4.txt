SRGMobile 1.5.4

Wysyłanie stanu kursu działa przy wygaszonym ekranie. Android nie zatrzymuje WebView w onPause ani nie zamyka sterownika po naciśnięciu Wstecz, gdy aktywne jest udostępnianie. Natywny zegar pobiera stan kursu co 5 sekund; wybór kursu i zapis sesji wysyłają go od razu. Istniejąca usługa pierwszoplanowa utrzymuje częściową blokadę procesora, bez włączania wyświetlacza.

Test emulatora: ekran Asleep przez 54 sekundy, 10 pakietów do odizolowanego lokalnego odbiornika, każdy zachował S-24 / 1 i 39 przystanków. Nie wysyłano danych testowych do rzeczywistego serwera i nie zmieniano sterownika 777. Test nie obejmuje wymuszonego zatrzymania aplikacji ani ubicia procesu przez system.

LED 64x16: dodano prawdziwe glify przecinka i nawiasów. Tekst dnia roku nie pokazuje już ? zamiast przecinka; Latoszyn Obwodnica (Starzyńskiego) zachowuje nawiasy zamiast ?. Duży tekst dnia roku przesunięto o piksel, aby dolny wiersz nie był ucinany. Nie zmieniano nazwy, ID ani GPS przystanku.

TestGPS legacy zachowuje podpis wydań 1.4.98, 1.5.2-legacy i 1.5.3-legacy. Instalować jako aktualizację, bez usuwania danych.
