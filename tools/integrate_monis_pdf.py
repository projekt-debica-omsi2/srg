"""Dodaje rozkłady MONIS z PDF jako OSOBNE kursy („Bez kursówki”).

Nie zmienia MANUAL_DUTIES ani żadnej kursówki. Źródło: transkrypcja
data/kursowki/MONIS-PDF-2026-12-07-transkrypcja.txt (8 PDF od użytkownika + BIP 2142).

Przystanki: ID istniejących kursów SRG na tej samej drodze (S-24, S-27, BĄK);
pozostałe dostają nowe kolejne ID. GPS nowych przystanków tylko z OpenStreetMap
(dopasowanie po nazwie, gpsVerified=false); bez trafienia lat/lon = null.

Użycie: python -X utf8 tools/integrate_monis_pdf.py [overpass.json]
"""
import json, re, sys, math, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'data/kursowki/MONIS-PDF-2026-12-07-transkrypcja.txt'
OUT = ROOT / 'data/kursowki/MONIS-PDF-2026-12-07.json'
ASSET = ROOT / 'app/src/main/assets/index.html'
EDITOR_ROUTES = Path(r'C:\Users\mateusz\Desktop\SRG_EDYTOR_TRAS\routes.js')
OSM_LOCAL = ROOT / 'data/kursowki/powiat-debicki-osm-stops.json'
FIRST_NEW_ID = 228

# --- Korytarze z istniejących kursów SRG -------------------------------------------
DEB_OUT = [1, 151, 152, 153, 154, 155, 156, 157, 158, 159, 161, 162]          # DA → Pilzno Lwowska (S-24:4)
DEB_IN = [136, 137, 138, 139, 140, 141, 142, 143, 144, 145, 148, 68]           # Łabuzie → DA (S-24:1)
JAW_OUT = [163, 164, 165, 166, 167, 168, 169, 170, 171, 172, 173, 174]        # Zajezdnia → JG (S-24:4)
JAW_IN = [123, 124, 125, 126, 127, 128, 129, 130, 131, 132, 133, 134, 135]     # JG → Pilzno Lwowska (S-24:1)
RZ = [67, 39, 1]                                                              # Mechanik → Plac Gryfitów → DA
TO_RZ = [68, 2, 3]                                                            # DA → ZURIT → Mechanik

DROPPED_STOP = 'Pilzno ul. Lwowska Rynek'  # z PDF, w rzeczywistości nie istnieje


def N(key):
    return 'N:' + key

# Listy ID w kolejności wierszy tabeli (None niedozwolone; nowy przystanek = N:klucz).
# Klucz decyduje, które wiersze są tym samym stanowiskiem.
MAP = {
    ('202', 'Z POWROTEM', 1): [N('WTZ Brzostek#01'), N('Brzostek Rynek#01'), 205, 206, 207, 208, 209, 210, 211,
        111, 112, 113, 114, 115, 116, 117, 118, 119, 120, 123, 124, 125, 126, 127, 128, 129, 132, 133, 134,
        195, 196, 197, 198, 199, 176, 201, 203, 202, N('Brzostek Rynek#01'), N('WTZ Brzostek#01')],
    ('126', 'TAM', 1): [N('Czarna#01'), N('Golemki Sklep#06'), N('Głowaczowa#04'), N('Przyborów#40'),
        N('Grabiny sklep#36'), N('Grabiny I#34'), N('Grabiny#32'), N('Straszęcin Szkoła#34'), N('DK MORS#01'), 68],
    ('126', 'POWRÓT', 1): [1, N('DK MORS#01'), N('Straszęcin Szkoła#03'), N('Grabiny#13'), N('Grabiny I#15'),
        N('Grabiny sklep#17'), N('Przyborów#21'), N('Głowaczowa#05'), N('Golemki Sklep#07'), N('Czarna#01')],
    ('503', 'TAM', 1): RZ + DEB_OUT[1:] + [N('Pilzno ul. Lwowska Rynek#E'), 163, 195, 196, 197, 198, 199, 176, 201,
        203, 202, 204, N('Brzostek Podklecie#04'), N('Klecie szkoła#02'), N('Brzostek Podklecie#04'), 219,
        205, 206, 207, 208, 209, 210, N('Bączałka#07')],
    ('503', 'POWRÓT', 1): [N('Bączałka#07'), 213, 214, 215, 216, 217, 218, 219, N('Brzostek Podklecie#05'),
        N('Klecie szkoła#01'), N('Brzostek Podklecie#05'), 219, 220, 221, 120, 121, 223, 224, 225, 226, 227,
        N('Pilzno ul. Lwowska Rynek#W'), 163, 133] + DEB_IN + TO_RZ[1:],
    ('502', 'TAM', 1): DEB_OUT + JAW_OUT,
    ('502', 'POWRÓT', 1): JAW_IN + DEB_IN,
    ('500', 'TAM', 1): RZ + DEB_OUT[1:] + [N('Pilzno ul. Lwowska Rynek#E'), 163, 195, 196, 197, 198, 199]
        + [N(x + '#T') for x in ('Dęborzyn Dół most', 'Dęborzyn Góra', 'Jodłowa Przymiarki', 'Jodłowa Przeczyca',
           'Jodłowa Poręby', 'Jodłowa Rynek', 'Jodłowa Mrozowa Górka', 'Jodłowa Hyłówka skrz. Wiso',
           'Jodłowa Górna Zakręt', 'Jodłowa Górna szkoła', 'Jodłowa Zjazd za Gilową')],
    ('500', 'POWRÓT', 1): [N(x + '#P') for x in ('Jodłowa Zjazd za Gilową', 'Jodłowa Górna szkoła',
           'Jodłowa Górna Zakręt', 'Jodłowa Hyłówka skrz. Wiso', 'Jodłowa Mrozowa Górka', 'Jodłowa Rynek',
           'Jodłowa Poręby', 'Jodłowa Przeczyca', 'Jodłowa Przymiarki', 'Dęborzyn Góra', 'Dęborzyn Dół most')]
        + [223, 224, 225, 226, 227, N('Pilzno ul. Lwowska Rynek#W'), 163, 133] + DEB_IN + TO_RZ[1:],
    ('3', 'TAM', 1): RZ + DEB_OUT[1:] + [N('Pilzno ul. Lwowska Rynek#E'), 163]
        + [N(x + '#T') for x in ('Pilzno DT Centrum', 'Pilzno Metchem', 'Łęki Dolne Pogwizdów', 'Łęki Dolne Sklep',
           'Łęki Dolne Szkoła', 'Łęki Dolne Kościół', 'Łęki Górne Skrzyżowanie', 'Łęki Górne Granica',
           'Zwiernik nż', 'Zwiernik Granica', 'Zwiernik Szkoła')] + [N('Zwiernik#04')],
    ('3', 'POWRÓT', 1): [N('Zwiernik#04')] + [N(x + '#P') for x in ('Zwiernik Szkoła', 'Zwiernik Granica',
           'Zwiernik nż', 'Łęki Górne Granica', 'Łęki Górne Skrzyżowanie', 'Łęki Dolne Kościół', 'Łęki Dolne Szkoła',
           'Łęki Dolne Sklep', 'Łęki Dolne Pogwizdów', 'Pilzno Metchem', 'Pilzno DT Centrum')]
        + [163, 133] + DEB_IN + TO_RZ[1:],
    ('501', 'TAM', 1): DEB_OUT + JAW_OUT + [160, 177, 178, 179, 180, 181, 182, 183, 184, 185],
    ('501', 'POWRÓT', 1): [111, 112, 113, 114, 115, 116, 117, 118, 119, 120] + JAW_IN + DEB_IN,
    ('100', 'TAM', 1): [N('Korzeniów Granica#02'), N('Korzeniów Granica I#04'), N('Korzeniów Sklep#06'),
        N('Bobrowa Wola Skrzyżowanie#10'), N('Bobrowa I#14'), N('Bobrowa Szkoła#16'), N('Bobrowa Skrzyż.#18'),
        N('Nagoszyn Kapliczka#82'), N('Nagoszyn Kościół#84'), N('Nagoszyn Sklep#86'), N('Nagoszyn Szkoła#88'),
        N('Nagoszyn Sklep I#90'), N('Nagoszyn#92'), N('Nagoszyn Skrzyż.#94'), N('Nagoszyn Wola#96'),
        N('Nagoszyn Skrzyż.#79'), N('Nagoszyn#81'), N('Nagoszyn Sklep I#83'), N('Nagoszyn Szkoła#85'),
        N('Nagoszyn Sklep#87'), N('Nagoszyn Kościół#89'), N('Nagoszyn Kapliczka#91'), N('Bobrowa Skrzyż.#18'),
        N('Bobrowa Staw#20'), N('Bobrowa#22'), N('Wola Żyrakowska#24'), N('Wola Żyrakowska Młyn#26'),
        N('Żyraków#28'), N('Żyraków Szkoła#30'), N('Żyraków Rynek#32'), N('Żyraków Węzeł A4#34'),
        N('DK MORS#01'), 68],
    ('100', 'POWRÓT', 1): [1, N('DK MORS#01'), N('Żyraków Węzeł A4#09'), N('Żyraków Rynek#11'),
        N('Żyraków Szkoła#13'), N('Żyraków#15'), N('Wola Żyrakowska Młyn#17'), N('Wola Żyrakowska#19'),
        N('Bobrowa#21'), N('Bobrowa Staw#23'), N('Bobrowa Skrzyż.#25'), N('Nagoszyn Kapliczka#91'),
        N('Nagoszyn Kościół#89'), N('Nagoszyn Sklep#87'), N('Nagoszyn Szkoła#85'), N('Nagoszyn Sklep I#83'),
        N('Nagoszyn#81'), N('Nagoszyn Skrzyż.#79'), N('Nagoszyn Wola#77'), N('Nagoszyn Skrzyż.#94'),
        N('Nagoszyn#92'), N('Nagoszyn Sklep I#90'), N('Nagoszyn Szkoła#88'), N('Nagoszyn Sklep#86'),
        N('Nagoszyn Kościół#84'), N('Nagoszyn Kapliczka#82'), N('Bobrowa Skrzyż.#25'), N('Bobrowa Szkoła#27'),
        N('Bobrowa I#29'), N('Bobrowa Wola Skrzyżowanie#33'), N('Korzeniów Sklep#37'),
        N('Korzeniów Granica I#39'), N('Korzeniów Granica#02')],
}
RZ_TAM = [1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 31, 32,
          N('Rzeszów Piłsudskiego Urząd Marszałkowski#05'), 34]
RZ_POW = [40, 41, 42, 43, 37, 38, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 58, 59, 60, 61, 62, 63, 64,
          N('Dębica Rzeszowska CPN#07'), 67, 39, 68]
MAP[('30', 'TAM', 1)] = MAP[('30', 'TAM', 2)] = RZ_TAM
MAP[('30', 'POWRÓT', 1)] = MAP[('30', 'POWRÓT', 2)] = RZ_POW
# Linia 50 Ropczyce–Rzeszów (BIP 2140): ten sam korytarz co S-24/S-27 od Ropczyc.
MAP[('50', 'TAM', 1)] = MAP[('50', 'TAM', 2)] = [14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 31, 32, 33, 34]
MAP[('50', 'POWRÓT', 1)] = MAP[('50', 'POWRÓT', 2)] = [40, 41, 42, 43, 37, 38, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56]

# Wyświetlane nazwy przystanków bez ID w SRG (bez dopisków numeru stanowiska).
def display_name(key):
    return key.split('#')[0].upper()


def parse(text):
    tables, cur = [], None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('LINE '):
            no, name, operator, direction, valid = [p.strip() for p in line[5:].split('|')]
            cur = {'line': no, 'name': name, 'operator': operator, 'direction': direction, 'valid': valid,
                   'legend': '', 'courses': [], 'rows': []}
            tables.append(cur)
        elif line.startswith('LEGEND '):
            cur['legend'] = line[7:]
        elif line.startswith('COURSES '):
            cur['courses'] = [tuple(x.split(':', 1)) for x in line[8:].split()]
        else:
            stop, times = [p.strip() for p in line.split('|')]
            vals = times.split()
            assert len(vals) == len(cur['courses']), (cur['line'], stop, vals)
            cur['rows'].append((stop, vals))
    return tables


def minutes(t):
    h, m = t.split(':')
    return int(h) * 60 + int(m)


def norm(s):
    s = unicodedata.normalize('NFKD', s.lower())
    s = ''.join(c for c in s if not unicodedata.combining(c)).replace('ł', 'l')
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()


def load_js_array(path):
    t = path.read_text(encoding='utf-8-sig')
    return json.loads(t[t.index('=') + 1:].strip().rstrip(';'))


def known_stops(html):
    """ID → {name, lat, lon, source} z istniejących danych SRG (bez zgadywania)."""
    out = {}
    def add(s, src):
        i = s.get('id')
        if not isinstance(i, int):
            return
        prev = out.get(i)
        if prev and prev.get('lat') is not None:
            return
        out[i] = {'name': s.get('name'), 'lat': s.get('lat'), 'lon': s.get('lon'), 'source': src}
    duties = json.loads(re.search(r'const MANUAL_DUTIES=(\[[\s\S]*?\n\]);', html).group(1))
    for d in duties:
        for t in d.get('trips', []):
            for s in t.get('routeStops', []):
                add(s, 'SRG ' + d['id'])
    if EDITOR_ROUTES.exists():
        for r in load_js_array(EDITOR_ROUTES):
            for s in r['stops']:
                add(s, 'edytor tras ' + r['id'])
    rd = json.loads((ROOT / 'route_data.json').read_text(encoding='utf-8'))
    for s in rd['stops']:
        add(s, 'route_data.json')
    gps = json.loads(re.search(r'const BUILTIN_STOP_GPS=(\{.*?\});', html).group(1))
    for k, v in gps.items():
        i = int(k)
        if i in out and out[i].get('lat') is None:
            out[i].update(lat=v[0], lon=v[1], source='BUILTIN_STOP_GPS')
    return out


def osm_elements(paths):
    els = {}
    for p in paths:
        if not p or not Path(p).exists():
            continue
        try:
            data = json.loads(Path(p).read_text(encoding='utf-8-sig'))
        except Exception:
            continue
        for e in data.get('elements', []):
            name = e.get('tags', {}).get('name')
            if name and 'lat' in e:
                els[e['id']] = {'id': e['id'], 'lat': e['lat'], 'lon': e['lon'], 'name': name,
                                'local_ref': e['tags'].get('local_ref', '')}
    return list(els.values())


def dist(a, b):
    R = 6371000
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    q = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(q))


STOPWORDS = {'ul'}   # tylko „ul.”; I/II, nż itd. rozróżniają stanowiska

def osm_match(name, osm, near):
    """Dokładne dopasowanie nazw (po normalizacji, bez numeru stanowiska)."""
    target = norm(name.split('#')[0])
    tw = [w for w in target.split() if w not in STOPWORDS]
    cands = []
    for e in osm:
        n = re.sub(r'\s\d{1,2}$', '', e['name'])
        nw = [w for w in norm(n).split() if w not in STOPWORDS]
        if nw == tw:
            cands.append(e)
    if not cands:
        return None
    if near:
        cands.sort(key=lambda e: dist(near, (e['lat'], e['lon'])))
        if dist(near, (cands[0]['lat'], cands[0]['lon'])) > 15000:
            return None
    elif len(cands) > 1:
        # bez punktu odniesienia nie wybieramy między różnymi lokalizacjami
        spread = max(dist((a['lat'], a['lon']), (b['lat'], b['lon'])) for a in cands for b in cands)
        if spread > 300:
            return None
    return cands[0]


# GPS podany przez użytkownika (ma pierwszeństwo przed OSM); id -> (lat, lon, opis)
USER_GPS = {
    275: (49.9767872, 21.2664576, 'Street View od użytkownika 2026-12-07: kamera @49.9767872,21.2664576 (Pilzno DT Centrum)'),
    297: (49.9767872, 21.2664576, 'Street View od użytkownika 2026-12-07: kamera @49.9767872,21.2664576 (Pilzno DT Centrum)'),
    276: (49.9771106, 21.2591324, 'Street View od użytkownika 2026-12-07: kamera @49.9771106,21.2591324 (Pilzno Metchem, w stronę Zwiernika)'),
    296: (49.9770427, 21.258737, 'Street View od użytkownika 2026-12-07: kamera @49.9770427,21.258737 (Pilzno Metchem, w stronę Dębicy)'),
    277: (49.975184, 21.2482691, 'Street View od użytkownika 2026-12-07: kamera @49.975184,21.2482691 (Łęki Dolne Pogwizdów)'),
    295: (49.975184, 21.2482691, 'Street View od użytkownika 2026-12-07: kamera @49.975184,21.2482691 (Łęki Dolne Pogwizdów)'),
    278: (49.9787349, 21.2400042, "Pinezka od użytkownika 2026-12-07: 49°58'43.5N"),
    294: (49.9787349, 21.2400042, "Pinezka od użytkownika 2026-12-07: 49°58'43.5N"),
    279: (49.9778461, 21.2313731, "Pinezka od użytkownika 2026-12-07: 49°58'40.3N"),
    293: (49.9778461, 21.2313731, "Pinezka od użytkownika 2026-12-07: 49°58'40.3N"),
    280: (49.9754339, 21.2154844, 'Street View od użytkownika 2026-12-07 (Łęki Dolne Kościół), punkt kamery'),
    292: (49.9754339, 21.2154844, 'Street View od użytkownika 2026-12-07 (Łęki Dolne Kościół), punkt kamery'),
    286: (49.940583, 21.207472, 'GPS od użytkownika 2026-12-07: 49°56\'26.1"N 21°12\'26.9"E (Zwiernik)'),
    # Jeden punkt Street View dla obu kierunków; stanowiska do rozdzielenia, jeśli użytkownik poda drugie.
    285: (49.9453009, 21.2099846, 'Street View od użytkownika 2026-12-07 (Zwiernik Szkoła), punkt kamery'),
    287: (49.9453009, 21.2099846, 'Street View od użytkownika 2026-12-07 (Zwiernik Szkoła), punkt kamery'),
    284: (49.956056, 21.205389, 'GPS od użytkownika 2026-12-07: 49°57\'21.8"N 21°12\'19.4"E (Zwiernik Granica)'),
    288: (49.956056, 21.205389, 'GPS od użytkownika 2026-12-07: 49°57\'21.8"N 21°12\'19.4"E (Zwiernik Granica)'),
    283: (49.961639, 21.201111, 'GPS od użytkownika 2026-12-07: 49°57\'41.9"N 21°12\'04.0"E (Zwiernik nż)'),
    289: (49.961639, 21.201111, 'GPS od użytkownika 2026-12-07: 49°57\'41.9"N 21°12\'04.0"E (Zwiernik nż)'),
    282: (49.967833, 21.203639, 'GPS od użytkownika 2026-12-07: 49°58\'04.2"N 21°12\'13.1"E (Łęki Górne Granica)'),
    290: (49.967833, 21.203639, 'GPS od użytkownika 2026-12-07: 49°58\'04.2"N 21°12\'13.1"E (Łęki Górne Granica)'),
    247: (49.867349, 21.410979, 'GPS od użytkownika 2026-12-07: Brzostek Mostek (Podklecie), w stronę Klecia'),
    250: (49.866125, 21.411169, 'GPS od użytkownika 2026-12-07: Brzostek Mostek (Podklecie), w stronę Brzostku/Bączałki/Dębicy'),
    248: (49.86036, 21.4108031, 'GPS od użytkownika 2026-12-07: Klecie Szkoła'),
    251: (49.86036, 21.4108031, 'GPS od użytkownika 2026-12-07: Klecie Szkoła'),
    281: (49.974472, 21.208667, 'GPS od użytkownika 2026-12-07: 49°58\'28.1"N 21°12\'31.2"E (Łęki Górne Skrzyżowanie)'),
    291: (49.974472, 21.208667, 'GPS od użytkownika 2026-12-07: 49°58\'28.1"N 21°12\'31.2"E (Łęki Górne Skrzyżowanie)'),
}
CUT_LINES = {'126'}   # Czarna – Dębica przez Grabiny: usunięta z MONIS (użytkownik 2026-12-07)
ROUTES = {}   # kierunek linii 30 z PDF -> [(nazwa źródłowa, rekord przystanku)]
PKS_JSON = ROOT / 'data' / 'kursowki' / 'PKS-DEBICA-2026-12-07.json'
# nazwa tablicy pks-debica.pl -> nazwa przystanku w trasie z rozkładu (dokładna "=" albo fragment)
PKS_KEYS = {
    'Dębica D.A.': ['Głowackiego', '=Dębica DA', '=Dębica D.A.'], 'Dębica Rzeszowska Mechanik': ['Szkoła Mechanik'],
    'Nagawczyna': ['=Nagawczyna'], 'Zawada E4': ['=Zawada'], 'Lubzina E4': ['Lubzina E40'],
    'Brzezówka': ['Brzezówka E40'], 'Ropczyce D.A.': ['Zielona'], 'Ropczyce Mickiewicza': ['Mickiewicza'],
    'Sędziszów Os. Młodych': ['Os-Młodych'], 'Olchowa E4': ['Olchowa'], 'Klęczany': ['Stadion'],
    'Dąbrowa': ['=Dąbrowa'], 'Trzciana': ['=Trzciana'], 'Świlcza': ['=Świlcza'],
    'Rzeszów Dworzec Lokalny': ['Dworzec Lokalny'], 'Rzeszów D.A.': ['Grottgera'],
}
PKS_LEGEND = {'D': 'kursuje w dni robocze od poniedziałku do piątku', 'S': 'kursuje w dni nauki szkolnej',
              'H': 'kursuje w dni robocze w okresie wakacji i ferii zimowych oraz szkolnych przerw świątecznych',
              '6': 'kursuje w soboty', 'n': 'nie kursuje 24 XII, 31 XII i w Wielką Sobotę',
              'x': 'nie kursuje w piątek po Bożym Ciele, 02.05 i 14.10',
              'p': 'kursuje w piątek po Bożym Ciele, 02.05 i 14.10'}


def route_index(route, pks_name):
    hits = []
    for i, (src, _) in enumerate(route):
        s = re.sub(r'\s+', ' ', src).strip()
        for k in PKS_KEYS[pks_name]:
            if (k[1:] == s) if k.startswith('=') else (k in s):
                hits.append(i)
                break
    assert len(hits) == 1, (pks_name, hits)
    return hits[0]


def pks_courses(routes, lokalny=None):
    """Aktualne kursy MONIS Dębica/Ropczyce – Rzeszów z tablic pks-debica.pl.
    Godziny tylko tam, gdzie podaje je tablica; pozostałe przystanki trasy bez godziny (null)."""
    d = json.loads(PKS_JSON.read_text(encoding='utf-8'))
    spec = {  # klucz -> (trasa, koniec na Ropczycach?, nazwa, kierunek, prefiks id)
        'Dębica-Rzeszów': ('TAM', False, 'Dębica – Rzeszów', 'Rzeszów', 'T'),
        'Rzeszów-Dębica': ('POWRÓT', False, 'Rzeszów – Dębica', 'Dębica', 'P'),
        'Dębica-Ropczyce': ('TAM', True, 'Dębica – Ropczyce', 'Ropczyce', 'T'),
        'Rzeszów-Ropczyce': ('POWRÓT', True, 'Rzeszów – Ropczyce', 'Ropczyce', 'P'),
    }
    out, skipped = [], []
    for key, (rdir, to_ropczyce, name, direction, pref) in spec.items():
        route = routes[rdir]
        stop_ropczyce = route_index(route, 'Ropczyce D.A.')
        for c in d['courses'][key]:
            known = {route_index(route, s): t for s, t in c['times'].items()}
            if len(known) < 4:
                skipped.append((key, c['code'], c['times']))
                continue
            first = min(known)
            last = stop_ropczyce if to_ropczyce else len(route) - 1
            assert max(known) <= last, (key, c)
            sel = route[first:last + 1]
            times = [known.get(first + j) for j in range(len(sel))]
            if lokalny and rdir == 'TAM' and not to_ropczyce and c['code'].startswith('6'):
                # Użytkownik 2026-12-07: „w tygodniu z głównego DA w Rzeszowie, w sobotę tylko z lokalnego”
                # (tablice: sobotnie powroty tylko z Dworca Lokalnego) — sobotnie kursy kończą na Lokalnym.
                cut = next(j for j, (_, rec) in enumerate(sel) if rec['id'] == 32) + 1
                sel, times = sel[:cut] + [('Rzeszów Dworzec Lokalny', lokalny)], times[:cut] + [None]
            stops = [{**{k2: v2 for k2, v2 in rec.items() if k2 not in ('newStop', 'registryKey')},
                      'sourceName': src} for src, rec in sel]
            kt = [t for t in times if t]
            assert all(minutes(b) >= minutes(a) for a, b in zip(kt, kt[1:])), (key, c)
            hhmm = kt[0].replace(':', '')
            out.append({
                'id': 'MONIS-%s-%s-%s-%s%s' % ('RO' if to_ropczyce else 'DR', pref, hhmm, c['code'],
                                               '' if first == 0 else '-z%d' % stops[0]['id']),
                'tripNo': int(hhmm), 'courseNo': kt[0], 'routeLine': 'DR',
                'lineName': name, 'operator': 'MONIS Sp. z o.o.', 'direction': direction,
                'from': stops[0]['sourceName'], 'to': stops[-1]['sourceName'],
                'startTime': kt[0], 'endTime': kt[-1], 'endTimeIsLastKnown': times[-1] is None,
                'serviceCode': c['code'],
                'serviceDescription': '; '.join(PKS_LEGEND[ch] for ch in c['code'] if ch in PKS_LEGEND),
                'validity': 'aktualny na %s' % d['fetched'],
                'localStopTimes': times, 'routeStops': stops,
                'gpsMissingStopIds': sorted({s['id'] for s in stops if s['lat'] is None}),
                'source': 'Tablice przystankowe pks-debica.pl (informacja MONIS), pobrane %s; '
                          'godziny tylko dla przystanków z tablic' % d['fetched'],
                'exactTimesOnly': True, 'preserveUnknownTimes': True, 'routePending': False,
            })
    for s in skipped:
        print('  pominięty fragment (za mało godzin):', s)
    print('  kursy z pks-debica.pl:', len(out))
    return out


# Użytkownik 2026-12-07 „tylko kursy które znamy zrób”: Pilzno Zajezdnia -> Zwiernik z tablic
# pks-debica.pl (sprawdzone 2026-12-07). Godziny tylko z tablic, reszta trasy bez godziny.
# Pominięte: 15:45 (ten sam autobus co 15:15 z Dębicy), 08:05/08:10 (brak początku w Pilźnie),
# 13:10 na Łęki Górne Skrz. (sprzeczne), powroty (tablice nie podają trasy).
PZ_COURSES = [
    ('05:30', 'S', {'Pilzno Zajezdnia': '05:30', 'Pilzno Metchem': '05:33', 'Łęki Dolne Pogwizdów': '05:35', 'Zwiernik Szkoła': '05:46'}),
    ('06:35', 'S', {'Pilzno Zajezdnia': '06:35', 'Pilzno Metchem': '06:38', 'Łęki Dolne Pogwizdów': '06:40', 'Łęki Górne Skrzyżowanie': '06:45', 'Zwiernik Szkoła': '06:51'}),
    ('11:20', 'S', {'Pilzno Zajezdnia': '11:20', 'Pilzno Metchem': '11:23', 'Łęki Dolne Pogwizdów': '11:25', 'Zwiernik Szkoła': '11:36'}),
    ('13:10', 'DnWp', {'Pilzno Zajezdnia': '13:10', 'Pilzno Metchem': '13:13', 'Łęki Dolne Pogwizdów': '13:15', 'Zwiernik Szkoła': '13:26'}),
    # Zajezdnia i Łęki Górne: S, Metchem i Pogwizdów: DnWp — przyjęto S.
    ('14:45', 'S', {'Pilzno Zajezdnia': '14:45', 'Pilzno Metchem': '14:47', 'Łęki Dolne Pogwizdów': '14:50', 'Łęki Górne Skrzyżowanie': '14:55'}),
]


def pilzno_zwiernik_courses(base):
    names = [s['sourceName'] for s in base['routeStops']]
    first = names.index('Pilzno Zajezdnia')
    stops = base['routeStops'][first:]
    assert stops[-1]['sourceName'] == 'Zwiernik', stops[-1]
    out = []
    for dep, code, known in PZ_COURSES:
        assert set(known) <= {s['sourceName'] for s in stops}, known
        times = [known.get(s['sourceName']) for s in stops]
        kt = [t for t in times if t]
        assert kt[0] == dep and all(minutes(b) > minutes(a) for a, b in zip(kt, kt[1:]))
        hhmm = dep.replace(':', '')
        out.append({
            'id': 'MONIS-PZ-T-%s' % hhmm, 'tripNo': int(hhmm), 'courseNo': dep, 'routeLine': 'PZ',
            'lineName': 'Pilzno – Zwiernik', 'operator': 'MONIS Sp. z o.o.', 'direction': 'TAM',
            'from': stops[0]['sourceName'], 'to': stops[-1]['sourceName'],
            'startTime': kt[0], 'endTime': kt[-1], 'endTimeIsLastKnown': True,
            'serviceCode': code,
            'serviceDescription': '; '.join(PKS_LEGEND[ch] for ch in code if ch in PKS_LEGEND),
            'validity': 'aktualny na 2026-12-07',
            'localStopTimes': times, 'routeStops': [dict(s) for s in stops],
            'gpsMissingStopIds': sorted({s['id'] for s in stops if s['lat'] is None}),
            'source': 'Tablice przystankowe pks-debica.pl (informacja MONIS), sprawdzone 2026-12-07; '
                      'godziny tylko dla przystanków z tablic',
            'exactTimesOnly': True, 'preserveUnknownTimes': True, 'routePending': False,
        })
    print('  kursy Pilzno – Zwiernik:', len(out))
    return out



def complete_dr_routes(courses):
    """S-24 12:20 and 14:00, only full terminal-to-terminal MONIS runs."""
    variants = json.loads((ROOT / "route_data.json").read_text(encoding="utf8"))["variants"]
    reviewed = (ASSET.parent / "reviewed-gps.js").read_text(encoding="utf8")
    gps = {x["id"]: x for x in json.loads(reviewed.split("=", 1)[1].strip().rstrip(";"))}
    templates = {}
    for number, ends in [(13, (1, 34)), (14, (40, 68))]:
        ids = next(v["stopIds"] for v in variants if v["line"] == "1" and v["variantNo"] == number)
        assert (ids[0], ids[-1]) == ends and len(set(ids)) == len(ids)
        templates[ends] = ids
    count = 0
    for c in courses:
        old = c.get("routeStops")
        if not old or c.get("routeLine") != "DR" or not c.get("operator", "").startswith("MONIS"):
            continue
        ids = templates.get((old[0]["id"], old[-1]["id"]))
        if not ids:
            continue
        assert len(old) == len(c["localStopTimes"])
        labels = {s["id"]: s.get("sourceName") for s in old}
        times = {s["id"]: t for s, t in zip(old, c["localStopTimes"]) if t}
        if times.keys() - set(ids):
            raise ValueError(f"Unmatched timed stop {c['id']}")
        c["routeStops"] = [dict(gps[i], gpsVerified=True, gpsRadius=50, sourceName=labels.get(i) or gps[i]["name"]) for i in ids]
        assert all(s["lat"] and s["lon"] and s["street"] for s in c["routeStops"])
        c["localStopTimes"] = [times.get(i) for i in ids]
        c["gpsMissingStopIds"] = []
        count += 1
    return count

def main():
    html = ASSET.read_text(encoding='utf-8')
    tables = parse(SRC.read_text(encoding='utf-8-sig'))
    known = known_stops(html)
    osm = osm_elements([OSM_LOCAL] + sys.argv[1:])
    seen = {}
    new_ids, next_id = {}, FIRST_NEW_ID
    registry = {}   # id -> stop record
    courses = []
    for t in tables:
        k = (t['line'], t['direction'])
        seen[k] = seen.get(k, 0) + 1
        ids = MAP[(t['line'], t['direction'], seen[k])]
        assert len(ids) == len(t['rows']), (k, len(ids), len(t['rows']))
        resolved = []
        for (src_name, _), ref in zip(t['rows'], ids):
            if isinstance(ref, int):
                kn = known[ref]
                rec = registry.setdefault(ref, {'id': ref, 'name': kn['name'], 'lat': kn['lat'], 'lon': kn['lon'],
                                                'gpsVerified': False, 'gpsSource': kn['source'],
                                                'gpsStatus': 'współrzędne istniejącego przystanku SRG'})
            else:
                key = ref[2:]
                if key not in new_ids:
                    new_ids[key] = next_id
                    next_id += 1
                i = new_ids[key]
                rec = registry.setdefault(i, {'id': i, 'name': display_name(key), 'lat': None, 'lon': None,
                                              'gpsVerified': False, 'gpsSource': None,
                                              'gpsStatus': 'brak GPS — do uzupełnienia', 'newStop': True,
                                              'registryKey': key})
                if i in USER_GPS and rec.get('gpsSource') != 'użytkownik':
                    la, lo, note = USER_GPS[i]
                    rec.update(lat=la, lon=lo, gpsSource='użytkownik', gpsStatus=note)
            resolved.append((src_name, rec))
        # OSM dla nowych przystanków: punkt odniesienia = najbliższy znany sąsiad w trasie
        for idx, (src_name, rec) in enumerate(resolved):
            if not rec.get('newStop') or rec['lat'] is not None:
                continue
            near = None
            for d in range(1, len(resolved)):
                for j in (idx - d, idx + d):
                    if 0 <= j < len(resolved) and resolved[j][1]['lat'] is not None:
                        near = (resolved[j][1]['lat'], resolved[j][1]['lon'])
                        break
                if near:
                    break
            m = osm_match(rec['registryKey'], osm, near) or osm_match(src_name, osm, near)
            if m:
                rec.update(lat=round(m['lat'], 7), lon=round(m['lon'], 7), gpsSource='OSM node ' + str(m['id']),
                           gpsStatus='OpenStreetMap: „%s” — dopasowanie po nazwie, do sprawdzenia' % m['name'])
        if t['line'] in ('30', '50'):
            # Stary rozkład z BIP (2023) — zastąpiony aktualnym z pks-debica.pl (polecenie
            # użytkownika 2026-12-07). Trasę 30 zostawiamy tylko jako listę przystanków.
            if t['line'] == '30':
                ROUTES.setdefault(t['direction'], resolved)
            continue
        for ci, (no, marks) in enumerate(t['courses']):
            stops, times = [], []
            for (src_name, rec), (_, vals) in zip(resolved, t['rows']):
                v = vals[ci]
                if v == '-':
                    continue
                if rec.get('registryKey', '').startswith(DROPPED_STOP):
                    continue   # użytkownik 2026-12-07: przystanek nie istnieje, jest tylko Pilzno ul. Lwowska
                arr, _, dep = v.partition('/')
                stops.append({**{k2: v2 for k2, v2 in rec.items() if k2 not in ('newStop', 'registryKey')},
                              'sourceName': src_name})
                times.append(dep or arr)
            if t['line'] in CUT_LINES:
                continue   # użytkownik 2026-12-07: „Czarną wyjeb z MONISa”
            da = [j for j, s in enumerate(stops) if s['id'] in (1, 68)]
            if t['line'] == '3' or (da and 0 < da[0] < len(stops) - 1):
                # Użytkownik 2026-12-07: „wyjeb zurta i technikum”, „wszystkie monisy zaczynają się
                # i kończą na dworcu” — kurs przejeżdżający przez Dębica DA zaczyna/kończy się na DA.
                assert len(da) == 1, (no, da)
                sl = slice(da[0], None) if t['direction'] != 'POWRÓT' else slice(0, da[0] + 1)
                stops, times = stops[sl], times[sl]
            mins = [minutes(x) for x in times]
            assert all(b >= a for a, b in zip(mins, mins[1:])), ('czasy nie rosną', t['line'], no)
            assert len(stops) >= 2
            cid = 'MONIS-%s-%s-%s' % (t['line'], 'T' if t['direction'] != 'POWRÓT' else 'P', no)
            courses.append({
                'id': cid, 'tripNo': int(no), 'courseNo': no, 'routeLine': t['line'],
                # Użytkownik: bez numerów linii w aplikacji, tylko trasa i nr kursu.
                'courseLabel': 'kurs %s' % no,
                'lineName': t['name'], 'operator': t['operator'], 'direction': t['direction'],
                'from': stops[0]['sourceName'], 'to': stops[-1]['sourceName'],
                'startTime': times[0], 'endTime': times[-1],
                'serviceCode': marks, 'serviceDescription': t['legend'], 'validity': t['valid'],
                'localStopTimes': times, 'routeStops': stops,
                'gpsMissingStopIds': sorted({s['id'] for s in stops if s['lat'] is None}),
                'source': 'Rozkład PDF MONIS (transkrypcja Claude 2026-12-07), nie zatwierdzony przez użytkownika',
                'exactTimesOnly': True, 'preserveUnknownTimes': True, 'routePending': False,
            })
    # Brzostek Podklecie (Mostek) ma dwa stanowiska (GPS od użytkownika 2026-12-07): przed Kleciem
    # „w stronę Klecia” = 247, po Kleciu „w stronę Brzostku/Bączałki/Dębicy” = 250. Klecie Szkoła 248/251.
    for c in courses:
        if c['routeLine'] != '503':
            continue
        st = c['routeStops']
        for j, s in enumerate(st):
            if s['id'] not in (247, 250):
                continue
            nxt = st[j + 1]['id'] if j + 1 < len(st) else None
            want = 247 if nxt in (248, 251) else 250
            st[j] = {**{k2: v2 for k2, v2 in registry[want].items() if k2 not in ('newStop', 'registryKey')},
                     'sourceName': s['sourceName']}
        c['gpsMissingStopIds'] = sorted({s['id'] for s in st if s['lat'] is None})
    kl = known[33]   # Rzeszów Dworzec Lokalny, stanowisko w stronę Rzeszowa (jak w kursach SRG)
    courses += pks_courses(ROUTES, {'id': 33, 'name': kl['name'], 'lat': kl['lat'], 'lon': kl['lon'],
                                    'gpsVerified': False, 'gpsSource': kl['source'],
                                    'gpsStatus': 'współrzędne istniejącego przystanku SRG'})
    courses += pilzno_zwiernik_courses(next(c for c in courses if c['id'] == 'MONIS-3-T-352'))
    complete_dr_routes(courses)
    from rynek_times import apply as apply_rynek_times
    apply_rynek_times(courses)
    courses.sort(key=lambda c: (minutes(c['startTime']), c['routeLine'], c['tripNo']))
    for i, c in enumerate(courses):
        c['variantIndex'] = 3000 + i
    assert len({c['id'] for c in courses}) == len(courses)
    data = {'format': 'srg-standalone-courses-v1', 'createdAt': '2026-12-07',
            'note': 'Osobne kursy bez kursówki. GPS nowych przystanków tylko z OSM, Pełne DR według S-24 z GPS SRG.',
            'newStopIds': {str(v): k for k, v in new_ids.items()}, 'courses': courses}
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    # wstrzyknięcie do aplikacji — osobna stała, MANUAL_DUTIES bez zmian
    # W aplikacji wersja odchudzona (bez opisów źródła GPS — są w pliku danych).
    slim = [{**c, 'routeStops': [{k2: v2 for k2, v2 in s.items() if k2 not in ('gpsStatus', 'gpsSource')}
                                 for s in c['routeStops']]} for c in courses]
    block = 'const MANUAL_STANDALONE_COURSES=' + json.dumps(slim, ensure_ascii=False, separators=(',', ':')) + ';'
    m = re.search(r'const MANUAL_STANDALONE_COURSES=\[.*?\];', html)
    if m:
        html = html[:m.start()] + block + html[m.end():]
    else:
        anchor = re.search(r'const MANUAL_DUTIES=\[[\s\S]*?\n\];', html)
        html = html[:anchor.end()] + '\n' + block + html[anchor.end():]
    ASSET.write_text(html, encoding='utf-8')
    missing = sorted({(s['id'], s['name']) for c in courses for s in c['routeStops'] if s['lat'] is None})
    osm_hits = sorted({(s['id'], s['name']) for c in courses for s in c['routeStops']
                       if (s.get('gpsSource') or '').startswith('OSM')})
    print('Kursów: %d, nowych przystanków: %d, z OSM: %d, bez GPS: %d' %
          (len(courses), len(new_ids), len(osm_hits), len(missing)))
    for i, n in missing:
        print('  bez GPS:', i, n)


if __name__ == '__main__':
    main()
