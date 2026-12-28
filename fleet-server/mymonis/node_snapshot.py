"""Passenger data only. The fleet DB, logs, service configuration and programs never enter a snapshot."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import hmac
import shutil
import zipfile

FILES = {'data/'+name for name in (
    'mybus-combined-info.json', 'mybus-combined.sqlite', 'mybus-monis.sqlite',
    'mybus-monis-server.sqlite', 'gtfs-shapes.json', 'sources.json', 'schedules.json',
    'monis-dokumentacja.json', 'original-departures.json', 'rzeszow-transfer.json'
)} | {'references/mks-current.sqlite'}
PROFILES = ('base', 'regional', 'wszystko')


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def pack(source, path):
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=2) as z:
        for name in sorted(FILES):
            src = source/name
            if name == 'data/mybus-combined.sqlite':
                # The combined native database is for phones. The service only
                # needs its two interchange tables. Keep the full server DB.
                with closing(sqlite3.connect(src.resolve().as_uri()+'?mode=ro', uri=True)) as db, \
                        closing(sqlite3.connect(':memory:')) as mini:
                    for table, fields in (('SRG_STOP_LINKS','monis_id,mks_id'), ('wezly','id,lst_id_przyst')):
                        mini.execute(f'CREATE TABLE {table} ({fields})')
                        mini.executemany(f'INSERT INTO {table} VALUES (?,?)', db.execute(f'SELECT {fields} FROM {table}'))
                    mini.commit()
                    z.writestr(name, mini.serialize())
            elif name == 'data/mybus-monis.sqlite' and (source/'data/mybus-monis-server.sqlite').exists():
                continue
            elif src.is_file():
                z.write(src, name)
        required = {'references/mks-current.sqlite','data/schedules.json','data/mybus-combined-info.json'}
        if not required.issubset(z.namelist()) or not any('mybus-monis' in x for x in z.namelist()):
            raise ValueError('Incomplete timetable')


def publish(canonical, base, dest):
    dest.mkdir(parents=True, exist_ok=True)
    pointer = dest/'manifest.json'
    old = json.loads(pointer.read_text()) if pointer.is_file() else {}
    result = {}
    for profile in PROFILES:
        current = base
        if profile != 'base':
            name = json.loads((canonical/(profile+'-active.json')).read_text(encoding='utf-8-sig'))['directory']
            current = (canonical/name).resolve()
            if current.parent != canonical.resolve():
                raise ValueError('Invalid data path')
        version = str(json.loads((current/'data/mybus-combined-info.json').read_text(encoding='utf-8-sig'))['version'])
        previous = old.get(profile, {})
        if previous.get('version') == version and (dest/(profile+'.zip')).exists():
            result[profile] = previous
            continue
        temp = dest/(profile+'.tmp')
        pack(current, temp)
        result[profile] = dict(version=version, sha256=digest(temp), bytes=temp.stat().st_size)
        temp.replace(dest/(profile+'.zip'))
    if old != result:
        temp = pointer.with_suffix('.tmp')
        temp.write_text(json.dumps(result), encoding='ascii')
        temp.replace(pointer)
    return result


def serve(app,h):
    root = Path(getattr(app,'regional_source_root',app.root)).parent/'dane/passenger-cache'
    name = h.path.split('/mymonis/node-data/',1)[1]
    allowed = {'manifest.json','bootstrap.zip'} | {p+'.zip' for p in PROFILES}
    if h.client_address[0] != '192.168.0.132' or name not in allowed or not (root/'key.bin').is_file():
        h.send_error(404)
        return True
    path = root/name
    if not path.is_file():
        h.send_error(404)
        return True
    with path.open('rb') as f:
        h.send_response(200)
        h.send_header('Cache-Control','no-store')
        h.send_header('Content-Type','application/octet-stream')
        h.send_header('Content-Length',str(path.stat().st_size))
        if name == 'manifest.json':
            h.send_header('X-Manifest-MAC',hmac.digest((root/'key.bin').read_bytes(),f.read(),'sha256').hex())
            f.seek(0)
        h.end_headers()
        shutil.copyfileobj(f,h.wfile,1024*256)
    return True


if __name__ == '__main__':
    import sys
    root, base, dest = map(Path, sys.argv[1:4])
    print(publish(root, base, dest))
