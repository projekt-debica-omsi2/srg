SRGMobile 1.5.3 — wysyłanie wybranego kursu

Stan kursu trafia do części natywnej od razu po wyborze kursu, zapisie sesji i zakończeniu kursu. Nie trzeba czekać na interwał strony.
Natywny zegar dodatkowo pobiera stan kursu z WebView co 5 sekund, również przy ograniczonych zegarach strony w tle.
Brak godziny pojedynczego przystanku nie zatrzymuje wysyłania całego kursu i trasy.

Testy sprawdzają wybór kursu, zmianę kursu bez działania interwałów, brak godziny przystanku i rzeczywiste zakończenie kursu. Na fizycznym 777 nie wykonano testu — urządzenie jest poza dostępem lokalnym.
Pakiet legacy TestGPS zachowuje podpis wersji 1.4.98 oraz 1.5.2-legacy. Nie usuwać aplikacji przy aktualizacji.
