"""Synthetic, offline GTFS and GTFS-Realtime fixtures for the regional map."""
from datetime import date
from email.utils import formatdate
import io
from pathlib import Path
import struct
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zipfile

from import_bus_gtfs import import_feed
import rzeszow_rt as rt


NOW = 1_798_500_000
DAY = '20261210'
TOMORROW = '20261211'


def varint(number):
    number &= (1 << 64) - 1
    result = bytearray()
    while number > 127:
        result.append((number & 127) | 128)
        number >>= 7
    result.append(number)
    return bytes(result)


def field(key, value):
    if isinstance(value, int):
        return varint(key << 3) + varint(value)
    if isinstance(value, float):
        return varint(key << 3 | 5) + struct.pack('<f', value)
    if isinstance(value, str):
        value = value.encode()
    return varint(key << 3 | 2) + varint(len(value)) + value


def feed(*entities, timestamp=NOW):
    header = field(1, '2.0') + field(3, timestamp)
    return field(1, header) + b''.join(field(2, e) for e in entities)


def reply(data, server_time):
    response = io.BytesIO(data)
    response.headers = {'Date': formatdate(server_time, usegmt=True)}
    return response


def descriptor(day):
    return field(1, '42') + field(5, '102') + (field(3, day) if day else b'')


def vehicle(day=DAY, lat=50.05, lon=21.4, label='RE-052', number='', timestamp=None):
    item = field(1, descriptor(day)) + field(2, field(1, lat) + field(2, lon))
    if timestamp is not None:
        item += field(5, timestamp)
    item += field(8, field(1, number) + field(2, label))
    return field(1, 'vehicle-' + label) + field(4, item)


def update(day=DAY, delay=-35, timestamp=NOW):
    item = field(1, descriptor(day)) + field(4, timestamp)
    for seq, seconds in [(7, delay), (25, 90)]:
        event = field(1, seconds) + field(2, NOW + seq * 60 + seconds)
        item += field(2, field(1, seq) + field(3, event))
    return field(1, 'trip-' + day) + field(3, item)


class RegionalRealtimeTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(rt.time, 'time', return_value=NOW))
        for state in (rt._cache, rt._pending, rt._retry):
            self.enterContext(patch.dict(state, {}, clear=True))
        self.http = self.enterContext(patch.object(rt.urllib.request, 'urlopen',
                                                   side_effect=AssertionError('offline test')))

    def test_merge_uses_start_date_sequence_and_first_signed_delay(self):
        message = feed(update(TOMORROW, 150), vehicle(), update(), vehicle(TOMORROW))
        first, second = rt.parse(message, 'MPK')
        self.assertEqual((first['tripId'], first['startDate'], first['routeId']), ('42', DAY, '102'))
        self.assertEqual((first['number'], first['id']), (52, 70_000_052))
        self.assertEqual((first['delay'], second['delay']), (-35, 150))
        self.assertEqual(first['predictions'], {7: NOW + 385, 25: NOW + 1590})
        self.assertEqual(second['startDate'], TOMORROW)
        unmatched, = rt.parse(feed(vehicle(), update(TOMORROW)), 'PKS')
        self.assertIsNone(unmatched['delay'])
        ambiguous, = rt.parse(feed(vehicle(''), update(), update(TOMORROW)), 'MPK')
        self.assertEqual(ambiguous['predictions'], {})
        unique, = rt.parse(feed(vehicle(''), update()), 'MPK')
        self.assertEqual((unique['startDate'], unique['delay']), (DAY, -35))

    def test_trip_update_only_supplies_a_prediction_but_never_a_position(self):
        message = feed(update())
        self.assertEqual(rt.parse(message, 'MPK'), [])
        self.http.side_effect = lambda *a, **k: io.BytesIO(message)
        self.assertEqual(rt.vehicles(sources={'MPK'}), [])
        prediction, = rt.predictions({'MPK'})
        self.assertEqual((prediction['source'], prediction['tripId'], prediction['startDate']),
                         ('MPK', '42', DAY))
        self.assertEqual(prediction['predictions'][7], NOW + 385)
        self.assertTrue({'number', 'lat', 'lon', 'id'}.isdisjoint(prediction))
        self.assertEqual(rt.predictions({'PKS'}), [])
        self.http.assert_called_once()
        with patch.object(rt.time, 'time', return_value=NOW + rt.MAX_AGE + 1):
            self.assertEqual(rt.predictions({'MPK'}), [])

    def test_invalid_fixes_and_labels_do_not_discard_the_rest_of_the_feed(self):
        message = feed(vehicle(lat=float('nan')), vehicle(lon=float('inf')),
                       vehicle(lat=91.0), vehicle(lon=-181.0), vehicle(lat=0.0, lon=0.0),
                       vehicle(label='bus²'), vehicle(label='99999999999999'),
                       vehicle(day='20260231'), vehicle(label='bus', number='053'))
        good, = rt.parse(message, 'PKS')
        self.assertEqual((good['number'], good['label']), (53, 'bus'))

    def test_stale_header_and_stale_individual_observations(self):
        old = NOW - rt.MAX_AGE - 1
        self.assertEqual(rt.parse(feed(vehicle(timestamp=NOW), timestamp=old), 'MPK'), [])
        self.assertEqual(rt.parse(feed(vehicle(timestamp=old)), 'MPK'), [])
        position, = rt.parse(feed(vehicle(), update(timestamp=old)), 'MPK')
        self.assertIsNone(position['delay'])
        self.assertEqual(position['timestamp'], NOW)

    def test_independent_kml_bus_feed_rejects_stale_predictions_only(self):
        self.http.side_effect = lambda request, **kw: io.BytesIO(
            feed(vehicle()) if request.full_url == rt.FEEDS['KMLB'] else feed(update(), timestamp=NOW - 400))
        position, = rt.vehicles(sources={'KMLB'})
        self.assertEqual(position['number'], 52)
        self.assertIsNone(position['delay'])
        self.assertEqual(rt.predictions({'KMLB'}), [])

    def test_https_clock_is_bounded_and_reused_for_cached_positions_and_updates(self):
        ahead = NOW + 270
        self.assertEqual(rt.feed_clock(reply(b'', ahead), NOW), ahead)
        self.assertEqual(rt.feed_clock(reply(b'', NOW + 901), NOW), NOW)
        invalid = io.BytesIO()
        invalid.headers = {'Date': 'invalid'}
        self.assertEqual(rt.feed_clock(invalid, NOW), NOW)
        self.http.side_effect = [reply(feed(vehicle(timestamp=ahead), update(timestamp=ahead),
                                            timestamp=ahead), ahead)]
        measured, = rt.vehicles(sources={'MPK'})
        self.assertEqual(measured['timestamp'], ahead)
        self.assertEqual(measured['delaysBySeq'], {7: -35, 25: 90})
        with patch.object(rt.time, 'time', return_value=NOW + 10):
            self.assertEqual(rt.vehicles(sources={'MPK'}), [measured])
            self.assertEqual(len(rt.predictions({'MPK'})), 1)
        self.http.assert_called_once()

    def test_train_clock_drift_does_not_hide_recent_updates_or_extend_their_age(self):
        ahead = NOW + 270
        item = feed(update(timestamp=ahead), timestamp=ahead)
        self.http.side_effect = [reply(item, ahead)]
        rt.train_updates()
        rt._pending['PKP'].result(timeout=3)
        self.assertIn(('42', DAY), rt.train_updates())
        with patch.object(rt.time, 'time', return_value=NOW + 121):
            self.assertEqual(rt.train_updates(ttl=300), {})
        self.http.assert_called_once()

    def test_flix_is_opt_in_and_supports_per_stop_delays_without_gps(self):
        def stop(seq, name, event):
            return field(2, field(1, seq) + field(4, name) + field(3, event))

        trip = (field(1, descriptor(DAY)) + stop(1, 'uuid-a', field(1, 348))
                + stop(3, 'uuid-b', field(1, 0) + field(2, NOW + 3600))
                + stop(4, 'uuid-a', field(1, -60)))
        # A stray position in a TripUpdates-only channel must not create a marker.
        data = feed(field(1, 'bus') + field(3, trip), vehicle())
        self.http.side_effect = [reply(data, NOW)]
        with patch.dict(rt.FEEDS, {'FLIX': rt.FLIX_URL}, clear=True):
            self.assertEqual(rt.vehicles(), [])
            self.http.assert_not_called()
            self.assertEqual(rt.vehicles(sources={'FLIX'}), [])
            prediction, = rt.predictions({'FLIX'})
            self.assertEqual(rt.predictions(), [])
        self.assertEqual(prediction['delay'], 348)
        self.assertEqual(prediction['delaysBySeq'], {1: 348, 3: 0, 4: -60})
        self.assertEqual(prediction['delaysByStop'], {'uuid-b': 0})
        self.assertEqual(prediction['predictionsByStop'], {'uuid-b': NOW + 3600})
        self.http.assert_called_once()

    def test_national_refresh_is_single_flight_and_does_not_hold_up_callers(self):
        entered, release = threading.Event(), threading.Event()

        def delayed(*args, **kwargs):
            entered.set()
            release.wait(3)
            return io.BytesIO(feed(update()))

        self.http.side_effect = delayed
        previous = {('old', DAY): {1: NOW}}
        rt._cache['PKP'] = (NOW - 20, previous)
        try:
            start = time.monotonic()
            self.assertIs(rt.train_updates(), previous)
            self.assertTrue(entered.wait(1))
            for _ in range(100):
                self.assertIs(rt.train_updates(), previous)
            self.assertLess(time.monotonic() - start, 1.5)
            self.http.assert_called_once()
        finally:
            release.set()
            rt._pending['PKP'].result(timeout=3)
        self.assertEqual(rt.train_updates()[('42', DAY)][7], NOW + 385)

    def test_expired_train_updates_are_not_kept_after_an_error(self):
        self.http.side_effect = OSError('offline')
        rt._cache['PKP'] = (NOW - 121, {('old', DAY): {1: NOW}})
        self.assertEqual(rt.train_updates(), {})
        rt._pending['PKP'].result(timeout=3)
        self.assertEqual(rt.train_updates(), {})
        self.http.assert_called_once()


class RegionalImportTests(unittest.TestCase):
    def test_preserves_nonconsecutive_sequence_numbers_and_daily_trip_identity(self):
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / 'region.zip'
            with zipfile.ZipFile(archive, 'w') as gtfs:
                gtfs.writestr('stops.txt', 'stop_id,stop_name,stop_lat,stop_lon\n1,A,50,21\n2,B,50,22\n')
                gtfs.writestr('routes.txt', 'route_id,route_short_name\nr,102\n')
                gtfs.writestr('calendar_dates.txt',
                              'service_id,date,exception_type\na,20261210,1\nb,20261211,1\n')
                gtfs.writestr('trips.txt', 'trip_id,route_id,service_id\n2026-12-10_42,r,a\n2026-12-11_42,r,b\n')
                gtfs.writestr('stop_times.txt', 'trip_id,stop_id,stop_sequence,departure_time,arrival_time\n' +
                              ''.join(f'2026-12-{day}_42,{stop},{seq},10:00:00,10:00:00\n'
                                      for day in (10, 11) for stop, seq in [(2, 25), (1, 7)]))
            imported = import_feed(archive, 'MPK', 2_000_000, date(2026, 12, 10))
        self.assertEqual([trip['serviceDates'] for trip in imported['trips']],
                         [['2026-12-10'], ['2026-12-11']])
        for trip in imported['trips']:
            self.assertEqual(rt.trip_key(trip), ('MPK', '42'))
            self.assertEqual([s['seq'] for s in trip['route']], [7, 25])


if __name__ == '__main__':
    unittest.main()
