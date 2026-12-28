"""Local synthetic passenger requests. No listeners or upstream connections."""
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import passenger_node as pn


def controller(number='052', **overrides):
    row = dict(number=number, sharing=True, online=True, gpsFresh=True,
               payload={'direction': 'Dębica', 'lat': 50.05, 'lon': 21.4})
    row.update(overrides)
    return row


def mock_fleet(provider, rows):
    provider.connection = Mock()
    conn = provider.connection.return_value
    response = conn.getresponse.return_value
    response.status = 200
    response.read.return_value = json.dumps({'vehicles': rows}).encode()
    return conn


class FleetTests(unittest.TestCase):
    def test_cache_filters_estimates_and_expires_on_failure(self):
        provider = pn.FleetProvider(pn.FLEET_URL)
        conn = mock_fleet(provider, [controller(), controller('SIM-1', simulation=True),
                                    controller('053', estimated=True), controller('054', online=False),
                                    controller('055', sharing=False), controller('056', payload=None),
                                    None, 'invalid'])
        with patch.object(pn.time, 'monotonic', return_value=100) as clock:
            self.assertEqual(provider(), [controller()])
            clock.return_value = 104.9
            self.assertEqual(provider(), [controller()])
            provider.connection.assert_called_once_with('192.168.0.138', 8790, timeout=1.5)
            conn.request.assert_called_once_with('GET', '/api/vehicles', headers={'Accept': 'application/json'})
            conn.getresponse.side_effect = TimeoutError()
            clock.return_value = 105
            self.assertEqual(provider(), [])
            self.assertEqual(provider(), [])
            self.assertEqual(conn.close.call_count, 2)

    def test_invalid_fleet_urls_and_invalid_data(self):
        for url in ('file:///other', 'http://example/admin', 'http://example/api/vehicles?admin=1',
                    'http://user@example/api/vehicles'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                pn.FleetProvider(url)
        for result in (b'{', b'{"vehicles":{}}', b'[]', b'{"vehicles":[]}', b'x' * 81):
            provider = pn.FleetProvider(pn.FLEET_URL)
            conn = mock_fleet(provider, [])
            conn.getresponse.return_value.read.return_value = result
            with patch.object(pn, 'MAX_FLEET_BYTES', 80):
                self.assertEqual(provider(), [])
                conn.getresponse.return_value.read.assert_called_once_with(81)

    def test_redirect_is_not_followed(self):
        provider = pn.FleetProvider(pn.FLEET_URL)
        conn = mock_fleet(provider, [controller()])
        conn.getresponse.return_value.status = 302
        self.assertEqual(provider(), [])
        conn.getresponse.return_value.read.assert_not_called()
        conn.close.assert_called_once()


class Request:
    def __init__(self, path, headers=''):
        self.data = io.BytesIO(('GET ' + path + ' HTTP/1.0\r\n' + headers + '\r\n').encode())
        self.output = bytearray()

    def settimeout(self, seconds):
        pass

    def makefile(self, mode, buffering):
        return self.data

    def sendall(self, data):
        self.output.extend(data)


class PassengerNodeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.root / 'data').mkdir()
        (self.root / 'data/schedules.json').write_text('{"trips":[]}')
        self.node = pn.PassengerNode(self.root)
        self.conn = mock_fleet(self.node.fleet, [controller(), controller('SIM-1', simulation=True)])

    def get(self, path, headers=''):
        sock = Request(path, headers)
        pn.PassengerHandler(sock, ('127.0.0.1', 1234), SimpleNamespace(node=self.node))
        header, body = bytes(sock.output).split(b'\r\n\r\n', 1)
        return int(header.split()[1]), header, body

    def test_gate_allows_exact_socket_peers_only(self):
        server = SimpleNamespace(peers=pn.DEFAULT_PEERS)
        for ip in ('127.0.0.1', '192.168.0.138', '192.168.0.139', '127.0.0.2', '8.8.8.8'):
            allowed = pn.PassengerServer.verify_request(server, None, (ip, 1234))
            self.assertEqual(allowed, ip in ('127.0.0.1', '192.168.0.138'))

    def test_health_is_local_and_non_passenger_routes_are_closed(self):
        status, _, body = self.get('/healthz')
        self.assertEqual((status, json.loads(body)), (200, {'ok': True}))
        for path in ('/', '/api/vehicles', '/api/admin', '/assets/secrets', '/mymoniscopy/',
                     '/mymonis/../api/vehicles', '/mymonis/%2e%2e/data/schedules.json',
                     'http://example/mymonis/'):
            with self.subTest(path=path):
                self.assertEqual(self.get(path)[0], 404)
        self.conn.request.assert_not_called()

    def test_native_ping_and_partial_download_preserve_protocol(self):
        path = '/mymonis/combined/SchedulesService.svc/'
        self.assertEqual(self.get(path + 'PingService')[2], b'<int>30</int>')
        (self.root / 'data/mybus-combined.gz').write_bytes(b'0123456789')
        status, header, body = self.get(path + 'GetScheduleFile', 'Range: bytes=3-5\r\n')
        self.assertEqual((status, body), (206, b'345'))
        self.assertIn(b'Content-Range: bytes 3-5/10', header)
        self.assertIn(b'ETag:', header)
        self.conn.request.assert_not_called()

    def test_catalog_swap_keeps_shared_filtered_provider_and_lite_view(self):
        before = self.node.passenger
        self.assertEqual(before.controller_provider(), [controller()])
        self.node.passenger = pn.PassengerApp(root=self.root, base=pn.BASE)
        app = self.node.passenger
        self.assertIs(app.vehicle_provider, before.controller_provider)
        self.assertIs(app.controller_provider, before.vehicle_provider)
        self.assertIn('Autobus 052', app.live_list())
        status, _, body = self.get('/mymonis/api/vehicles?simulations=1')
        self.assertEqual(status, 200)
        self.assertEqual([v['id'] for v in json.loads(body)['vehicles']], ['bus:052'])
        self.assertNotIn(b'payload', body)
        self.conn.request.assert_called_once()

    def test_cli_updates_are_explicit_and_use_distinct_storage(self):
        options = ['--host', '127.0.0.1', '--root', str(self.root), '--allow', '192.168.0.140']
        with patch.object(pn, 'PassengerServer') as server, patch.object(pn, 'attach') as attach:
            pn.main(options)
            attach.assert_not_called()
            address, node, peers = server.call_args.args
            self.assertEqual(address, ('127.0.0.1', 8795))
            self.assertEqual(peers, pn.DEFAULT_PEERS | {'192.168.0.140'})
            self.assertIsInstance(node, pn.PassengerNode)
            pn.main(options + ['--updates'])
            attach.assert_called_once_with(server.call_args.args[1], self.root.resolve(),
                                           (self.root / 'passenger-updates').resolve())
            attach.return_value.stop.set.assert_called_once()


if __name__ == '__main__':
    unittest.main()
