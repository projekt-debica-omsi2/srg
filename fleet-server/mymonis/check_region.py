"""Read-only checks of passenger feeds. No credentials, coordinates or raw data are saved."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import hashlib
from email.utils import parsedate_to_datetime
import time
from urllib.request import urlopen, Request
import xml.etree.ElementTree as ET

import rzeszow_rt as rt
from combined_compat import MKS


def check(name, url):
    start = time.monotonic()
    try:
        if name == 'MKS':
            data = MKS.get('GetVehicles', dict.fromkeys(('cRouteLst', 'cDirLst', 'cTrackLst', 'cIdLst', 'cNbLst', 'cKrsLst'), ''))
        else:
            with urlopen(Request(url, headers={'User-Agent': 'SRGMobile-timetable-updater/1.0'}), timeout=12) as res:
                node = res.headers.get('X-MyBus-Node','direct')
                ref = parsedate_to_datetime(res.headers['Date']).timestamp() if res.headers.get('Date') else time.time()
                data = res.read(25_000_001)
                if len(data) > 25_000_000:
                    raise ValueError('size')
        if name == 'apk':
            if not data.startswith(b'PK'):
                raise ValueError('Not an APK')
            info = dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        elif name.startswith('stop/'):
            rows = ET.fromstring(data).findall('D')
            info = dict(node=node,count=len(rows),lines=list(dict.fromkeys(r.get('r') for r in rows))[:6],
                        rt=sum('prognoza' in (v.get('vn') or '').lower() or 'GTFS-RT' in (v.get('vn') or '') or 'PKP PLK' in (v.get('vn') or '') for v in rows))
        elif name == 'MONIS':
            rows = json.loads(data)['vehicles']
            info = dict(online=sum(bool(v.get('online') and not v.get('simulation') and not v.get('estimated')) for v in rows))
        elif name == 'MKS' or name.startswith('map/'):
            rows = ET.fromstring(data)
            info = Counter()
            for v in rows:
                line = v.get('nr', '')
                key = ('MKS' if int(v.get('id', 0)) >= 0 else
                       'kolej (szacunek)' if v.get('positionSource') == 'estimated' else
                       'kolej/tramwaj' if v.get('vt') == 'T' else
                       line.split(' ')[0] if line.startswith(('MPK ', 'PKS ', 'MONIS')) else
                       'SRG' if abs(int(v.get('id', 0))) < 70_000_000 else 'inne')
                info[key] += 1
            info = dict(info, total=len(rows))
            if name!='MKS':
                info.update(node=node,local=[(v.get('nr'),v.get('ik') not in ('0','-1')) for v in rows if v.get('nr','').startswith(('MPK ', 'PKS '))][:4])
        else:
            info = Counter()
            for f, raw in rt._fields(data):
                msg = rt._msg(raw)
                if f == 1 and msg.get(3):
                    info['clock_diff_s'] = round(ref - time.time())
                    info['age_s'] = round(ref - msg[3])
                if f == 2:
                    if opts.sample and 3 in msg and not info['TU']:
                        tu = rt._msg(msg[3])
                        st = next((rt._msg(val) for key,val in rt._fields(msg[3]) if key == 2), {})
                        print(name, 'trip', str(rt._msg(tu[1]))[:100], 'stop', st.get(1), str(st.get(4))[:60], 'age', ref-tu.get(4,ref),'event',rt._msg(st.get(3, st.get(2,b''))))
                    info['VP'] += int(4 in msg)
                    info['TU'] += int(3 in msg)
            if name in rt.FEEDS:
                vehicles = rt._decode(data, name, ref)[0] if hasattr(rt,'_decode') else rt.parse(data, name)
                if opts.sample and vehicles:
                    print(name, [(v['tripId'],v.get('routeId'),v.get('startDate'),v.get('startTime')) for v in vehicles[:3]])
                    if opts.catalog:
                        from pathlib import Path
                        from lazy_catalog import compact_trips
                        from regional_live import bus_index,match_vehicle
                        from types import SimpleNamespace
                        index=bus_index(SimpleNamespace(trips=compact_trips(Path(opts.catalog))))[0]
                        for v in vehicles[:4]:
                            trip=match_vehicle(index,v,datetime.now().date())
                            print(name,'matched',v.get('tripId'),trip and trip['sourceTripId'])
                info['parsed'] = len(vehicles)
                info['fresh'] = sum(abs(ref - (v.get('timestamp') or 0)) <= 300 for v in vehicles)
            info = dict(info)
        print(name, round(time.monotonic() - start, 2), 's', info, flush=True)
        return True
    except Exception as exc:
        print(name, type(exc).__name__, getattr(exc, 'code', ''), flush=True)
        return False


if __name__ == '__main__':
    args = argparse.ArgumentParser()
    args.add_argument('--host', default='http://127.0.0.1:8790')
    args.add_argument('--only-map', action='store_true')
    args.add_argument('--sample', action='store_true')
    args.add_argument('--catalog')
    args.add_argument('--stops', action='store_true',help='Test stops in the December 2026 combined profile')
    args.add_argument('--apk',action='store_true')
    args.add_argument('--only-feeds', action='store_true')
    opts = args.parse_args()
    base = opts.host.rstrip('/')
    jobs = {}
    if opts.apk:
        jobs['apk']=base+'/do-pobrania/myBus-latest.apk'
    if opts.stops:
        for label,sid in [('MONIS-MKS',40),('MPK',12000040),('PKS',15000001),('IC',13647086),('Flix',14362964)]:
            jobs['stop/'+label]=base+'/mymonis/wszystko/SchedulesService.svc/GetTimeTableReal?nBusStopId='+str(sid)
    if not opts.only_map:
        jobs.update(MPK=rt.FEEDS['MPK'], PKS=rt.FEEDS['PKS'], MKS=None,
                    MONIS=base + '/api/vehicles', PLK=rt.TRAIN_URL,
                    FLIX='https://global.api.flixbus.com/gis/v1/gtfs-rt/flavour/generic/region/eu/agency/bus_train/trip-update')
    if not opts.only_feeds:
        for profile in ('regional', 'wszystko', 'combined'):
            jobs['map/' + profile] = base + '/mymonis/' + profile + '/SchedulesService.svc/GetVehicles'
    print(datetime.now().isoformat(timespec='seconds'))
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda job: check(*job), jobs.items()))
    raise SystemExit(0 if results and all(results) else 1)
