"""Opt-in relay for native passenger XML only. Files and metadata stay local."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection, HTTPException
from pathlib import Path
import re
import threading
import time
from urllib.parse import parse_qsl, urlencode
from xml.etree import ElementTree as ET


_PATH = re.compile(r'/mymonis/(?:wszystko|regional|rzeszow|combined|compat)/SchedulesService\.svc/([A-Za-z]+)')
_TRIP = {'nIdPodm', 'nIdKursu', 'nUqTripId', 'nBusStopId', 'cRoute', 'cRouteVariant', 'nNb'}
_METHODS = {
    'GetVehicles': (4, {'VL'}, {'cRouteLst', 'cDirLst', 'cTrackLst', 'cIdLst', 'cNbLst', 'cKrsLst'}),
    'GetTimeTableReal': (12, {'Departures'}, {'nBusStopId', 'nBusStopGroupId', 'nIdPodm'}),
    'GetDepartureInfo': (12, {'D'}, _TRIP),
    'GetRouteVariantWithTransitPoints': (12, {'R'}, _TRIP),
    'GetVehicleTimeTable': (12, {'Schedules'}, _TRIP),
    'GetDispatcherMessages': (12, {'R', 'DispatcherMessages', 'Messages'}, {'nIdPodm'}),
    'GetConnections': (25, {'CC'}, {
        'nLat1', 'nLng1', 'nLat2', 'nLng2', 'cDate', 'cStartHour', 'nMaxTrans',
        'nSearchMode', 'cPrefVehicleFlags', 'cSkipRoutes',
    }),
}
_LIMIT = 12 * 1024 * 1024
_BACKOFF = 15
_lock = threading.Lock()
_slots = threading.BoundedSemaphore(12)
_workers = ThreadPoolExecutor(max_workers=12, thread_name_prefix='mybus-relay')


def _read(target, timeout, roots):
    conn = HTTPConnection('192.168.0.132', 8795, timeout=timeout)
    try:
        conn.request('GET', target, headers={'Accept': 'application/xml'})
        response = conn.getresponse()
        if response.status == 400:
            return None  # An invalid client query does not indicate a node outage.
        if response.status != 200:
            raise ValueError('Passenger service unavailable')
        media = response.getheader('Content-Type', '').split(';', 1)[0].strip().lower()
        size = int(response.getheader('Content-Length', '0'))
        if media not in ('application/xml', 'text/xml') or not 0 < size <= _LIMIT:
            raise ValueError('Unexpected passenger response')
        body = response.read(_LIMIT + 1)
        if len(body) != size or b'<!DOCTYPE' in body or b'<!ENTITY' in body:
            raise ValueError('Invalid passenger payload')
        root = ET.fromstring(body.decode('utf-8-sig'))
        if root.tag.rsplit('}', 1)[-1] not in roots:
            raise ValueError('Unexpected passenger XML')
        return body
    finally:
        conn.close()


def forward(app, handler):
    """Return True only after sending a valid node reply. Otherwise serve locally."""
    if handler.command != 'GET':
        return False
    path, _, query = handler.path.partition('?')
    match = _PATH.fullmatch(path)
    if not match or match[1] not in _METHODS:
        return False
    timeout, roots, allowed = _METHODS[match[1]]
    try:
        flag = Path(getattr(app, 'regional_source_root', app.root)) / 'passenger-forward.enabled'
        if not flag.is_file():
            return False
        params = parse_qsl(query, keep_blank_values=True, max_num_fields=100, errors='strict')
        clean = urlencode([(key, value) for key, value in params if key in allowed])
    except (OSError, ValueError):
        return False
    target = path + ('?' + clean if clean else '')
    with _lock:
        retry = getattr(app, '_passenger_retry', 0)
        if retry > time.monotonic() or not _slots.acquire(blocking=False):
            return False
        if retry:
            app._passenger_retry = float('inf')  # one probe after the pause
    try:
        # A socket timeout applies to each read. Bound the total wait too,
        # including a slow stream and XML validation, without queuing work.
        try:
            job = _workers.submit(_read, target, timeout, roots)
        except RuntimeError:
            _slots.release()
            raise
        job.add_done_callback(lambda future: _slots.release())
        body = job.result(timeout=timeout)
    except (OSError, HTTPException, ValueError, ET.ParseError, RuntimeError):
        with _lock:
            app._passenger_retry = time.monotonic() + _BACKOFF
        return False
    if retry:
        with _lock:
            app._passenger_retry = 0
    if body is None:
        return False
    app.response(handler, 200, body, 'application/xml; charset=utf-8', {'X-MyBus-Node': 'passenger'})
    return True
