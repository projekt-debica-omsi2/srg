"""GPS na żywo MPK i PKS Rzeszów (użytkownik 2026-12-07 23:33: „pks i mpk żeby były gps działały na mybusie”).

Publiczne kanały GTFS-Realtime MPK Rzeszów (wpisane w Transitland):
  MPK: https://www.mpkrzeszow.pl/gtfs/rt/gtfsrt.pb      (trip_id = końcówka sourceTripId z mkuran, np. 2026-11-03_232525 -> 232525)
  PKS: https://www.mpkrzeszow.pl/gtfs-pks/rt/gtfsrt.pb  (trip_id = sourceTripId)
Tylko pozycje zgłoszone przez pojazd; brak pozycji nie jest zastępowany niczym wyliczonym.
"""
import struct,threading,time,urllib.request
from concurrent.futures import ThreadPoolExecutor,wait
from datetime import date
from email.utils import parsedate_to_datetime

FEEDS={'MPK':'https://www.mpkrzeszow.pl/gtfs/rt/gtfsrt.pb','PKS':'https://www.mpkrzeszow.pl/gtfs-pks/rt/gtfsrt.pb'}
ID_BASE={'MPK':70000000,'PKS':80000000}
FEEDS.update(KRKA='https://gtfs.ztp.krakow.pl/VehiclePositions_A.pb',KRKM='https://gtfs.ztp.krakow.pl/VehiclePositions_M.pb',WAW='https://mkuran.pl/gtfs/warsaw/vehicles.pb')
FEEDS['KRKT']='https://gtfs.ztp.krakow.pl/VehiclePositions_T.pb'
ID_BASE['KRKT']=140000000
ID_BASE.update(KRKA=90000000,KRKM=100000000,WAW=110000000)
try:from .kml_rt import ENDPOINTS as KML_ENDPOINTS
except ImportError:from kml_rt import ENDPOINTS as KML_ENDPOINTS
FEEDS.update(KMLR=KML_ENDPOINTS['realtime.pb'],KMLB=KML_ENDPOINTS['vehicle_positions.pb'])
ID_BASE.update(KMLR=120000000,KMLB=130000000)
FLIX_URL='https://global.api.flixbus.com/gis/v1/gtfs-rt/flavour/generic/region/eu/agency/bus_train/trip-update'
FEEDS['FLIX']=FLIX_URL  # TripUpdates only, requested explicitly by profiles with FlixBus.
MAX_AGE=300   # pozycja starsza niż 5 min nie jest pokazywana
_cache={};_lock=threading.Lock()

def feed_clock(response,now):
 """Use the HTTPS server's clock for freshness checks, never for timetable times."""
 try:
  server=parsedate_to_datetime(response.headers.get('Date'))
  if server.tzinfo is None:return now
  stamp=server.timestamp()
  return stamp if abs(stamp-now)<=900 else now
 except (AttributeError,TypeError,ValueError,OverflowError,OSError):
  return now

def _download(url,limit=5000000,timeout=5):
 request=urllib.request.Request(url,headers={'User-Agent':'SRGMobile-timetable-updater/1.0'})
 with urllib.request.urlopen(request,timeout=timeout) as response:
  local=time.time()
  offset=feed_clock(response,local)-local
  data=response.read(limit+1)
 if len(data)>limit:raise ValueError('RT response exceeds limit')
 return data,offset

def _varint(b,i):
 v=0;s=0
 while True:
  x=b[i];i+=1;v|=(x&127)<<s;s+=7
  if x<128:return v,i
def _fields(b):
 i=0
 while i<len(b):
  k,i=_varint(b,i);f,w=k>>3,k&7
  if w==0:v,i=_varint(b,i)
  elif w==2:
   l,i=_varint(b,i);v=b[i:i+l];i+=l
  elif w==5:v=struct.unpack('<f',b[i:i+4])[0];i+=4
  elif w==1:v=struct.unpack('<d',b[i:i+8])[0];i+=8
  else:raise ValueError('wire type')
  yield f,v
def _msg(b):
 out={}
 for f,v in _fields(b):out.setdefault(f,v)
 return out
def _text(v):return v.decode('utf-8','replace') if isinstance(v,bytes) else ('' if v is None else str(v))

def _fresh(timestamp,now):
 return timestamp is None or (isinstance(timestamp,int) and -60<=now-timestamp<=MAX_AGE)

def _descriptor(raw):
 trip=_msg(raw)
 start=_text(trip.get(3))
 if start:
  if len(start)!=8 or not start.isdecimal():return None
  try:date.fromisoformat(start)
  except ValueError:return None
 if trip.get(4) in (3,7):return None  # canceled or deleted
 return dict(tripId=_text(trip.get(1)),routeId=_text(trip.get(5)),startDate=start,startTime=_text(trip.get(2)))

def _signed(value):
 if not isinstance(value,int):return None
 # Protobuf int32 encodes a negative value in a sign-extended varint.
 value&=0xffffffff
 return value-(1<<32) if value>=1<<31 else value

def _trip_update(raw,source):
 tu=_msg(raw);trip=_descriptor(tu.get(1,b''))
 if not trip or not trip['tripId']:return None
 events={};by_stop={};delays={};stop_delays={};delay=None
 seen=set()
 for field,update in _fields(raw):
  if field!=2:continue
  st=_msg(update)
  if st.get(5) in (1,2):continue  # skipped, no data
  event=_msg(st.get(3,b'')) or _msg(st.get(2,b''))
  at=event.get(2);seconds=_signed(event.get(1))
  if delay is None:delay=seconds
  if isinstance(st.get(1),int):
   if isinstance(at,int) and at>0:events[st[1]]=at
   if seconds is not None:delays[st[1]]=seconds
  stop=_text(st.get(4))
  if not stop:continue
  if stop in seen:
   # A loop can visit the same platform twice. Only its sequence is unique.
   by_stop.pop(stop,None);stop_delays.pop(stop,None)
   continue
  seen.add(stop)
  if isinstance(at,int) and at>0:by_stop[stop]=at
  if seconds is not None:stop_delays[stop]=seconds
 if delay is None:delay=_signed(tu.get(5))
 if not events and not by_stop and delay is None:return None
 return dict(trip,source=source,predictions=events,predictionsByStop=by_stop,
             delaysBySeq=delays,delaysByStop=stop_delays,delay=delay,timestamp=tu.get(4))

def _position(raw,source):
 vp=_msg(raw);trip=_descriptor(vp.get(1,b''));pos=_msg(vp.get(2,b''));vd=_msg(vp.get(8,b''))
 if not trip or not isinstance(pos.get(1),float) or not isinstance(pos.get(2),float):return None
 if not (-90<=pos[1]<=90 and -180<=pos[2]<=180) or pos[1]==pos[2]==0:return None
 # The native parser requires a signed Java int. A textual label may still
 # have a usable numeric vehicle ID, but never invent a fleet number.
 label=_text(vd.get(2) or vd.get(1))
 for value in (label,_text(vd.get(1))):
  digits=''.join(ch for ch in value if '0'<=ch<='9')
  if not digits:continue
  digits=digits.lstrip('0') or '0'
  if len(digits)<=10 and int(digits)<2**31:
   number=int(digits);break
 else:return None
 return dict(trip,source=source,lat=pos[1],lon=pos[2],bearing=pos.get(3),label=label,
             number=number,id=ID_BASE[source]+number%10000000,timestamp=vp.get(5))

def _decode(data,source,now):
 positions=[];updates=[];header=None
 for f,v in _fields(data):
  if f==1:
   header=_msg(v).get(3)
   if not _fresh(header,now):raise ValueError('Stale RT feed')
   continue
  if f!=2:continue
  e=_msg(v)
  if e.get(2):continue
  if 3 in e:
   update=_trip_update(e[3],source)
   if update and _fresh(update['timestamp'],now):updates.append(update)
  if 4 in e and source in ID_BASE:
   vehicle=_position(e[4],source)
   if vehicle and _fresh(vehicle['timestamp'],now):positions.append(vehicle)
 for rows in (positions,updates):
  for row in rows:
   if row['timestamp'] is None:row['timestamp']=header
 return positions,updates

def _join(positions,updates):
 # Match by operating day as well as by trip ID. Some producers omit the
 # date on one side. Resolve that case only if there is a single candidate.
 if not positions:return []
 index={}
 for row in updates:
  if row['source'] in ID_BASE:index.setdefault((row['source'],row['tripId']),{})[row['startDate']]=row
 undated={key:set() for key,days in index.items() if '' in days}
 if undated:
  for v in positions:
   key=(v['source'],v['tripId'])
   if key in undated:undated[key].add(v['startDate'])
 result=[]
 for v in positions:
  key=(v['source'],v['tripId']);days=index.get(key,{})
  update=days.get(v['startDate'])
  if update is None and len(days)==1:
   if not v['startDate']:update=next(iter(days.values()))
   elif key in undated and len(undated[key])==1:update=days.get('')
  update=update or {}
  result.append(dict(v,startDate=v['startDate'] or update.get('startDate',''),
                     startTime=v.get('startTime') or update.get('startTime',''),
                     delay=update.get('delay'),predictions=update.get('predictions',{}),
                     predictionsByStop=update.get('predictionsByStop',{}),
                     delaysBySeq=update.get('delaysBySeq',{}),delaysByStop=update.get('delaysByStop',{})))
 return result

def parse(data,source):
 """Decode measured positions only. TripUpdates never create markers."""
 try:return _join(*_decode(data,source,time.time()))
 except ValueError:return []

_POOL=ThreadPoolExecutor(max_workers=6,thread_name_prefix='transit-rt')
_pending={};_retry={}
def _fetch_vehicles(source,url,channel=None):
 channel=channel or source
 try:
  data,offset=_download(url)
  positions,updates=_decode(data,source,time.time()+offset)
  with _lock:_cache[channel]=(time.time(),positions,updates,offset)
 except Exception:
  with _lock:_retry[channel]=time.time()+30

def _channels(sources):
 for source,url in FEEDS.items():
  if sources is None:
   if source=='FLIX':continue
  elif source not in sources:continue
  yield source,source,url
  # Independent clocks, fetches and retries. Losing one channel must not
  # suppress real observations still available from the other.
  if source=='KMLB':yield source,'KMLB-updates',KML_ENDPOINTS['trip_updates.pb']

def _snapshot(sources,now,updates_only=False):
 with _lock:
  hits=[_cache[channel] for _,channel,_ in _channels(sources) if channel in _cache]
 positions=[];updates=[]
 for fetched,fixes,forecasts,offset in hits:
  if not 0<=now-fetched<=MAX_AGE:continue
  if not updates_only:positions.extend(row for row in fixes if _fresh(row['timestamp'],now+offset))
  updates.extend(row for row in forecasts if _fresh(row['timestamp'],now+offset))
 return positions,updates

def predictions(sources=None):
 """TripUpdates from the most recent vehicles() refresh, including trips without GPS."""
 return _snapshot(sources,time.time(),updates_only=True)[1]

def vehicles(ttl=15,sources=None):
 now=time.time();jobs=[]
 for source,channel,url in _channels(sources):
  with _lock:
   hit=_cache.get(channel);job=_pending.get(channel)
   if (not hit or now-hit[0]>ttl) and now>=_retry.get(channel,0) and (job is None or job.done()):
    job=_POOL.submit(_fetch_vehicles,source,url,channel);_pending[channel]=job
    # Give a newly started feed a short chance to return its first sample.
    # A slow city must not delay every map poll or each stop of a KMŁ trip.
    if not hit or not 0<=now-hit[0]<=MAX_AGE:jobs.append(job)
 if jobs:wait(jobs,timeout=.25)
 return _join(*_snapshot(sources,time.time()))

def trip_key(t):
 """Klucz kursu sieci zgodny z trip_id z GTFS-RT."""
 sid=str(t.get('sourceTripId') or '')
 if t.get('source')=='MPK':sid=sid.rsplit('_',1)[-1]
 return (t.get('source'),sid)

# Pociągi (użytkownik 2026-12-08 06:05 „z wszystkimi GPS”): PKP PLK nie publikuje pozycji pociągów, tylko
# prognozowane godziny (GTFS-RT TripUpdates, https://mkuran.pl/gtfs/polish_trains/updates.pb). Pokazujemy
# opóźnienie przy odjazdach; pozycji na mapie nie wymyślamy.
TRAIN_URL='https://mkuran.pl/gtfs/polish_trains/updates.pb'
_TRAIN_POOL=ThreadPoolExecutor(max_workers=1,thread_name_prefix='rail-rt')

def _fetch_train_updates():
 updates={};timestamp=None
 try:
  data,offset=_download(TRAIN_URL,20000000,8)
  fetched=time.time();now=fetched+offset
  for f,v in _fields(data):
   if f==1:
    timestamp=_msg(v).get(3)
    if timestamp is None or not _fresh(timestamp,now):raise ValueError('Stale train feed')
    continue
   if f!=2:continue
   e=_msg(v)
   if 3 not in e or e.get(2):continue
   update=_trip_update(e[3],'PKP')
   if update and update['startDate'] and update['predictions'] and _fresh(update['timestamp'],now):
    updates[(update['tripId'],update['startDate'])]=update['predictions']
  if timestamp is None:raise ValueError('Missing train feed timestamp')
 except Exception:
  with _lock:_cache['PKP-retry']=(time.time()+60,None)
  return
 with _lock:
  # Store the feed timestamp in the local clock domain for subsequent age checks.
  _cache['PKP']=(fetched,updates,timestamp-offset)
  _cache.pop('PKP-retry',None)

def train_updates(ttl=15):
 """Never wait for national data while serving the map or stop departures."""
 now=time.time()
 with _lock:
  hit=_cache.get('PKP');retry=_cache.get('PKP-retry');job=_pending.get('PKP')
  if (not hit or now-hit[0]>ttl) and (not retry or now>=retry[0]) and (job is None or job.done()):
   _pending['PKP']=_TRAIN_POOL.submit(_fetch_train_updates)
  if hit and 0<=now-hit[0]<120 and (len(hit)<3 or -60<=now-hit[2]<=MAX_AGE):return hit[1]
 return {}

def train_delay(trip,service_day,stop_index):
 """Opóźnienie w sekundach (dodatnie = spóźniony) dla przystanku kursu kolejowego albo None."""
 from datetime import datetime,timedelta
 from zoneinfo import ZoneInfo
 if 'KML' in trip.get('sourceTripId',''):
  try:from .kml_rt import delay as kml_delay
  except ImportError:from kml_rt import delay as kml_delay
  return kml_delay(trip,service_day,stop_index)
 # data uruchomienia w GTFS = lokalny dzień kursu minus przesunięcie doby (dayShift z importu)
 events=train_updates().get((str(trip.get('sourceTripId')),(service_day-timedelta(days=int(trip.get('dayShift') or 0))).strftime('%Y%m%d')))
 if not events:return None
 route=trip['route'];best=None
 for i in range(min(stop_index,len(route)-1),-1,-1):
  seq=route[i].get('seq')
  if seq in events:best=i;break
 if best is None:
  for i in range(stop_index,len(route)):
   if route[i].get('seq') in events:best=i;break
 if best is None:return None
 s=route[best];at=s['departureMinutes'] if s.get('departureMinutes') is not None else s['arrivalMinutes']
 planned=datetime(service_day.year,service_day.month,service_day.day,tzinfo=ZoneInfo('Europe/Warsaw'))+timedelta(minutes=at)
 delay=int(events[s['seq']]-planned.timestamp())
 return delay if -3600<delay<6*3600 else None
