"""Cold start, bounded network waits and cache isolation. No external traffic."""
import io
import json
import sqlite3
import tempfile
import threading
import time
import unittest
import xml.etree.ElementTree as ET
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import combined_compat as combined
import regional_compat as regional
import rzeszow_rt as rt
from server import PassengerApp


class FirstScreen(unittest.TestCase):
    def setUp(self):
        self.app = PassengerApp(now=lambda: datetime(2026, 12, 1, 4))
        self.http = self.enterContext(patch('urllib.request.urlopen', side_effect=OSError('offline')))
        self.mks = combined.MksService()
        self.enterContext(patch.object(combined, 'MKS', self.mks))

    def test_map_returns_controller_while_mks_is_slow_then_uses_shared_snapshot(self):
        api = combined.Combined(self.app)
        first, release = threading.Event(), threading.Event()

        def delayed(req, **kw):
            if 'PingService' in req.full_url:
                return io.BytesIO(b'<int>60</int>')
            first.set()
            release.wait(4)
            return io.BytesIO(b'<VL><V nr="2" nb="10"/><V nr="3" nb="11"/></VL>')

        self.http.side_effect = delayed
        self.app.vehicle_provider = lambda: [
            dict(number=777, online=True, payload=dict(direction='Bez kursu', lat=50., lon=21.))]
        try:
            start = time.monotonic()
            result = ET.fromstring(api.handle('GetVehicles', {})[1])
            self.assertLess(time.monotonic() - start, 1.5)
            self.assertTrue(first.is_set())
            self.assertEqual([v.get('nb') for v in result], ['777'])
            key, job = next(iter(self.mks.pending.items()))
            self.assertIs(self.mks.start('GetVehicles', dict(key[1])), job)
        finally:
            release.set()
            for job in self.mks.pending.values():
                job.result(2)
        result = ET.fromstring(api.handle('GetVehicles', {'cRouteLst': '2'})[1])
        self.assertEqual([v.get('nb') for v in result], ['10'])
        self.assertEqual(self.http.call_count, 2)

    def test_expired_fleet_fetch_does_not_hide_mks(self):
        release = threading.Event()
        self.app.vehicle_provider = lambda: release.wait(4) and []
        api = combined.Combined(self.app)
        with patch.object(self.mks, 'get', return_value=b'<VL><V nr="2" nb="10"/></VL>'):
            try:
                start = time.monotonic()
                result = ET.fromstring(api.handle('GetVehicles', {})[1])
                self.assertLess(time.monotonic() - start, 1.5)
                self.assertEqual([v.get('nb') for v in result], ['10'])
            finally:
                release.set()
                self.app._fleetRead[1].result(2)

    def test_city_refresh_does_not_block_repeated_polls_or_extend_fix_age(self):
        release = threading.Event()
        now = int(time.time())
        fix = dict(source='MPK', tripId='known', startDate='', timestamp=now)
        self.http.side_effect = lambda *a, **k: release.wait(4) and io.BytesIO()
        with patch.dict(rt._cache, {'MPK': (now - 20, [fix], [], 0)}, clear=True), \
                patch.dict(rt._pending, {}, clear=True), patch.dict(rt._retry, {}, clear=True):
            try:
                start = time.monotonic()
                for _ in range(10):
                    self.assertEqual(rt.vehicles(sources={'MPK'})[0]['tripId'], 'known')
                self.assertLess(time.monotonic() - start, 1)
                with patch.object(rt.time, 'time', return_value=now + rt.MAX_AGE + 1):
                    self.assertEqual(rt.vehicles(sources={'MPK'}), [])
            finally:
                release.set()
                rt._pending['MPK'].result(2)
            self.http.assert_called_once()

    def test_mks_disconnect_uses_local_timetable_without_claiming_live_vehicle(self):
        api = combined.Combined(self.app)
        result = ET.fromstring(api.handle('GetTimeTableReal', {'nBusStopId': '27'})[1])
        self.assertTrue(result.findall('D'))
        self.assertTrue(all(d.get('n') == '0' and d.get('vn') == 'wg rozkładu'
                            for d in result.findall('D')))

    def test_cold_board_reads_active_national_sqlite_and_retains_detail_after_loading(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.app.regional_source_root = root
        (root / 'wszystko-active.json').write_text('{"directory":"wszystko-live"}')
        data = root / 'wszystko-live/data'
        data.mkdir(parents=True)
        for name, value in [('mybus-combined-info', {'version': 4}), ('schedules', {'trips': []}),
                            ('original-departures', {'stops': []})]:
            (data / (name + '.json')).write_text(json.dumps(value))
        with closing(sqlite3.connect(data / 'mybus-combined.sqlite')) as db:
            db.execute('CREATE TABLE SRG_STOP_LINKS(monis_id,mks_id)')
        with closing(sqlite3.connect(data / 'mybus-monis-server.sqlite')) as db:
            db.executescript("""
                CREATE TABLE kierunki(numer,war_trasy,opis_tabl,transport);
                CREATE TABLE odjazdy(bus_stop_id,typ_dnia,numer_lini,war_trasy,odjazdy);
                CREATE TABLE kalendarz(td_rj,dt_kal);
                INSERT INTO kalendarz VALUES('D','2026-12-01 00:00:00');
                INSERT INTO kierunki VALUES('IC 12','abc','Krakow','T');
                INSERT INTO odjazdy VALUES(3000001,'D','IC 12','abc','19000,,25000,');
            """)
        query = {'nBusStopId': '13000001'}
        release = threading.Event()
        with patch.object(regional, 'compact_trips', side_effect=lambda *a: release.wait(4) and []):
            try:
                start = time.monotonic()
                result = ET.fromstring(regional.handle_all(self.app, 'GetTimeTableReal', query)[1])
                self.assertLess(time.monotonic() - start, 1.5)
                rows = result.findall('D')
                self.assertEqual([r.get('t') for r in rows], ['19000', '25000'])
                self.assertTrue(all(d.get('p') == 'T' and d.get('n') == '0' for d in rows))
            finally:
                release.set()
                self.app._profile_jobs['wszystko'][1].join(2)
        self.assertTrue(hasattr(self.app, '_wszystkoApp'))
        info = {'nUqTripId': rows[0].get('i')}
        detail = ET.fromstring(regional.handle_all(self.app, 'GetDepartureInfo', info)[1])
        self.assertEqual(detail.attrib, rows[0].attrib)
        self.http.assert_not_called()


if __name__ == '__main__':
    unittest.main()
