"""Official KMŁ measured positions, matched to existing full PLK journeys.
No duplicate rail schedules and no coordinate interpolation.
"""
import csv,io,zipfile,time,threading,urllib.request,math
from concurrent.futures import ThreadPoolExecutor
ENDPOINTS = {'gtfs.zip': 'https://gtfs.kolejemalopolskie.com.pl/?download=L2hvbWUva21sL3JvemtsYWR5X2phemR5L2tvbGVqL2d0ZnMuemlw', 'realtime.pb': 'https://gtfs.kolejemalopolskie.com.pl/?download=L2hvbWUva21sL3JvemtsYWR5X2phemR5L2tvbGVqL3JlYWx0aW1lLnBi', 'GTFS.zip': 'https://gtfs.kolejemalopolskie.com.pl/?download=L2hvbWUvcmdfdXNlci9yZ191c2VyL0dURlMtU1QvR1RGUy56aXA%3D', 'vehicle_positions.pb': 'https://gtfs.kolejemalopolskie.com.pl/?download=L2hvbWUvcmdfdXNlci9yZ191c2VyL0dURlMtUlQvdmVoaWNsZV9wb3NpdGlvbnMucGI%3D', 'trip_updates.pb': 'https://gtfs.kolejemalopolskie.com.pl/?download=L2hvbWUvcmdfdXNlci9yZ191c2VyL0dURlMtUlQvdHJpcF91cGRhdGVzLnBi'}
_catalog={};_loaded=0;_job=None;_retry=0;_lock=threading.Lock()
_pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='kml-catalog')
def _rows(z,name):
 return list(csv.DictReader(io.TextIOWrapper(z.open(name),encoding='utf-8-sig',newline='')))
def catalog(data):
 with zipfile.ZipFile(io.BytesIO(data)) as z:
  trips={t['trip_id']:t for t in _rows(z,'trips.txt')};stops={s['stop_id']:s for s in _rows(z,'stops.txt')};times={}
  for s in _rows(z,'stop_times.txt'):times.setdefault(s['trip_id'],[]).append(s)
  for key,t in trips.items():
   seq=sorted(times.get(key,[]),key=lambda s:int(s['stop_sequence']))
   if not seq:continue
   s=seq[0];h,m,sec=map(int,s['departure_time'].split(':'));last=stops[seq[-1]['stop_id']]
   t['stopCoords']={int(a['stop_sequence']):(float(stops[a['stop_id']]['stop_lat']),float(stops[a['stop_id']]['stop_lon'])) for a in seq}
   t['stopMinutes']={int(a['stop_sequence']):sum(float(v)*w for v,w in zip(a['departure_time'].split(':'),(60,1,1/60))) for a in seq}
   t.update(minutes=h*60+m+sec/60,lat=float(last['stop_lat']),lon=float(last['stop_lon']))
 return trips
def _load():
 global _catalog,_loaded,_retry
 try:
  with urllib.request.urlopen(ENDPOINTS['gtfs.zip'],timeout=15) as r:data=r.read(10000001)
  if len(data)>10000000:raise ValueError('KMŁ catalog size')
  result=catalog(data)
  with _lock:_catalog=result;_loaded=time.time()
 except Exception:
  with _lock:_retry=time.time()+60

def matched(t,record,day):
 if day.isoformat() not in t.get('serviceDates',[]):return False
 if str(t.get('trainNumber',''))!=str(record.get('block_id','')):return False
 if not t.get('route') or 'minutes' not in record:return False
 start=t['route'][0].get('departureMinutes');last=t['route'][-1]
 return start is not None and abs(start-record['minutes'])<=2 and abs(last['lat']-record['lat'])<.015 and abs(last['lon']-record['lon'])<.025

def request_catalog():
 global _job
 now=time.time()
 with _lock:
  if now-_loaded>21600 and now>=_retry and (_job is None or _job.done()):_job=_pool.submit(_load)

def vehicles(network,day):
 request_catalog()
 try:from . import rzeszow_rt as rt
 except ImportError:import rzeszow_rt as rt
 with _lock:records=_catalog
 if not records:return []
 cache=getattr(network,'_kmlRailIndex',None)
 if cache is None:
  cache={}
  for t in network.trips:
   if t.get('source')=='PKP' and 'KML' in t.get('sourceTripId',''):cache.setdefault(t.get('trainNumber',''),[]).append(t)
  network._kmlRailIndex=cache
 result=[]
 for v in rt.vehicles(sources={'KMLR'}):
  record=records.get(v['tripId'],{});candidates=[t for t in cache.get(record.get('block_id',''),[]) if matched(t,record,day)]
  if len(candidates)==1:
   from datetime import datetime,time as dt_time
   from zoneinfo import ZoneInfo
   midnight=datetime.combine(day,dt_time(),ZoneInfo('Europe/Warsaw')).timestamp()
   events=v.get('predictions',{});common=sorted(set(events)&set(record.get('stopMinutes',{})))
   if common:
    seq=common[0];v=dict(v,delay=round(events[seq]-midnight-record['stopMinutes'][seq]*60))
   result.append((candidates[0],v))
 return result

def delay(trip,day,stop_index):
 """Use a measured feed prediction, never a timetable-only delay."""
 request_catalog()
 try:from . import rzeszow_rt as rt
 except ImportError:import rzeszow_rt as rt
 with _lock:records=_catalog
 if not records:return None
 from datetime import datetime,time as dt_time
 from zoneinfo import ZoneInfo
 midnight=datetime.combine(day,dt_time(),ZoneInfo('Europe/Warsaw')).timestamp()
 for v in rt.vehicles(sources={'KMLR'}):
  record=records.get(v['tripId'],{})
  if not matched(trip,record,day):continue
  events=v.get('predictions',{});common=sorted(set(events)&set(record.get('stopMinutes',{})))
  if common:
   target=trip['route'][min(stop_index,len(trip['route'])-1)]
   candidates=[(abs(lat-target['lat'])+abs(lon-target['lon']),seq) for seq,(lat,lon) in record.get('stopCoords',{}).items() if seq in events]
   if candidates and min(candidates)[0]<.012:
    seq=min(candidates)[1];planned=target.get('departureMinutes',target.get('arrivalMinutes'))
   else:seq=common[0];planned=record['stopMinutes'][seq]
   value=round(events[seq]-midnight-planned*60)
   return value if -3600<value<21600 else None
 return None
