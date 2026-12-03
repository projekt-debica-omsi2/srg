SRGMobile 1.5.2

- Natywna kontrola GPS co minut臋, niezale偶na od timer贸w WebView. Odnawia odbi贸r i pr贸buje pobra膰 艣wie偶y odczyt, je艣li poprzedni jest nieaktualny. Wymaga w艂膮czonego GPS, uprawnienia dok艂adnej lokalizacji, udost臋pniania i zarezerwowanego numeru. Wy艂膮czenie GPS/panic/udost臋pniania anuluje dodatkowy odczyt. Brak sygna艂u nie oznacza nowej pozycji.
- Regularne wysy艂anie stanu nadal co 5 sekund podczas kursu i co 15 sekund bez kursu. 艢wie偶y natywny GPS mo偶e by膰 wys艂any bez kursu i bez aktualnego snapshotu WebView. Stary GPS zachowuje rzeczywisty wiek.
- Poprawiony zapis zgody na po艂膮czenie z zatwierdzonym serwerem HTTP matixi.pl:8790 / 81.162.211.211:8790 tak偶e poza edycj膮 TestGPS.
- Opcjonalny natywny tryb sterownika: pe艂ny ekran, przypi臋cie aplikacji, w艂asna regu艂a Nie przeszkadza膰 tylko na pierwszym planie. Powr贸t na pulpit zwalnia t臋 regu艂臋, nie zmienia r臋cznego DND u偶ytkownika. Multimedia i alarmy s膮 dozwolone. Android wymaga osobnej zgody; wyj膮tki systemowe mog膮 pozosta膰 widoczne. Wyciszanie od Androida 10, pe艂ny ekran od minimalnego Androida 8.
- Natywny odczyt baterii: ikonka, procent i 艂adowanie przy zegarze, bez us艂ug Google; brak baterii ukrywa wska藕nik.
- Osobny natywny launcher SRG Pulpit w katalogu launcher/: tapeta, ikony SRG/aplikacji/ustawie艅, profile, konfiguracja uprawnie艅, natywny aktualizator z zachowaniem edycji i kontrol膮 podpisu.

Testy: JUnit harmonogramu i 艣wie偶o艣ci telemetrycznej, regresje automatycznych przystank贸w/cache, rozdzielenia Public i kompilacja; wcze艣niejsze testy emulatora dla DND, baterii i launchera. Prawdziwy odbiornik satelitarny na od艂膮czonym tablecie nie by艂 testowany. Aktualizacja zaczyna dzia艂a膰 na danym sterowniku dopiero po instalacji.

Format TXT zamiast .011 jest osobnym, od艂o偶onym zadaniem dla 1.5.10. Nie jest cz臋艣ci膮 tego wydania. Lokalne edytory i surowe 艣lady GPS nie zosta艂y dodane do repozytorium.

Po odzyskaniu internetu sterownik od razu ponawia wysy砤nie najnowszego stanu kursu i 渨ie縠go GPS. Bez 渨ie縠j pozycji wysy砤 stan kursu i prosi o nowy pomiar; starych wsp蟪rz阣nych nie oznacza jako aktualne. Zwyk砮 ponawianie co 5/15 sekund pozostaje aktywne tak縠 przy awarii samego serwera.
