# SRGMobile Windows — port testowy 1.4.98-win.2

Wspólny interfejs i dane pochodzą z `app/src/main/assets`. Nie jest to emulator Androida.
Rozpakuj cały ZIP, następnie uruchom `SRGMobile.exe`. Plik EXE wymaga pozostałych plików z paczki.
F11 przełącza pełny ekran; F8 otwiera dodatkową tablicę LCD.
Ustawienia i kursy użytkownika są w `%APPDATA%/SRGMobile-Windows`.

## Przeniesione

- Wspólne kursówki, import TXT i .011, sesja kursu, przystanki, odchyłka i algorytmy AUTO GPS.
- Lokalne mapy i nagrania MP3 z oryginalnych zasobów sterownika.
- Natywny wybór plików Windows i eksport TXT.
- Lokalizacja Windows/WinRT: bez wymyślania pozycji; stara pozycja nie jest wysyłana jako aktualny GPS.
- Opcjonalna zgoda na serwer, osobna tożsamość urządzenia, rezerwacja numeru, GPS i heartbeat na istniejącej mapie floty.
- Radio internetowe, wyciszanie podczas zapowiedzi, wybór wyjścia audio Windows i głos systemowy TTS.
- Osobne okno LCD; timery pozostają aktywne po minimalizacji.
- Tablica LCD w sieci lokalnej: `http://AKTUALNE-IP-STEROWNIKA:18799`, bez dodatkowej ścieżki. Adres w ustawieniach LCD jest odświeżany co 3 sekundy, również przy DHCP. Port udostępnia wyłącznie stan i pliki LCD, bez konfiguracji sterownika.
- Start w pełnym ekranie; Pulpit w menu minimalizuje sterownik. Wskaźnik baterii jest dostępny wyłącznie w Windows i tylko po wykryciu baterii przez WMI.
- Dwa niezależne podglądy kamer z wyborem urządzeń, docelowo 640×360 i 10 kl./s (maksymalnie 15). Jednoczesna praca wymaga obsługi obu kamer przez ich sterowniki; wymaga testu fizycznego.
- Mapa Windows odświeża się co 3 sekundy; odczyt GPS pozostaje niezależny. Nie zmieniono progów dokładności ani systemowych zgód lokalizacji.

## Ograniczenia portu

To wydanie nie jest potwierdzeniem pełnej zgodności z Androidem. iPixel BLE, USB R&G/IBIS,
import reklam, eksport kompletu TTS i instalator aktualizacji wymagają osobnych adapterów Windows.
Interfejs LED podaje brak obsługi zamiast zgłaszać pozorne połączenie.
GPS zależy od sprzętu, sterowników i ustawień lokalizacji Windows; RDP może nie udostępniać odbiornika fizycznej sesji.
Radio i satelita wymagają internetu; podstawowa praca oraz lokalne nagrania nie.
Samo uruchomienie aplikacji nie włącza przesyłania lokalizacji. Zgoda jest w ustawieniach.

Wersja x86 korzysta z Electron 22.3.27, ostatniej gałęzi obsługującej Windows 8/8.1.
Jest to historyczne środowisko bez bieżących aktualizacji bezpieczeństwa. Aplikacja nie służy do przeglądania stron internetowych;
wyłączono Node.js w rendererze, izolowano mostek i zablokowano nawigację do stron zewnętrznych.
Źródło zgodności: https://www.electronjs.org/blog/windows-7-to-8-1-deprecation-notice

## Budowa

`python windows/build.py --output output/SRGMobile-Windows-x86 --cache output/windows-cache`

Skrypt weryfikuje SHA256 oficjalnego archiwum Electron i zgodność sumy z listą wydania.
Nie pakuje AppData ani sekretów urządzeń. Testy: `node --test windows/core.test.cjs`.
