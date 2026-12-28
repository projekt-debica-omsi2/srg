"""Bounded-memory native timetable downloads, including safe HTTP resume."""
import hashlib
import json
import os
import re
import struct
from pathlib import Path


def schedule_file(app, path):
    roots = {
        '/compat/SchedulesService.svc/GetScheduleFile': (None, 'monis'),
        '/combined/SchedulesService.svc/GetScheduleFile': (None, 'combined'),
        '/regional/SchedulesService.svc/GetScheduleFile': ('regional', 'combined'),
        '/rzeszow/SchedulesService.svc/GetScheduleFile': ('regional', 'monis'),
        '/wszystko/SchedulesService.svc/GetScheduleFile': ('wszystko', 'combined'),
    }
    entry = roots.get(path)
    if entry is None:
        return None
    profile, kind = entry
    root = Path(app.root)
    if profile:
        canonical = Path(getattr(app, 'regional_source_root', app.root)).resolve()
        root = canonical / profile
        pointer = canonical / (profile + '-active.json')
        if pointer.exists():
            root = canonical / json.loads(pointer.read_text(encoding='utf-8'))['directory']
        if root.resolve().parent != canonical:
            raise ValueError('Invalid schedule directory')
    return root / ('data/mybus-' + kind + '.gz')


def handle(app, handler, path):
    target = schedule_file(app, path)
    if target is None:
        return False
    try:
        source = target.open('rb')
    except OSError:
        handler.send_error(503, 'Timetable not available')
        return True
    with source:
        stat = os.fstat(source.fileno())
        size = stat.st_size
        identity = f'{target.resolve()}:{stat.st_mtime_ns}:{size}'.encode()
        etag = '"' + hashlib.sha256(identity).hexdigest() + '"'
        first, last, status = 0, size - 1, 200
        requested = handler.headers.get('Range')
        if_range = handler.headers.get('If-Range')
        if requested and (not if_range or if_range == etag):
            match = re.fullmatch(r'bytes=(\d+)-(\d*)', requested)
            if match:
                first = int(match[1])
                last = min(size - 1, int(match[2])) if match[2] else size - 1
            if not match or first >= size or first > last:
                handler.send_response(416)
                handler.send_header('Content-Range', f'bytes */{size}')
                handler.send_header('Content-Length', '0')
                handler.send_header('Accept-Ranges', 'bytes')
                handler.send_header('ETag', etag)
                handler.end_headers()
                return True
            status = 206
        count = last - first + 1
        handler.send_response(status)
        handler.send_header('Content-Type', 'application/octet-stream')
        handler.send_header('Content-Length', str(count))
        handler.send_header('Accept-Ranges', 'bytes')
        handler.send_header('ETag', etag)
        if size >= 4:
            source.seek(-4, 2)
            handler.send_header('X-Uncompressed-Length', str(struct.unpack('<I', source.read(4))[0]))
        handler.send_header('Cache-Control', 'no-cache')
        if status == 206:
            handler.send_header('Content-Range', f'bytes {first}-{last}/{size}')
        handler.end_headers()
        handler._mybusStatus = (status, count)
        source.seek(first)
        try:
            while count:
                block = source.read(min(65536, count))
                if not block:
                    break
                handler.wfile.write(block)
                count -= len(block)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass  # The client retains its partial file and can resume later.
    return True


def metadata(app, path, query):
    # Old clients expect the same XML as Combined and Compat, even on a cold start.
    prefix, _, method = path.rpartition('/')
    if method not in ('PingService','CompareScheduleFile'):
        return None
    target = schedule_file(app, prefix + '/GetScheduleFile')
    if target is None:
        return None
    if method == 'PingService':
        return '<int>30</int>'
    if not target.is_file():
        raise FileNotFoundError(target)
    if target.name == 'mybus-combined.gz':
        info = json.loads(target.with_name('mybus-combined-info.json').read_text(encoding='utf-8-sig'))
        version = info['version']
    elif path.startswith('/rzeszow/'):
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(target.with_suffix('.sqlite').resolve().as_uri()+'?mode=ro', uri=True)) as db:
            version = db.execute('SELECT id_wersja FROM wersje').fetchone()[0]
    else:
        return None
    same = query.get('nIdWersja') == str(version) and query.get('nGeneracja', '1') == '1'
    return '<int>1</int>' if same else '<int>0</int>'
