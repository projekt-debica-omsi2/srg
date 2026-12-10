"""Import full GTFS journeys calling in the PRG Podkarpackie boundary.
No network calls, timetable interpolation, or fabricated vehicle positions.
"""
import argparse,csv,io,json,zipfile,hashlib
from pathlib import Path

def inside_ring(x,y,ring):
    inside=False
    for a,b in zip(ring,ring[1:]+ring[:1]):
        if (a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]:inside=not inside
    return inside

def build(archive,boundary):
    geometry=json.loads(Path(boundary).read_text(encoding='utf-8'))
    if geometry.get('type')=='Feature':geometry=geometry['geometry']
    polygons=geometry['coordinates'] if geometry['type']=='MultiPolygon' else [geometry['coordinates']]
    def local(s):
        x,y=float(s['stop_lon']),float(s['stop_lat'])
        return 20.9<=x<=23.7 and 49<=y<=51 and any(inside_ring(x,y,p[0]) and not any(inside_ring(x,y,r) for r in p[1:]) for p in polygons)
    with zipfile.ZipFile(archive) as z:
        def rows(name):
            with z.open(name) as f:
                yield from csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig',newline=''))
        stops={s['stop_id']:s for s in rows('stops.txt')}
        def parent(sid):return stops[sid].get('parent_station') or sid
        region={sid for sid,s in stops.items() if not s.get('parent_station') and local(s)}
        selected=set()
        for s in rows('stop_times.txt'):
            if parent(s['stop_id']) in region and (s.get('pickup_type')!='1' or s.get('drop_off_type')!='1'):selected.add(s['trip_id'])
        trips={t['trip_id']:t for t in rows('trips.txt') if t['trip_id'] in selected}
        times={tid:[] for tid in trips}
        for s in rows('stop_times.txt'):
            if s['trip_id'] in times:times[s['trip_id']].append(s)
        calendars={}
        for c in rows('calendar_dates.txt'):
            dates=calendars.setdefault(c['service_id'],set())
            if c['exception_type']=='1':dates.add(c['date'])
            else:dates.discard(c['date'])
        routes={r['route_id']:r for r in rows('routes.txt')}
        agencies={a['agency_id']:a for a in rows('agency.txt')}
        needed_shapes={t['shape_id'] for t in trips.values() if t.get('shape_id')}
        shapes={sid:[] for sid in needed_shapes}
        for p in rows('shapes.txt'):
            if p['shape_id'] in shapes:shapes[p['shape_id']].append([int(p['shape_pt_sequence']),float(p['shape_pt_lat']),float(p['shape_pt_lon'])])
        shapes={sid:[p[1:] for p in sorted(points)] for sid,points in shapes.items()}
        station_ids={parent(s['stop_id']) for ts in times.values() for s in ts}
        # Feed station identity must survive additions/removals in later versions.
        if any(not sid.isdigit() or not 0<=int(sid)<9000000 for sid in station_ids):raise ValueError('New station ID format requires explicit stable mapping')
        ids={sid:1000000+int(sid) for sid in station_ids}
        if len(set(ids.values()))!=len(ids):raise ValueError('Station ID collision')
        result=[]
        for tid,t in trips.items():
            route=routes[t['route_id']];points=[]
            for s in sorted(times[tid],key=lambda s:int(s['stop_sequence'])):
                station=parent(s['stop_id']);st=stops[station]
                points.append({'id':ids[station],'name':st['stop_name'],'lat':float(st['stop_lat']),'lon':float(st['stop_lon']),'gtfsStopId':s['stop_id'],'stationId':station,'arrival':s['arrival_time'],'departure':s['departure_time'],'platform':s.get('platform',''),'track':s.get('track',''),'pickup':s.get('pickup_type','0'),'dropOff':s.get('drop_off_type','0'),'shapeDistance':s.get('shape_dist_traveled','')})
            result.append({'id':'rail:'+tid,'gtfsTripId':tid,'routeId':t['route_id'],'operator':agencies.get(route['agency_id'],{}).get('agency_name',route['agency_id']),'number':t.get('plk_train_number') or t.get('trip_short_name'),'name':t.get('plk_train_name',''),'category':t.get('plk_category_code',''),'transport':'A' if route['route_type']=='3' else 'T','direction':t.get('trip_headsign') or points[-1]['name'],'serviceDates':sorted(calendars.get(t['service_id'],[])),'shapeId':t.get('shape_id'),'route':points})
        return {'schema':1,'source':'https://mkuran.pl/gtfs/polish_trains.zip','archiveSha256':hashlib.sha256(Path(archive).read_bytes()).hexdigest(),'feed':list(rows('feed_info.txt')),'attributions':list(rows('attributions.txt')),'regionStationCount':len(region),'trips':result,'shapes':shapes,'realtime':{'available':False,'reason':'Public feed returns HTTP 403; PLK API access not configured'}}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('archive');p.add_argument('--boundary',default=str(Path(__file__).parent/'references/podkarpackie-prg.geojson'));p.add_argument('--output',default=str(Path(__file__).parent/'data/rail.json'));a=p.parse_args()
    data=build(a.archive,a.boundary);out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True);temp=out.with_suffix('.tmp');temp.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')),encoding='utf-8');temp.replace(out)
    print(json.dumps({'trips':len(data['trips']),'regionStations':data['regionStationCount'],'shapes':len(data['shapes']),'bytes':out.stat().st_size}))
