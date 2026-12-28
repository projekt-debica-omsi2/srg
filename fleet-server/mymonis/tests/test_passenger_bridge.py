"""Synthetic fleet gateway tests. No network connections or live schedules."""
from concurrent.futures import Future
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

import passenger_bridge as bridge


PREFIX = '/mymonis/wszystko/SchedulesService.svc/'


class PassengerBridgeTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.app = SimpleNamespace(root=root, response=Mock())
        self.flag = root / 'passenger-forward.enabled'
        self.flag.touch()
        self.connection = self.enterContext(patch.object(bridge, 'HTTPConnection'))
        self.conn = self.connection.return_value
        self.reply = self.conn.getresponse.return_value
        self.prepare()

    def prepare(self, body=b'<VL/>', media='application/xml; charset=utf-8', status=200, length=None):
        headers = {'Content-Type': media, 'Content-Length': str(len(body) if length is None else length)}
        self.reply.status = status
        self.reply.getheader.side_effect = headers.get
        self.reply.read.return_value = body

    def request(self, path=PREFIX + 'GetVehicles', command='GET'):
        handler = SimpleNamespace(path=path, command=command,
                                  headers={'Cookie': 'private', 'Authorization': 'private',
                                           'Host': 'other.invalid', 'X-MyBus-Node': 'local'})
        return bridge.forward(self.app, handler)

    def test_flag_is_required_at_canonical_root_even_after_catalog_swap(self):
        self.app.regional_source_root = self.app.root / 'canonical'
        self.assertFalse(self.request())
        self.connection.assert_not_called()
        self.app.regional_source_root.mkdir()
        marker = self.app.regional_source_root / self.flag.name
        marker.touch()
        self.assertTrue(self.request())
        marker.unlink()
        self.assertFalse(self.request())
        self.connection.assert_called_once()

    def test_downloads_and_non_native_requests_never_leave_the_gateway(self):
        for path in (PREFIX + 'GetScheduleFile', PREFIX + 'CompareScheduleFile?nIdWersja=1',
                     PREFIX + 'PingService', PREFIX + 'Unknown', PREFIX + 'GetVehicles/extra',
                     PREFIX + '../GetVehicles', 'http://other.invalid' + PREFIX + 'GetVehicles',
                     '/mymonis/other/SchedulesService.svc/GetVehicles', '/mymonis/api/vehicles',
                     '/api/vehicles', '/healthz'):
            with self.subTest(path=path):
                self.assertFalse(self.request(path))
        self.assertFalse(self.request(command='POST'))
        self.connection.assert_not_called()
        self.app.response.assert_not_called()

    def test_only_allowed_query_and_validated_xml_are_relayed(self):
        body = '<VL><V nr="Dębica"/></VL>'.encode()
        self.prepare(body)
        path = (PREFIX + 'GetVehicles?cRouteLst=MPK+2%2CMONIS&cDirLst=MONIS%3Aa&cNbLst='
                '&token=private&host=other.invalid&url=file%3A%2F%2Fprivate&%5Fsingle=1')
        self.assertTrue(self.request(path))
        self.connection.assert_called_once_with('192.168.0.132', 8795, timeout=4)
        method, target = self.conn.request.call_args.args
        self.assertEqual((method, urlsplit(target).path), ('GET', PREFIX + 'GetVehicles'))
        self.assertEqual(parse_qs(urlsplit(target).query, keep_blank_values=True),
                         {'cRouteLst': ['MPK 2,MONIS'], 'cDirLst': ['MONIS:a'], 'cNbLst': ['']})
        self.assertEqual(self.conn.request.call_args.kwargs, {'headers': {'Accept': 'application/xml'}})
        self.assertEqual(self.app.response.call_args.args[1:],
                         (200, body, 'application/xml; charset=utf-8', {'X-MyBus-Node': 'passenger'}))
        self.conn.close.assert_called_once()

    def test_native_profiles_and_method_timeouts(self):
        for profile in ('regional', 'rzeszow', 'combined', 'compat', 'wszystko'):
            prefix = f'/mymonis/{profile}/SchedulesService.svc/'
            for method, root in (('GetTimeTableReal', 'Departures'), ('GetDepartureInfo', 'D'),
                                 ('GetVehicleTimeTable', 'Schedules'), ('GetConnections', 'CC'),
                                 ('GetRouteVariantWithTransitPoints', 'R'), ('GetDispatcherMessages', 'R')):
                with self.subTest(profile=profile, method=method):
                    self.prepare(f'<{root}/>'.encode(), 'text/xml')
                    self.assertTrue(self.request(prefix + method))
                    self.assertEqual(self.connection.call_args.kwargs['timeout'],
                                     25 if method == 'GetConnections' else 12)

    def test_invalid_or_incomplete_responses_are_discarded_before_sending(self):
        for options in (dict(status=302), dict(status=503), dict(media='text/html'), dict(body=b''),
                        dict(body=b'<VL>'), dict(body=b'<html/>'), dict(length=7),
                        dict(body=b'<!DOCTYPE VL><VL/>'), dict(body=b'<VL>\xff</VL>'),
                        dict(length=bridge._LIMIT + 1)):
            with self.subTest(options=options):
                self.app._passenger_retry = 0
                self.prepare(**options)
                self.assertFalse(self.request())
        self.app.response.assert_not_called()

    def test_failure_falls_back_locally_then_one_probe_restores_relay(self):
        self.conn.getresponse.side_effect = [OSError('offline'), self.reply, self.reply]
        with patch.object(bridge.time, 'monotonic', return_value=100) as clock:
            self.assertFalse(self.request())
            clock.return_value = 114.9
            self.assertFalse(self.request())
            self.connection.assert_called_once()
            self.app.response.assert_not_called()
            clock.return_value = 115
            self.assertTrue(self.request())
            self.assertTrue(self.request())
        self.assertEqual(self.connection.call_count, 3)
        self.assertEqual(self.app.response.call_count, 2)

    def test_saturated_or_slow_worker_never_blocks_another_request(self):
        with patch.object(bridge, '_slots', threading.Semaphore(0)):
            self.assertFalse(self.request())
        job = Future()
        try:
            with patch.object(bridge._workers, 'submit', return_value=job), \
                    patch.object(job, 'result', side_effect=TimeoutError()) as result:
                self.assertFalse(self.request())
                result.assert_called_once_with(timeout=4)
        finally:
            job.set_result(None)
        self.connection.assert_not_called()
        self.app.response.assert_not_called()

    def test_bad_client_query_does_not_disable_node_for_everybody(self):
        self.prepare(status=400)
        self.assertFalse(self.request())
        self.prepare()
        self.assertTrue(self.request())
        self.app.response.assert_called_once()


if __name__ == '__main__':
    unittest.main()
