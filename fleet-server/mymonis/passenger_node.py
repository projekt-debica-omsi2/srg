"""Standalone passenger service for the LAN fleet gateway. Python 3.11+."""
import argparse
from contextlib import ExitStack
from functools import partial
from html import escape
from http.client import HTTPConnection, HTTPSConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import IPv4Address
import json
from pathlib import Path
import threading
import time
from urllib.parse import urlsplit

if __package__:
    from .server import PassengerApp, ROOT
    from .auto_updates import attach
else:
    from server import PassengerApp, ROOT
    from auto_updates import attach


BASE = '/mymonis'
FLEET_URL = 'http://192.168.0.138:8790/api/vehicles'
DEFAULT_PEERS = frozenset({'127.0.0.1', '192.168.0.138'})
MAX_FLEET_BYTES = 8 * 1024 * 1024


class FleetProvider:
    """Single shared snapshot for the controller and passenger lookups."""

    def __init__(self, url):
        parsed = urlsplit(url)
        if (parsed.scheme not in ('http', 'https') or not parsed.hostname
                or parsed.username is not None or parsed.password is not None
                or parsed.path != '/api/vehicles' or parsed.query or parsed.fragment):
            raise ValueError('Expected an HTTP(S) URL ending in /api/vehicles without credentials')
        self.connection = HTTPSConnection if parsed.scheme == 'https' else HTTPConnection
        self.host, self.port = parsed.hostname, parsed.port
        self.lock = threading.Lock()
        self.expires = 0
        self.rows = []

    def _fetch(self):
        # A fixed target and path, without redirects, cookies or forwarded headers.
        conn = self.connection(self.host, self.port, timeout=1.5)
        try:
            conn.request('GET', '/api/vehicles', headers={'Accept': 'application/json'})
            response = conn.getresponse()
            if response.status != 200:
                return []
            raw = response.read(MAX_FLEET_BYTES + 1)
            if len(raw) > MAX_FLEET_BYTES:
                return []
            data = json.loads(raw)
            rows = data.get('vehicles') if isinstance(data, dict) else None
            if not isinstance(rows, list):
                return []
            return [row for row in rows if isinstance(row, dict) and row.get('online') is True
                    and row.get('sharing', True) and not row.get('simulation') and not row.get('estimated')
                    and row.get('number') is not None and isinstance(row.get('payload'), dict)]
        finally:
            conn.close()

    def __call__(self):
        with self.lock:
            if time.monotonic() >= self.expires:
                try:
                    self.rows = self._fetch()
                except (OSError, HTTPException, ValueError, RecursionError):
                    self.rows = []
                # Cache failures too, without extending the life of old positions.
                self.expires = time.monotonic() + 5
            return self.rows


def _live_list(app, trip=None, simulations=False):
    # The legacy lite screen otherwise reads the fleet URL directly.
    rows = app.network.vehicles(app.vehicle_provider(), trip)
    return ''.join(
        '<div class="row"><b>Autobus ' + escape(str(v['number'])) + '</b><p>'
        + escape(str(v['direction'])) + '</p><p>Następny: '
        + escape(str(v.get('nextStop') or '-')) + '</p></div>' for v in rows
    ) or '<p>Brak świeżych pozycji autobusów.</p>'


class PassengerNode:
    """Share one catalog between LAN and loopback, including generation swaps."""

    def __init__(self, root, fleet_url=FLEET_URL):
        self.root = Path(root).resolve()
        self.fleet = FleetProvider(fleet_url)
        self.passenger = PassengerApp(root=self.root, base=BASE, feed=fleet_url)

    @property
    def passenger(self):
        return self._passenger

    @passenger.setter
    def passenger(self, app):
        app.vehicle_provider = app.controller_provider = self.fleet
        app.live_list = partial(_live_list, app)
        self._passenger = app


class PassengerServer(ThreadingHTTPServer):
    request_queue_size = 32

    def __init__(self, address, node, peers):
        self.node = node
        self.peers = peers
        super().__init__(address, PassengerHandler)

    def verify_request(self, request, client_address):
        # Applied before dispatch, including health checks. Never trust a proxy header.
        return client_address[0] in self.peers


class PassengerHandler(BaseHTTPRequestHandler):
    timeout = 30
    server_version = 'Passenger'
    sys_version = ''

    def log_message(self, *args):
        pass

    def send_response(self, code, message=None):
        self.started = True
        super().send_response(code, message)

    def do_GET(self):
        self.started = False
        path = self.path.partition('?')[0]
        if path == '/healthz':
            body = b'{"ok":true}'
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if (not (path == BASE or path.startswith(BASE + '/')) or '%' in path or '\\' in path
                or any(part in ('.', '..') for part in path.split('/'))):
            self.send_error(404)
            return
        try:
            # Use PassengerApp's dispatcher without its optional per-request query log.
            if not self.server.node.passenger._handle(self) and not self.started:
                self.send_error(404)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError):
            self.close_connection = True
        except Exception:
            if not self.started:
                self.send_error(503, 'Passenger service unavailable')
            self.close_connection = True


def arguments(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', type=IPv4Address, default='192.168.0.132')
    parser.add_argument('--port', type=int, default=8795)
    parser.add_argument('--allow', metavar='IP', type=IPv4Address, action='append', default=[])
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--fleet-url', default=FLEET_URL)
    parser.add_argument('--mirror', action='store_true',help='Use signed snapshots from the fleet server')
    parser.add_argument('--updates', nargs='?', metavar='DIR', type=Path, const=Path('passenger-updates'),
                        help='Enable timetable updates. Relative paths are resolved under --root.')
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error('Invalid TCP port')
    if args.updates is not None:
        args.updates = (args.root / args.updates).resolve()
        if args.updates == args.root.resolve():
            parser.error('Use a separate directory for update state')
    return args


def main(argv=None):
    args = arguments(argv)
    if args.mirror:
        if args.updates is not None:
            raise ValueError('Choose a mirror or local updates')
        if __package__:from . import node_sync
        else:import node_sync
        root = args.root.resolve()
        node = PassengerNode(node_sync.bootstrap(root,args.fleet_url), args.fleet_url)
        node.passenger.regional_source_root = root
        node_sync.attach_mirror(node,root,args.fleet_url)
    else:
        node = PassengerNode(args.root, args.fleet_url)
    peers = DEFAULT_PEERS.union(map(str, args.allow))
    with ExitStack() as stack:
        server = stack.enter_context(PassengerServer((str(args.host), args.port), node, peers))
        local = None
        if str(args.host) not in ('127.0.0.1', '0.0.0.0'):
            local = stack.enter_context(PassengerServer(('127.0.0.1', args.port), node, peers))
        if args.updates is not None:
            worker = attach(node, node.root, args.updates)
            stack.callback(worker.stop.set)
        if local is not None:
            threading.Thread(target=local.serve_forever, name='passenger-local', daemon=True).start()
            stack.callback(local.shutdown)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
