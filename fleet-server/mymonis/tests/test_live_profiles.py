import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from mymonis import lcd_transfers as lcd
from mymonis.lazy_catalog import compact_trips, shape
from mymonis.schedule_download import metadata


class LiveProfiles(unittest.TestCase):
    def test_compact_stops_preserve_all_fields_across_chunk_boundary(self):
        stop = dict(id=19, name='Dębica', seq=5, time='20:00', departureMinutes=1200,
                    arrivalMinutes=1199, pickup='0')
        trips = [dict(direction='ą' * 1048500, route=[stop, dict(stop, seq=6)]),
                 dict(direction='Brzostek', route=[dict(stop, pickup='1'), dict(stop, seq=6)])]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'schedules.json'
            path.write_text(json.dumps({'trips': trips}, ensure_ascii=False), encoding='utf8')
            loaded = list(compact_trips(path))
            self.assertEqual([[dict(s) for s in t['route']] for t in loaded],
                             [t['route'] for t in trips])
            self.assertIs(loaded[0]['route'][1].platform, loaded[1]['route'][1].platform)

    def test_read_only_requested_shape(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'shapes.json'
            points = [[50, 20], [51, 22]]
            path.write_text(json.dumps({'a': [], 'b': points}), encoding='utf8')
            self.assertEqual(shape(path, 1, 'a'), [])
            self.assertEqual(shape(path, 1, 'b'), points)
            self.assertEqual(shape(path, 1, 'missing'), [])

    def test_generation_optional_but_stale_version_not_reported_current(self):
        with tempfile.TemporaryDirectory() as folder:
            app = SimpleNamespace(root=Path(folder))
            data = app.root / 'wszystko/data'
            data.mkdir(parents=True)
            (data / 'mybus-combined.gz').touch()
            (data / 'mybus-combined-info.json').write_text('{"version":123}')
            path = '/wszystko/SchedulesService.svc/CompareScheduleFile'
            self.assertEqual(metadata(app, path, {'nIdWersja': '123'}), '<int>1</int>')
            self.assertEqual(metadata(app, path, {'nIdWersja': '122'}), '<int>0</int>')
            self.assertEqual(metadata(app, path, {'nIdWersja': '123', 'nGeneracja': '2'}), '<int>0</int>')

    def test_lcd_does_not_invent_arrival_or_measured_position(self):
        xml = '<Departures><D r="11 " d="Kępa" t="30000" m="3" n="0"/></Departures>'
        with patch.object(lcd.MKS, 'get', return_value=xml):
            rows = lcd._read(None, 1, True)
        self.assertEqual(rows[0][1], dict(line='11', direction='Kępa', departure='08:20',
                                         arrival=None, realtime=False))

    def test_named_stop_and_blank_line_and_no_coordinates(self):
        app = SimpleNamespace(root=Path('fixture'), now=lambda: datetime(2026, 12, 27, 8, 15))
        stops = [(1, 'Dębica', dict(lat=50.05, lon=21.4))]
        expected = dict(line='11', direction='Kępa', departure='08:20', arrival=None, realtime=False)
        with tempfile.TemporaryDirectory() as folder:
            app.root = Path(folder)
            (app.root / 'data').mkdir()
            (app.root / 'data/mybus-monis.sqlite').touch()
            with patch('mymonis.regional_compat.live_app', return_value=app), \
                    patch.object(lcd, '_stops', return_value=stops), \
                    patch.object(lcd, '_read', return_value=[(30000, expected)]):
                result = lcd.lookup(app, dict(stop='DEBICA', line=''))
                self.assertEqual(result['departures'], [expected])
                self.assertEqual(lcd.lookup(app, dict(stop='Dębica', line='11'))['departures'], [])
                with self.assertRaises(ValueError):
                    lcd.lookup(app, dict(lat='nan', lon='21'))

    def test_arrival_and_departure_cross_midnight_independently(self):
        xml = '<Departures><D r="11" d="Kępa" t="86460" arr="86340"/><D r="11" d="Kępa" t="90120" arr="90060"/></Departures>'
        with patch.object(lcd, 'Compat') as compat:
            compat.return_value.departures.return_value = xml
            rows = lcd._read(None, 1, False)
        self.assertEqual(rows[0][1]['dayOffset'], 1)
        self.assertNotIn('arrivalDayOffset', rows[0][1])
        self.assertEqual(rows[0][1]['arrival'], '23:59')
        self.assertEqual(rows[0][1]['departure'], '00:01')
        self.assertEqual(rows[1][1]['arrivalDayOffset'], 1)
