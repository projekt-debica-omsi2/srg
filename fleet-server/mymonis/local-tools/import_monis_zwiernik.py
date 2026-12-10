"""Import MONIS Dębica – Zwiernik (3 kursy) z danych SRG; istniejące przystanki zachowują nazwę/GPS z rozkładu pasażerskiego.

Polecenie użytkownika 2026-12-07: dodać Dębica – Zwiernik i z powrotem do SRG, myMonisa i myBusa.
Godziny z rozkładu PDF MONIS (transkrypcja), GPS nowych przystanków od użytkownika (Street View/pinezki).
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(r'C:\srg mobile\srg\data\kursowki\MONIS-PDF-2026-12-07.json')
LINE_ID = 'monis-debica-zwiernik'


def build():
    src = json.loads(SOURCE.read_text(encoding='utf-8-sig'))
    target = ROOT / 'data/schedules.json'
    data = json.loads(target.read_text(encoding='utf-8-sig'))
    existing = {s['id']: s for t in data['trips'] for s in t['route']}
    imported = []
    for c in src['courses']:
        if c.get('routeLine') != '3':
            continue
        assert len(c['routeStops']) == len(c['localStopTimes'])
        route = []
        for s, at in zip(c['routeStops'], c['localStopTimes']):
            assert at, (c['id'], s['name'])
            canonical = existing.get(s['id'], s)
            row = {k: canonical.get(k) for k in ('id', 'name', 'lat', 'lon')}
            assert row['lat'] is not None and row['lon'] is not None, (c['id'], s['name'])
            row['time'] = at
            route.append(row)
        imported.append({
            'id': c['id'], 'duty': 'MONIS-ZWIERNIK', 'tripNo': c['tripNo'],
            'aliases': [{'duty': 'MONIS-ZWIERNIK', 'label': 'Bez kursówki', 'tripNo': c['tripNo']}],
            'departure': c['startTime'], 'arrival': c['endTime'], 'direction': route[-1]['name'],
            'serviceCode': c['serviceCode'],
            'lineId': LINE_ID, 'lineNumber': 'MONIS', 'operator': 'MONIS',
            'route': route, 'source': 'Rozkład PDF MONIS Dębica-Zwiernik przez Pilzno (ważny %s); GPS od użytkownika' % c['validity'],
            'calendarNote': c['serviceDescription'],
        })
    assert len(imported) == 3, len(imported)
    data['trips'] = [t for t in data['trips'] if t.get('lineId') != LINE_ID] + imported
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Zaimportowano %d kursy Dębica – Zwiernik.' % len(imported))


if __name__ == '__main__':
    build()
