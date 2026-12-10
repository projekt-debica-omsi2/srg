"""Pociągi i FlixBus do profilu „wszystko” (użytkownik 2026-12-07 23:34–23:36).

Z ogólnopolskiego/europejskiego GTFS bierzemy tylko przystanki w regionie (bbox) i tylko te kursy, które
zatrzymują się w regionie na co najmniej dwóch przystankach. Identyfikatory przystanków są stabilne
(base + skrót z stop_id). Czas FlixBus w GTFS jest w UTC — przeliczany na Europe/Warsaw osobno dla każdej daty.
"""
from pathlib import Path
from datetime import date,datetime,timedelta,timezone
from zoneinfo import ZoneInfo
import csv,io,zipfile,hashlib

WARSAW=ZoneInfo('Europe/Warsaw')
REGION=(49.55,50.45,20.6,22.75)   # Tarnów–Dębica–Rzeszów–Jasło–Mielec z zapasem

def _rows(z,name):
 if name not in z.namelist():return []
 return csv.DictReader(io.TextIOWrapper(z.open(name),encoding='utf-8-sig',newline=''))

def _minutes(s):
 h,m,sec=map(int,s.split(':'));return h*60+m+sec/60

def import_region(path,source,base,operator,line_name,today=None,bbox=REGION,utc=False,days=60,full=True,whole_routes=False):
 # full: całe trasy kursów (użytkownik 2026-12-08 06:04 „wszystkie linie mają być”, bez ucinania); bbox=None: wszystkie kursy.
 today=today or date.today();first=today-timedelta(days=1);last=today+timedelta(days=days)
 with zipfile.ZipFile(path) as z:
  stops={};allstops={}
  for s in _rows(z,'stops.txt'):
   try:lat,lon=float(s['stop_lat']),float(s['stop_lon'])
   except ValueError:continue
   if bbox is None or bbox[0]<=lat<=bbox[1] and bbox[2]<=lon<=bbox[3]:stops[s['stop_id']]=dict(s,lat=lat,lon=lon)
   allstops[s['stop_id']]=dict(s,lat=lat,lon=lon)
  inside={};final={};names={s['stop_id']:s['stop_name'] for s in _rows(z,'stops.txt')}
  for st in _rows(z,'stop_times.txt'):
   seqno=int(st['stop_sequence']);old=final.get(st['trip_id'])
   if old is None or seqno>old[0]:final[st['trip_id']]=(seqno,st['stop_id'])
   if st['stop_id'] in stops:inside.setdefault(st['trip_id'],[]).append(st)
  inside={t:v for t,v in inside.items() if len(v)>=2}
  dates={}
  for c in _rows(z,'calendar.txt'):
   d=max(first,date(int(c['start_date'][:4]),int(c['start_date'][4:6]),int(c['start_date'][6:])));end=min(last,date(int(c['end_date'][:4]),int(c['end_date'][4:6]),int(c['end_date'][6:])))
   flags=[c[k] for k in ('monday','tuesday','wednesday','thursday','friday','saturday','sunday')];active=dates.setdefault(c['service_id'],set())
   while d<=end:
    if flags[d.weekday()]=='1':active.add(d)
    d+=timedelta(days=1)
  for c in _rows(z,'calendar_dates.txt'):
   d=date(int(c['date'][:4]),int(c['date'][4:6]),int(c['date'][6:]))
   if not first<=d<=last:continue
   active=dates.setdefault(c['service_id'],set())
   if c['exception_type']=='1':active.add(d)
   else:active.discard(d)
  alltrips=list(_rows(z,'trips.txt'))
  # whole_routes: wszystkie kursy linii dotykającej regionu (użytkownik 2026-12-08 06:07: Flix całe linie)
  touching={t['route_id'] for t in alltrips if t['trip_id'] in inside} if whole_routes else set()
  trips={t['trip_id']:t for t in alltrips if (t['trip_id'] in inside or t['route_id'] in touching) and dates.get(t['service_id'])}
  routes={r['route_id']:r for r in _rows(z,'routes.txt')}
  agencies={a['agency_id']:a for a in _rows(z,'agency.txt')}
  if full:
   inside={t:[] for t in trips}
   for st in _rows(z,'stop_times.txt'):
    if st['trip_id'] in inside and st['stop_id'] in allstops:inside[st['trip_id']].append(st)
   stops=allstops
 used={st['stop_id'] for t in trips for st in inside[t]}
 mapping={};taken=set()
 for sid in sorted(used):   # stabilny skrót; przy kolizji kolejny wolny numer
  n=int(hashlib.sha256((source+':'+sid).encode()).hexdigest()[:8],16)%900000
  while n in taken:n=(n+1)%900000
  taken.add(n);mapping[sid]=base+n
 if len(set(mapping.values()))!=len(mapping):raise ValueError('Stable stop ID collision')
 out=[]
 for tid,t in trips.items():
  seq=sorted(inside[tid],key=lambda s:int(s['stop_sequence']));r=routes.get(t['route_id'],{})
  groups={}
  for d in sorted(dates[t['service_id']]):
   shift=0
   if utc:   # godzina UTC -> lokalna wg pierwszego odjazdu kursu tego dnia
    dep=_minutes(seq[0]['departure_time']);moment=datetime(d.year,d.month,d.day,tzinfo=timezone.utc)+timedelta(minutes=dep)
    shift=int(moment.astimezone(WARSAW).utcoffset().total_seconds()//60)
   groups.setdefault(shift,[]).append(d)
  for shift,ds in groups.items():
   route=[];ok=True
   for st in seq:
    stop=stops[st['stop_id']]
    dep=_minutes(st['departure_time'] or st['arrival_time'])+shift;arr=_minutes(st['arrival_time'] or st['departure_time'])+shift
    route.append({'id':mapping[st['stop_id']],'sourceStopId':st['stop_id'],'source':source,'name':stop['stop_name'],'lat':stop['lat'],'lon':stop['lon'],'time':'%02d:%02d'%(int(dep)//60%24,int(dep)%60),'departureMinutes':dep,'arrivalMinutes':arr,'pickup':st.get('pickup_type') or '0','dropOff':st.get('drop_off_type') or '0','seq':int(st['stop_sequence'])})
   # Lokalny dzień: kurs startujący po północy czasu lokalnego (a przed północą UTC) przesuwa się na kolejną datę.
   day_shift=int(route[0]['departureMinutes']//1440) if route[0]['departureMinutes']>=1440 else 0
   if day_shift:
    for s in route:s['departureMinutes']-=1440*day_shift;s['arrivalMinutes']-=1440*day_shift
    ds=[d+timedelta(days=day_shift) for d in ds]
   suffix='' if len(groups)==1 else '@'+str(shift)
   service=source+':'+t['service_id']+suffix+(('+'+str(day_shift)) if day_shift else '')
   number=line_name(t,r,agencies.get(r.get('agency_id'),{}))
   out.append({'id':source+':'+tid+suffix,'source':source,'sourceTripId':tid,'lineId':source+':'+(t['route_id']),'lineNumber':number,'operator':operator(t,r,agencies.get(r.get('agency_id'),{})),
    'direction':t.get('trip_headsign') or names.get(final.get(tid,(0,''))[1]) or route[-1]['name'],'departure':route[0]['time'],'arrival':'%02d:%02d'%(int(route[-1]['arrivalMinutes'])//60%24,int(route[-1]['arrivalMinutes'])%60),
    'serviceCode':service,'serviceDates':[d.isoformat() for d in ds],'utcShift':shift,'dayShift':day_shift,'route':route,'shapeId':'','aliases':[],'tripShortName':t.get('trip_short_name','')})
 return {'source':source,'sha256':hashlib.sha256(Path(path).read_bytes()).hexdigest(),'trips':out,'shapes':{},'routes':len({t['route_id'] for t in trips.values()}),'stops':len(used),'importDate':today.isoformat()}

def trains(path,today=None):
 def line(t,r,a):return (r.get('agency_id') or 'PKP')+' '+(r.get('route_short_name') or '').strip()
 def operator(t,r,a):return a.get('agency_name') or 'Kolej'
 return import_region(path,'PKP',3000000,operator,line,today)

def flixbus(path,today=None):
 def line(t,r,a):return (r.get('route_short_name') or 'FlixBus').strip()
 def operator(t,r,a):return 'FlixBus'
 return import_region(path,'FLIX',4000000,operator,line,today,utc=True,whole_routes=True)
