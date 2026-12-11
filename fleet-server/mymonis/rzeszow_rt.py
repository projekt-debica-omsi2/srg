"""GPS na żywo MPK i PKS Rzeszów (użytkownik 2026-12-07 23:33: „pks i mpk żeby były gps działały na mybusie”).

Publiczne kanały GTFS-Realtime MPK Rzeszów (wpisane w Transitland):
  MPK: https://www.mpkrzeszow.pl/gtfs/rt/gtfsrt.pb      (trip_id = końcówka sourceTripId z mkuran, np. 2026-11-03_232525 -> 232525)
  PKS: https://www.mpkrzeszow.pl/gtfs-pks/rt/gtfsrt.pb  (trip_id = sourceTripId)
Tylko pozycje zgłoszone przez pojazd; brak pozycji nie jest zastępowany niczym wyliczonym.
"""
import struct,threading,time,urllib.request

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
MAX_AGE=300   # pozycja starsza niż 5 min nie jest pokazywana
_cache={};_lock=threading.Lock()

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

def parse(data,source):
 vehicles=[];delays={};predictions={}
 for f,v in _fields(data):
  if f!=2:continue
  e=_msg(v)
  if 3 in e:   # TripUpdate: opóźnienie z pierwszego stop_time_update
   tu=_msg(e[3]);trip=_msg(tu.get(1,b''))
   events={}
   for g,u in _fields(e[3]):
    if g==2:
     stu=_msg(u);ev=_msg(stu.get(3,b'')) or _msg(stu.get(2,b''))
     if 2 in ev:events[stu.get(1,0)]=ev[2]
     if 1 in ev:
      d=ev[1];d=d-(1<<64) if d>=1<<63 else d;delays[_text(trip.get(1))]=d
   if events:predictions[_text(trip.get(1))]=events
  if 4 not in e:continue
  vp=_msg(e[4]);trip=_msg(vp.get(1,b''));pos=_msg(vp.get(2,b''));vd=_msg(vp.get(8,b''))
  if not isinstance(pos.get(1),float) or not isinstance(pos.get(2),float):continue
  label=_text(vd.get(2) or vd.get(1));digits=''.join(ch for ch in label if ch.isdigit())
  if not digits:continue
  vehicles.append({'source':source,'tripId':_text(trip.get(1)),'routeId':_text(trip.get(5)),'lat':pos[1],'lon':pos[2],'bearing':pos.get(3),
   'label':label,'number':int(digits),'id':ID_BASE[source]+int(digits)%10000000,'timestamp':vp.get(5)})
 for v in vehicles:
  v['delay']=delays.get(v['tripId']);v['predictions']=predictions.get(v['tripId'],{})
 return vehicles

from concurrent.futures import ThreadPoolExecutor,wait
_POOL=ThreadPoolExecutor(max_workers=6,thread_name_prefix='transit-rt')
_pending={};_retry={}
def _fetch_vehicles(source,url):
 try:
  with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'SRGMobile-timetable-updater/1.0'}),timeout=5) as r:data=r.read(5000001)
  if len(data)>5000000:raise ValueError('RT response exceeds limit')
  if source=='KMLB':
   try:
    with urllib.request.urlopen(KML_ENDPOINTS['trip_updates.pb'],timeout=5) as r:updates=r.read(5000001)
    if len(updates)<=5000000:data+=updates
   except Exception:pass
  parsed=parse(data,source)
  with _lock:_cache[source]=(time.time(),parsed)
 except Exception:
  with _lock:_retry[source]=time.time()+30

def vehicles(ttl=15,sources=None):
 now=time.time();jobs=[]
 for source,url in FEEDS.items():
  if sources is not None and source not in sources:continue
  with _lock:
   hit=_cache.get(source);job=_pending.get(source)
   if (not hit or now-hit[0]>ttl) and now>=_retry.get(source,0) and (job is None or job.done()):
    job=_POOL.submit(_fetch_vehicles,source,url);_pending[source]=job
   if job is not None:jobs.append(job)
 # Parallel sources and a bounded response time: a slow city cannot block myBus.
 if jobs:wait(jobs,timeout=1.5)
 result=[]
 with _lock:
  for source in FEEDS:
   if sources is not None and source not in sources:continue
   hit=_cache.get(source)
   if hit and now-hit[0]<=MAX_AGE:result.extend(v for v in hit[1] if not v['timestamp'] or -MAX_AGE<=now-v['timestamp']<=MAX_AGE)
 return result

def trip_key(t):
 """Klucz kursu sieci zgodny z trip_id z GTFS-RT."""
 sid=str(t.get('sourceTripId') or '')
 if t.get('source')=='MPK':sid=sid.rsplit('_',1)[-1]
 return (t.get('source'),sid)

# Pociągi (użytkownik 2026-12-08 06:05 „z wszystkimi GPS”): PKP PLK nie publikuje pozycji pociągów, tylko
# prognozowane godziny (GTFS-RT TripUpdates, https://mkuran.pl/gtfs/polish_trains/updates.pb). Pokazujemy
# opóźnienie przy odjazdach; pozycji na mapie nie wymyślamy.
TRAIN_URL='https://mkuran.pl/gtfs/polish_trains/updates.pb'
def train_updates(ttl=15):
 now=time.time()
 with _lock:hit=_cache.get('PKP');retry=_cache.get('PKP-retry')
 if retry and now<retry[0]:return hit[1] if hit and now-hit[0]<120 else {}
 if hit and now-hit[0]<=ttl:return hit[1]
 updates={}
 try:
  with urllib.request.urlopen(urllib.request.Request(TRAIN_URL,headers={'User-Agent':'SRGMobile-timetable-updater/1.0'}),timeout=8) as r:data=r.read(20000001)
  if len(data)>20000000:raise ValueError('Train RT response exceeds limit')
  for f,v in _fields(data):
   if f==1:
    timestamp=_msg(v).get(3)
    if not isinstance(timestamp,int) or not -60<=now-timestamp<=MAX_AGE:raise ValueError('Stale train feed')
    continue
   if f!=2:continue
   e=_msg(v)
   if 3 not in e:continue
   trip=_msg(_msg(e[3]).get(1,b''));events={}
   for g,u in _fields(e[3]):
    if g!=2:continue
    st=_msg(u);ev=_msg(st.get(3,b'')) or _msg(st.get(2,b''))
    if isinstance(ev.get(2),int) and ev[2]>0:events[st.get(1,0)]=ev[2]
   if events:updates[(_text(trip.get(1)),_text(trip.get(3)))]=events
 except Exception:
  # Never perpetuate a stale delay indefinitely when the source fails.
  updates=hit[1] if hit and now-hit[0]<120 else {}
  with _lock:_cache['PKP-retry']=(now+60,None)
  return updates
 with _lock:_cache['PKP']=(now,updates)
 return updates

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
