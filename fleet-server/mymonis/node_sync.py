"""Read the authenticated timetable manifest and stage immutable data for the passenger process."""
from pathlib import Path
import gzip
import hmac
import json
import re
import shutil
import sqlite3
import subprocess
import threading
import time
import zipfile
from contextlib import closing
from http.client import HTTPConnection

if __package__:
    from .node_snapshot import FILES, PROFILES, digest
else:
    from node_snapshot import FILES, PROFILES, digest


def manifest(url, key):
    from urllib.parse import urlsplit
    address = urlsplit(url)
    conn = HTTPConnection(address.hostname, address.port, timeout=10)
    try:
        conn.request('GET', '/mymonis/node-data/manifest.json')
        response = conn.getresponse()
        data = response.read(4096)
        signature = response.getheader('X-Manifest-MAC', '')
        if response.status != 200 or not hmac.compare_digest(signature, hmac.digest(key,data,'sha256').hex()):
            raise ValueError('Invalid manifest')
        return json.loads(data)
    finally:
        conn.close()


def unpack(archive, stage, info):
    if archive.stat().st_size != info['bytes'] or digest(archive) != info['sha256']:
        raise ValueError('Invalid snapshot digest')
    stage.mkdir(exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        if sum(item.file_size for item in z.infolist()) > 3000*1024**2:
            raise ValueError('Snapshot too large')
        for name in z.namelist():
            if name not in FILES:
                raise ValueError('Unsupported file')
            dst = stage/name
            dst.parent.mkdir(exist_ok=True)
            if name=='data/schedules.json' and stage.name!='base.part':
                out = gzip.open(dst.with_suffix('.json.gz'),'wb',compresslevel=1)
            else:
                out = dst.open('wb')
            with out, z.open(name) as stream:
                shutil.copyfileobj(stream,out,512*1024)
    for path in sorted(stage.glob('*/*.sqlite')):
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)) as db:
            if db.execute('pragma quick_check').fetchone()[0] != 'ok':
                raise ValueError('Invalid timetable database')
    if str(json.loads((stage/'data/mybus-combined-info.json').read_text(encoding='utf-8-sig'))['version']) != info['version']:
        raise ValueError('Unexpected version')
    (stage/'snapshot.sha256').write_text(info['sha256'],encoding='ascii')


def current(root, profile):
    file = root/(profile+'-active.json')
    if file.exists():
        name = json.loads(file.read_text())['directory']
        if not re.fullmatch(profile+r'-[a-f0-9]{16}',name):
            raise ValueError('Unexpected node directory')
        return root/name


def sync(root, url, key):
    records = manifest(url, key)
    prune(root)
    for profile in PROFILES:
        record = records[profile]
        tag = record['sha256']
        if not re.fullmatch('[a-f0-9]{64}',tag):
            raise ValueError('Malformed checksum')
        dest = root/(profile+'-'+tag[:16])
        if current(root,profile) == dest and dest.is_dir():
            continue
        if not dest.exists():
            if shutil.disk_usage(root).free < record['bytes']*3+250*1024**2:
                raise OSError('Not enough space for new timetable')
            cache = root/(profile+'.zip')
            stage = root/(profile+'.part')
            if not cache.is_file() or digest(cache)!=tag:
                subprocess.run([str(Path(__file__).with_name('POBIERZ_PROFIL.bat')),url,profile,str(cache)],
                               check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            unpack(cache,stage,record)
            stage.rename(dest)
            cache.unlink()
        if (dest/'snapshot.sha256').read_text()!=tag:
            raise ValueError('Invalid local version')
        pointer = root/(profile+'-active.json')
        tmp = pointer.with_suffix('.tmp')
        tmp.write_text(json.dumps({'directory':dest.name}))
        tmp.replace(pointer)
    prune(root)


def prune(root):
    # Only replaceable snapshots created by this program, never user folders.
    for profile in PROFILES:
        active = current(root,profile)
        if not active or not active.is_dir():
            continue
        for path in root.glob(profile+'-*'):
            if not re.fullmatch(profile+r'-[a-f0-9]{16}',path.name) or path==active:
                continue
            if path.resolve().parent!=root.resolve() or path.resolve()!=path.absolute():
                continue
            marker=path/'snapshot.sha256'
            if not marker.is_file() or time.time()-(root/(profile+'-active.json')).stat().st_mtime<3600:
                continue
            if marker.read_text()[:16]!=path.name.split('-')[-1]:
                continue
            for name in FILES|{'data/schedules.json.gz'}:
                file=path/name
                if file.resolve()==file.absolute() and file.is_file():
                    file.unlink()
            for name in ('references','data'):
                if (path/name).is_dir():
                    (path/name).rmdir()
            marker.unlink()
            path.rmdir()


def attach_mirror(node, root, fleet_url):
    from urllib.parse import urlsplit
    parts = urlsplit(fleet_url)
    url = 'http://'+parts.netloc
    key = Path(__file__).with_name('node.key').read_bytes()

    def refresh():
        try:
            sync(root, url, key)
            (root/'sync-status.txt').write_text('OK '+str(int(time.time())))
        except Exception as exc:
            (root/'sync-status.txt').write_text(type(exc).__name__+' '+str(exc)[:180])
            if not current(root,'base'):
                raise

    def load():
        base = current(root,'base')
        if base and node.passenger.root!=base:
            app = type(node.passenger)(root=base,base='/mymonis',feed=fleet_url)
            app.regional_source_root = root
            node.passenger = app
        if __package__:
            from .regional_compat import live_app
        else:
            from regional_compat import live_app
        for profile in ('regional','wszystko'):
            live_app(node.passenger, profile)

    def worker():
        while True:
            time.sleep(3600)
            try:
                refresh()
                load()
            except Exception:
                continue
    load()
    threading.Thread(target=worker, daemon=True, name='passenger-sync').start()


def bootstrap(root, fleet_url):
    from urllib.parse import urlsplit
    key = Path(__file__).with_name('node.key').read_bytes()
    if not current(root,'base') or not current(root,'wszystko'):
        try:
            sync(root,'http://'+urlsplit(fleet_url).netloc,key)
            (root/'sync-status.txt').write_text('OK '+str(int(time.time())))
        except Exception as exc:
            (root/'sync-status.txt').write_text(type(exc).__name__+' '+str(exc)[:180])
            raise
    return current(root,'base')
