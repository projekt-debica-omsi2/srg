"""Offline end-to-end checks for the native myBus map and stop boards."""
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

from engine import Network
import kml_rt
from mybus_compat import Compat
import rzeszow_rt as rt


NOW = datetime(2026, 12, 10, 10, 5, tzinfo=ZoneInfo('Europe/Warsaw'))
TODAY = NOW.date()
TOMORROW = TODAY + timedelta(days=1)


def trip(source, tid, line, day=TODAY, station='Dębica', minutes=(590, 610, 645)):
    """Same three-stop corridor, with GTFS sequence numbers unrelated to row indices."""
    stations = [('Tarnów', 50.007, 20.974), (station, 50.055, 21.409),
                ('Rzeszów Główny', 50.043, 22.006)]
    base = {'PKP': 3000000, 'FLIX': 4000000, 'MPK': 2000000, 'PKS': 5000000}[source]
    route = [dict(id=base + i, name=name, sourceStopId=f'stop-{i}', seq=seq, lat=lat, lon=lon,
                  arrivalMinutes=at - 1, departureMinutes=at, pickup='0', dropOff='0')
             for i, ((name, lat, lon), at, seq) in enumerate(zip(stations, minutes, (0, 7, 25)))]
    return dict(id=source + ':' + tid, source=source, sourceTripId=tid, serviceDates=[day.isoformat()],
                lineId=source + ':' + line.split()[-1], lineNumber=line, direction=stations[-1][0],
                operator={'MPK': 'MPK Rzeszów', 'PKS': 'PKS Rzeszów', 'PKP': 'Intercity',
                          'FLIX': 'FlixBus'}[source], departure=f'{minutes[0] // 60:02}:{minutes[0] % 60:02}',
                arrival=f'{minutes[-1] // 60 % 24:02}:{minutes[-1] % 60:02}', route=route, aliases=[])


def fix(source, tid, number, route, day=TODAY):
    return dict(source=source, tripId=tid, routeId=route, startDate=day.strftime('%Y%m%d'),
                id=rt.ID_BASE[source] + number, number=number, label=str(number),
                lat=50.043, lon=22.006, timestamp=int(NOW.timestamp()), delay=60, predictions={})


class DebicaLiveTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.root / 'data').mkdir()
        http = self.enterContext(patch('urllib.request.urlopen', side_effect=AssertionError('network disabled')))
        self.addCleanup(http.assert_not_called)
        self.fixes = self.enterContext(patch.object(rt, 'vehicles', return_value=[]))
        self.updates = self.enterContext(patch.object(rt, 'predictions', return_value=[]))
        self.rail = self.enterContext(patch.object(rt, 'train_updates', return_value={}))
        self.kml = self.enterContext(patch.object(kml_rt, 'vehicles', return_value=[]))

    def api(self, *trips, now=NOW):
        return Compat(SimpleNamespace(root=self.root, network=Network({'trips': list(trips)}),
                                      now=lambda: now, vehicle_provider=lambda: []))

    def markers(self, api, **filters):
        return ET.fromstring(api.handle('GetVehicles', filters)[1]).findall('V')

    def board(self, api):
        t, = api.app.network.trips
        stop = t['route'][1]
        with closing(sqlite3.connect(self.root / 'data/mybus-monis.sqlite')) as db:
            db.executescript('CREATE TABLE kierunki(numer,war_trasy,opis_tabl);'
                             'CREATE TABLE odjazdy(bus_stop_id,typ_dnia,numer_lini,war_trasy,odjazdy);'
                             'CREATE TABLE kalendarz(td_rj,dt_kal);')
            db.execute('INSERT INTO kierunki VALUES(?,?,?)', (t['lineNumber'], t['_pattern'], t['direction']))
            db.execute('INSERT INTO odjazdy VALUES(?,?,?,?,?)',
                       (stop['id'], 'D', t['lineNumber'], t['_pattern'], f"{stop['departureMinutes'] * 60},"))
            db.execute('INSERT INTO kalendarz VALUES(?,?)', ('D', TODAY.isoformat() + ' 00:00:00'))
            db.commit()
        query = {'nBusStopId': str(stop['id']), '_lcd': True}
        row, = ET.fromstring(api.handle('GetTimeTableReal', query)[1]).findall('D')
        return row

    def test_unfiltered_map_requires_an_actual_debica_stop_service_day_and_forecast(self):
        local = trip('PKP', 'PLK_A', 'IC 123')
        tomorrow = trip('PKP', 'PLK_B', 'IC 124', TOMORROW)
        other = trip('PKP', 'PLK_C', 'IC 125', station='Dębica Wschodnia')
        passes = trip('PKP', 'PLK_D', 'IC 126')
        passes['route'][1].update(pickup='1', dropOff='1')
        no_forecast = trip('PKP', 'PLK_E', 'IC 127')
        alighting = trip('PKP', 'PLK_F', 'IC 128')
        alighting['route'][1]['pickup'] = '1'
        api = self.api(local, tomorrow, other, passes, no_forecast, alighting)
        event = int(NOW.replace(minute=12).timestamp())
        # A stray update for tomorrow's service must not activate it today.
        self.rail.return_value = {(t['sourceTripId'], '20261210'): {7: event}
                                  for t in (local, tomorrow, other, passes, alighting)}
        rows = self.markers(api)
        self.assertCountEqual([v.get('nr') for v in rows], ['IC 123', 'IC 128'])
        for v in rows:
            self.assertEqual((v.get('positionSource'), v.get('vt'), v.get('o')), ('estimated', 'T', '120'))
            self.assertTrue(20.974 < float(v.get('x')) < 21.409)
        outside, = self.markers(api, cRouteLst='IC 125')
        self.assertEqual(outside.get('nr'), 'IC 125')
        self.assertEqual(self.markers(api, cRouteLst='IC 124'), [])

    def test_after_midnight_uses_previous_service_day_and_sequence_zero(self):
        service = trip('PKP', 'PLK_NIGHT', 'IC 201', minutes=(1430, 1455, 1490))
        now = NOW.replace(day=11, hour=0)
        self.rail.return_value = {('PLK_NIGHT', '20261210'): {0: int(NOW.replace(hour=23, minute=51).timestamp())}}
        api = self.api(service, now=now)
        marker, = self.markers(api)
        self.assertEqual((marker.get('nr'), marker.get('o')), ('IC 201', '60'))
        timetable = ET.fromstring(api.handle('GetVehicleTimeTable', {'nIdKursu': marker.get('ik')})[1])
        self.assertEqual(timetable[0].get('name'), 'Dębica')
        self.assertEqual(timetable[0].get('s'), '660')
        self.assertIn('nie GPS', timetable.get('o'))

    def test_measured_kml_marker_obeys_station_filter_and_keeps_real_coordinates(self):
        api = self.api(trip('PKP', 'KML_A', 'KMŁ 41'),
                       trip('PKP', 'KML_B', 'KMŁ 42', station='Bochnia'))
        self.kml.return_value = [(t, fix('KMLR', t['sourceTripId'], number, 'KMŁ'))
                                 for number, t in enumerate(api.app.network.trips, 41)]
        marker, = self.markers(api)
        self.assertEqual((marker.get('nr'), marker.get('vt')), ('KMŁ 41', 'T'))
        self.assertEqual((float(marker.get('y')), float(marker.get('x'))), (50.043, 22.006))
        self.assertNotEqual(marker.get('positionSource'), 'estimated')

    def test_night_shift_needs_unique_current_run_with_identical_stop_order(self):
        old = trip('MPK','2026-12-09_238899','MPK N1',TODAY-timedelta(days=1))
        new = trip('MPK','2026-12-10_234143','MPK N1')
        api = self.api(old,new)
        self.fixes.return_value = [dict(fix('MPK','238899',52,'N1'), startTime='09:50:00')]
        marker, = self.markers(api)
        self.assertNotEqual(marker.get('ik'),'0')
        self.assertEqual(api.app._compatVehicleTrips[marker.get('ik')]['sourceTripId'],new['sourceTripId'])
        self.fixes.return_value[0]['startTime']='09:55:00'
        marker, = self.markers(api)
        self.assertEqual(marker.get('ik'),'0')

    def test_same_mpk_identifier_on_two_days_and_same_pks_identifier_are_distinct(self):
        api = self.api(trip('MPK', '2026-12-10_42', 'MPK 1'),
                       trip('MPK', '2026-12-11_42', 'MPK 2', TOMORROW),
                       trip('PKS', '42', 'PKS 205'))
        self.fixes.return_value = [fix('MPK', '42', 52, '1'), fix('PKS', '42', 73, '205')]
        rows = self.markers(api)
        self.assertCountEqual([(v.get('nr'), v.get('nb')) for v in rows], [('MPK 1', '52'), ('PKS 205', '73')])
        self.assertEqual(self.markers(api, cRouteLst='MPK 2'), [])
        self.fixes.return_value = [dict(fix('MPK', '42', 52, '1'), startDate='')]
        current, = self.markers(api)
        self.assertEqual(current.get('nr'), 'MPK 1')

    def test_unmatched_real_positions_survive_an_old_local_timetable_without_false_variants(self):
        bus = trip('PKS', 'old', 'PKS 205')
        bus['lineId'] = 'PKS:internal-route'
        api = self.api(bus, trip('MPK', '2026-12-10_42', 'MPK 1'))
        self.fixes.return_value = [fix('PKS', 'new', 73, 'internal-route'), fix('MPK', '999', 52, 'N1')]
        rows = self.markers(api)
        self.assertCountEqual([v.get('nr') for v in rows], ['PKS 205', 'MPK N1'])
        for v in rows:
            self.assertEqual((v.get('ik'), v.get('wt')), ('0', ''))
            self.assertEqual((float(v.get('y')), float(v.get('x'))), (50.043, 22.006))
        selected, = self.markers(api, cRouteLst='MPK N1', cDirLst='old-pattern')
        self.assertEqual(selected.get('nb'), '52')
        self.assertFalse(api.app._compatVehicleTrips)

    def test_only_a_trip_update_moves_the_stop_board_without_claiming_gps(self):
        api = self.api(trip('MPK', '2026-12-10_42', 'MPK 1'))
        self.updates.return_value = [
            dict(source='MPK', tripId='42', startDate='20261211', delay=900),
            dict(source='MPK', tripId='42', startDate='20261210', delay=10,
                 predictions={7: int(NOW.replace(minute=12).timestamp())}),
        ]
        departure = self.board(api)
        self.assertEqual((departure.get('t'), departure.get('v'), departure.get('rt')), ('36720', '10:12', '1'))
        self.assertEqual((departure.get('n'), departure.get('m')), ('0', '0'))
        self.assertIn('GTFS-RT', departure.get('vn'))
        self.assertEqual(self.markers(api), [])
        timetable = ET.fromstring(api.handle('GetVehicleTimeTable', {'nIdKursu': departure.get('i')})[1])
        self.assertNotIn('GPS', timetable.get('o'))

    def test_flix_stop_delay_from_previous_utc_day_never_creates_a_bus_marker(self):
        service = trip('FLIX', '1923-1#NAT-00', 'F1923')
        service.update(dayShift=1)
        api = self.api(service)
        self.updates.return_value = [dict(source='FLIX', tripId=service['sourceTripId'], startDate='20261209',
                                          delaysByStop={'stop-1': 348}, delay=500)]
        departure = self.board(api)
        self.assertEqual((departure.get('rt'), departure.get('t')), ('1', '36948'))
        self.assertEqual(self.markers(api), [])
        self.assertEqual(self.markers(api, cRouteLst='F1923'), [])

    def test_another_flix_stop_does_not_change_this_stops_departure(self):
        api = self.api(trip('FLIX', '1923', 'F1923'))
        self.updates.return_value = [dict(source='FLIX', tripId='1923', startDate='20261210',
                                          delaysBySeq={25: 600}, delay=600)]
        departure = self.board(api)
        self.assertEqual((departure.get('rt'), departure.get('t')), ('0', '36600'))


if __name__ == '__main__':
    unittest.main()
