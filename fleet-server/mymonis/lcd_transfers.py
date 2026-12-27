"""Public departures for an SRG LCD. Uses the active local schedule and live feeds."""
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import closing
from functools import lru_cache
import sqlite3
import threading
import time
from urllib.parse import parse_qs, urlsplit
import xml.etree.ElementTree as ET

from .combined_compat import MKS
from .engine import distance
from .mybus_compat import Compat
from .stop_names import key


CORS = {'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Methods': 'GET, OPTIONS',
        'Access-Control-Allow-Headers': 'Accept, Content-Type', 'Access-Control-Max-Age': '600'}
_POOL = ThreadPoolExecutor(max_workers=6, thread_name_prefix='lcd')
_LOCK = threading.Lock()
_JOBS = {}


@lru_cache(maxsize=6)
def _stops(path, stamp):
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)) as db:
        return [(sid, name, {'lat': lat, 'lon': lon}) for sid, name, lat, lon in
                db.execute('SELECT id,nazwa,lat,lon FROM przystanki WHERE lat IS NOT NULL AND lon IS NOT NULL')]


def _near(stops, point, name):
    hits = []
    for sid, label, coords in stops:
        if point:
            if abs(coords['lat']-point['lat']) > .003 or abs(coords['lon']-point['lon']) > .005:
                continue
            meters = distance(point, coords)
            if meters > 200:
                continue
        else:
            if key(label) != name:
                continue
            meters = 0
        hits.append((meters, sid, coords))
    hits.sort(key=lambda hit: hit[:2])
    if not point and hits and any(distance(hits[0][2], place[2]) > 200 for place in hits):
        return []  # Ambiguous name without coordinates.
    return hits


def _time(seconds):
    return '%02d:%02d' % (seconds//3600 % 24, seconds//60 % 60)


def _read(app, sid, mks):
    params = {'nBusStopId': str(sid), 'nBusStopGroupId': '0'}
    raw = MKS.get('GetTimeTableReal', params) if mks else Compat(app).departures(dict(params, _lcd=True))
    rows = []
    for d in ET.fromstring(raw).findall('D'):
        line = d.get('r','').strip()
        direction = d.get('d','').strip()
        if not (line and direction and d.get('t','').isdigit()):
            continue
        departure = int(d.get('t'))
        arrival = None
        arrival_seconds = None
        realtime = d.get('m') in ('1','2') and d.get('n') not in ('','0',None)
        if not mks:
            # m=2 denotes an online bus. Only report an actual prediction when
            # we have a measured shift. Never infer arrival from departure.
            realtime = d.get('rt') == '1'
            if d.get('arr'):
                arrival_seconds = int(d.get('arr'))
                arrival = _time(arrival_seconds)
        row = {'line': line, 'direction': direction, 'departure': _time(departure),
               'arrival': arrival, 'realtime': realtime}
        if departure >= 86400:
            row['dayOffset'] = departure // 86400
        if arrival_seconds is not None and arrival_seconds >= 86400:
            row['arrivalDayOffset'] = arrival_seconds // 86400
        rows.append((departure, row))
    return rows


def _job(app, sid, mks):
    k = (str(app.root), sid, mks, app.now().date())
    with _LOCK:
        now = time.monotonic()
        for old, (start, task) in list(_JOBS.items()):
            if task.done() and now-start >= 12:
                del _JOBS[old]
        if k not in _JOBS:
            if len(_JOBS) >= 96:
                return None
            _JOBS[k] = (now, _POOL.submit(_read, app, sid, mks))
        return _JOBS[k][1]


def lookup(parent, q):
    name = key(q.get('stop', ''))
    line = key(q.get('line', ''))
    point = None
    if q.get('lat') and q.get('lon'):
        lat, lon = float(q['lat']), float(q['lon'])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError('Coordinates out of range')
        if lat or lon:
            point = {'lat': lat, 'lon': lon}
    if not point and not name:
        raise ValueError('Stop name or coordinates required')
    # No national timetable load for a single LCD. Use an already loaded
    # profile if available. The base app includes local and MPK/PKS departures.
    from .regional_compat import live_app
    app = live_app(parent,'regional')
    db = app.root/'data/mybus-monis.sqlite'
    mks = app.root/'references/mks-current.sqlite'
    local = _near(_stops(db, db.stat().st_mtime_ns), point, name)
    if not point and local:
        point = local[0][2]
        local = _near(_stops(db, db.stat().st_mtime_ns), point, name)
    city = _near(_stops(mks, mks.stat().st_mtime_ns), point, name) if mks.is_file() else []
    tasks = [_job(app, sid, is_city) for hits, is_city in ((local,False), (city,True))
             for _,sid,_ in hits[:6]]
    ready, pending = wait([t for t in tasks if t], timeout=1.6)
    now = parent.now()
    seconds = now.hour*3600 + now.minute*60 + now.second
    unique = {}
    failed = bool(pending or None in tasks)
    for task in ready:
        if task.exception():
            failed = True
            continue
        for dep, row in task.result():
            if dep < seconds or key(row['line']) == line:
                continue
            ident = (dep, row['line'], row['direction'])
            if ident not in unique or row['realtime']:
                unique[ident] = row
    if tasks and failed and not unique:
        return {'departures': [], 'partial': True}
    return {'departures': [unique[k] for k in sorted(unique)[:24]], 'partial': failed}


def serve(handler):
    try:
        query = {k:v[-1] for k,v in parse_qs(urlsplit(handler.path).query, max_num_fields=12).items()}
        data = lookup(handler.server.passenger, query)
    except (ValueError, KeyError):
        return handler.answer(400, {'departures': [], 'error': 'Invalid stop or GPS'}, CORS)
    except (OSError, sqlite3.Error):
        return handler.answer(503, {'departures': [], 'error': 'Timetable unavailable'}, CORS)
    return handler.answer(200, data, CORS)
