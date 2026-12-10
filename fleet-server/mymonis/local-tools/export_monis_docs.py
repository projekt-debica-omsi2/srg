"""Kursy MONIS z dokumentacji (PDF/BIP/tablice pks-debica.pl) dla drugiej linii MONIS w myBusie.

Polecenie użytkownika 2026-12-07: dwie linie MONIS — pierwsza jak była (+ Zwiernik),
druga: wszystko + cała dokumentacja. Przystanki bez GPS są pomijane (nie zgadujemy współrzędnych).
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(r'C:\srg mobile\srg\data\kursowki\MONIS-PDF-2026-12-07.json')
ALIASES = {68: 1, 56: 14, 163: 134}  # jak Network.station_aliases


def build():
    src = json.loads(SOURCE.read_text(encoding='utf-8-sig'))
    sched = json.loads((ROOT / 'data/schedules.json').read_text(encoding='utf-8-sig'))
    have = {t['id'] for t in sched['trips']}
    existing = {s['id']: s for t in sched['trips'] for s in t['route']}
    out, skipped_stops = [], set()
    for c in src['courses']:
        if c['id'] in have:
            continue
        route = []
        for s, at in zip(c['routeStops'], c['localStopTimes']):
            base = existing.get(s['id'], s)
            if base.get('lat') is None or base.get('lon') is None:
                skipped_stops.add((s['id'], s['name']))
                continue
            route.append({'id': ALIASES.get(s['id'], s['id']), 'name': base['name'],
                          'lat': base['lat'], 'lon': base['lon'], 'time': at})
        if len(route) < 2 or not any(r['time'] for r in route[:-1]):
            continue
        out.append({'id': c['id'], 'serviceCode': c['serviceCode'], 'lineName': c['lineName'],
                    'direction': c['routeStops'][-1]['name'], 'origin':c['routeStops'][0]['name'], 'route': route})  # cel jak w rozkładzie, nawet gdy końcowy bez GPS
    data = {'source': str(SOURCE.name), 'note': 'Druga linia MONIS w myBusie; przystanki bez GPS pominięte.',
            'courses': out}
    (ROOT / 'data/monis-dokumentacja.json').write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n',
                                                       encoding='utf-8')
    print('Kursy z dokumentacji: %d; pominięte przystanki bez GPS: %d' % (len(out), len(skipped_stops)))


if __name__ == '__main__':
    build()
