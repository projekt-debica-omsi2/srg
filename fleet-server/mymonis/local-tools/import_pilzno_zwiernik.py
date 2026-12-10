"""Import 5 kursów MONIS Pilzno Zajezdnia -> Zwiernik z tablic przystankowych pks-debica.pl.

Polecenie użytkownika 2026-12-07: „tylko kursy które znamy zrób” (wariant A) — godziny wyłącznie
z tablic (sprawdzone 2026-12-07, te same co snapshot 2026-11-15), przystanki bez godziny zostają puste.
Pominięte: 15:45 (ten sam autobus co 15:15 z Dębicy), 08:05/08:10 (brak początku w Pilźnie),
13:10 na Łęki Górne Skrz. (sprzeczne z 13:15 na Pogwizdowie), powroty (brak trasy na tablicach).
Trasa i GPS przystanków = kurs PDF 15:15 Dębica -> Zwiernik od Pilzna Zajezdni.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINE_ID = 'monis-pilzno-zwiernik'
# id przystanku w trasie Zwiernika -> godzina z tablicy
COURSES = [
    ('05:30', 'S', {163: '05:30', 276: '05:33', 277: '05:35', 285: '05:46'}),
    ('06:35', 'S', {163: '06:35', 276: '06:38', 277: '06:40', 281: '06:45', 285: '06:51'}),
    ('11:20', 'S', {163: '11:20', 276: '11:23', 277: '11:25', 285: '11:36'}),
    ('13:10', 'DnWp', {163: '13:10', 276: '13:13', 277: '13:15', 285: '13:26'}),
    # Zajezdnia i Łęki Górne podają S, Metchem i Pogwizdów DnWp — przyjęto S (dni nauki szkolnej).
    ('14:45', 'S', {163: '14:45', 276: '14:47', 277: '14:50', 281: '14:55'}),
]


def build():
    target = ROOT / 'data/schedules.json'
    data = json.loads(target.read_text(encoding='utf-8-sig'))
    base = next(t for t in data['trips'] if t['id'] == 'MONIS-3-T-352')
    ids = [s['id'] for s in base['route']]
    stops = base['route'][ids.index(163):]
    assert stops[0]['id'] == 163 and stops[-1]['id'] == 286, [s['id'] for s in stops]
    imported = []
    for dep, code, times in COURSES:
        assert set(times) <= {s['id'] for s in stops}
        route = [{**{k: s[k] for k in ('id', 'name', 'lat', 'lon')}, 'time': times.get(s['id'])} for s in stops]
        assert route[0]['time'] == dep
        last = [s['time'] for s in route if s['time']][-1]
        imported.append({
            'id': 'MONIS-PZ-' + dep.replace(':', ''), 'duty': 'MONIS-PILZNO-ZWIERNIK', 'tripNo': int(dep.replace(':', '')),
            'aliases': [{'duty': 'MONIS-PILZNO-ZWIERNIK', 'label': 'Bez kursówki', 'tripNo': int(dep.replace(':', ''))}],
            'departure': dep, 'arrival': None, 'lastKnownTime': last, 'direction': route[-1]['name'],
            'serviceCode': code, 'lineId': LINE_ID, 'lineNumber': 'MONIS', 'operator': 'MONIS',
            'route': route,
            'source': 'Tablice przystankowe pks-debica.pl (MONIS), sprawdzone 2026-12-07; godziny tylko z tablic',
        })
    data['trips'] = [t for t in data['trips'] if t.get('lineId') != LINE_ID] + imported
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Zaimportowano %d kursów Pilzno – Zwiernik.' % len(imported))


if __name__ == '__main__':
    build()
