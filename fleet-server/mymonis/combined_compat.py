"""Read-only combined profile. Source stop IDs are never overwritten."""
from pathlib import Path
from datetime import date,timedelta
from concurrent.futures import ThreadPoolExecutor,wait
from contextlib import closing
import copy,json,sqlite3,time,zlib,threading,urllib.request,urllib.parse,xml.etree.ElementTree as ET
try:from .mybus_compat import Compat,xml,selected
except ImportError:from mybus_compat import Compat,xml,selected
OFFSET=10000000
POOL=ThreadPoolExecutor(max_workers=8,thread_name_prefix='mks-read')
_LIVE_POOL=ThreadPoolExecutor(max_workers=6,thread_name_prefix='mks-live')
class MksService:
 def __init__(self):
  self.cache={};self.lock=threading.Lock();self.token=60;self.ping_at=-float('inf');self.last_error=''
  self.pending={};self.ping_lock=threading.Lock();self.retry_at=0
 def start(self,method,q):
  # Never queue an unbounded number of requests if MKS is unreachable.
  # Let a slow read finish and populate the cache after a caller times out.
  key=(method,tuple(sorted(q.items())))
  with self.lock:
   self.pending={k:v for k,v in self.pending.items() if not v.done()}
   if key in self.pending:return self.pending[key]
   if len(self.pending)>=6:return None
   worker=self._read if method=='GetDispatcherMessages' else self.get
   job=self.pending[key]=_LIVE_POOL.submit(worker,method,q)
   return job
 def get(self,method,q):
  if method=='GetDispatcherMessages':
   job=self.start(method,q)
   if job is None:raise TimeoutError()
   return job.result(timeout=.35)
  return self._read(method,q)
 def _read(self,method,q):
  key=(method,tuple(sorted(q.items())));now=time.monotonic()
  with self.lock:
   saved=self.cache.get(key)
   if saved and now-saved[0]<(5 if method=='GetVehicles' else 30):return saved[1]
  base='http://rj.mks.debica.pl/AndroidService/SchedulesService.svc/'
  def fetch(name,args,token):
   url=base+name+('?' + urllib.parse.urlencode(args) if args else '')
   request=urllib.request.Request(url,headers={'User-Agent':'myBusOnline','Age':str(token+sum(map(ord,'DEBIC')))})
   with urllib.request.urlopen(request,timeout=2.2) as r:return r.read(6000000)
  try:
   with self.ping_lock:
    if time.monotonic()<self.retry_at:raise OSError('PingService unavailable')
    if time.monotonic()-self.ping_at>60:
     try:self.token=int(ET.fromstring(fetch('PingService',{},60)).text)
     except Exception:
      self.retry_at=time.monotonic()+3
      raise
     self.ping_at=time.monotonic()
    token=self.token
   raw=fetch(method,q,token);ET.fromstring(raw);self.last_error=''
   with self.lock:
    if len(self.cache)>512:self.cache.clear()
    self.cache[key]=(time.monotonic(),raw)
   return raw
  except Exception as e:
   if getattr(e,'code',None)==429:
    delay=(getattr(e,'headers',None) or {}).get('Retry-After','')
    with self.ping_lock:
     self.retry_at=max(self.retry_at,time.monotonic()+(max(1,int(delay)) if delay.isdigit() else 15))
   self.last_error=type(e).__name__
   raise
MKS=MksService()

def monis_xml(raw):
 root=ET.fromstring(raw)
 for node in root.iter():
  if node.tag=='S':
   for k in ('i','i1','i2','id'):
    # kursy MKS w planerze mają przystanki 9000000+id MKS — wracają do id MKS z bazy telefonu
    if k in node.attrib and 9000000<=int(node.get(k))<OFFSET:node.set(k,str(int(node.get(k))-9000000))
    elif k in node.attrib and int(node.get(k))>=0:node.set(k,str(int(node.get(k))+OFFSET))
  if node.tag=='D':
   if node.get('i'):node.set('i',str(-int(node.get('i'))-1))
   if node.get('dd'):node.set('dd','MONIS:'+node.get('dd'))
  if node.tag=='V':
   if node.get('id'):node.set('id',str(-int(node.get('id'))-1))
   if node.get('wt'):node.set('wt','MONIS:'+node.get('wt'))
   if node.get('ik'):node.set('ik',str(-int(node.get('ik'))-1))
 return root

def map_mks(snapshot,lines):
 if __package__:from .technical_live import normalize_vehicle
 else:from technical_live import normalize_vehicle
 for vehicle in snapshot:
  normalize_vehicle(vehicle)
  line=vehicle.get('nr','').strip()
  upcoming=vehicle.get('nnr','').strip()
  if not line and upcoming and vehicle.get('ik','0') in ('','0'):
   # Native myBus filters on nr even for waiting vehicles. Keep ik=0,
   # preserve live coordinates and leave the future trip ID in nk.
   line=upcoming
   vehicle.set('nr',line)
   vehicle.set('wt',vehicle.get('nwt',''))
   vehicle.set('kr',vehicle.get('nkr',''))
   vehicle.set('op','Następny kurs: '+(vehicle.get('nop','').strip() or line))
   vehicle.set('ik','0')
  if not lines or line in lines:yield vehicle

class Combined:
 def __init__(self,app):
  self.app=app;self.monis=Compat(app);self.monis.include_mks=(app.root/'references/mks-current.sqlite').exists();self.info=json.loads((app.root/'data/mybus-combined-info.json').read_text(encoding='utf-8'))
  if not hasattr(app,'_sharedPlatforms'):
   with closing(sqlite3.connect((app.root/'data/mybus-combined.sqlite').resolve().as_uri()+'?mode=ro',uri=True)) as db:
    app._sharedPlatforms=dict(db.execute('SELECT monis_id,mks_id FROM SRG_STOP_LINKS'))
  self.platforms=app._sharedPlatforms
 def convert(self,raw):
  root=monis_xml(raw)
  if root.tag=='R' and root.get('t'):root.set('t','MONIS:'+root.get('t'))
  for node in root.iter('S'):
   for field in ('i','i1','i2','id'):
    value=node.get(field)
    if value and int(value)>=OFFSET:node.set(field,str(self.platforms.get(int(value)-OFFSET,int(value))))
  return root
 def connection(self,source,q,reference):
  root=self.convert(self.monis.connections(q)) if source=='MONIS' else ET.fromstring(MKS.get('GetConnections',q))
  delta=(date.fromisoformat(q['cDate'])-reference).days*86400
  for c in list(root):
   if c.tag!='C':continue
   if source=='MKS':
    # Current MKS emits G records and a separate service date; old 2.x expects S
    # records with a centered, chronological seconds axis. Keep the actual dates.
    walk_seconds=int(c.get('wdr','0'));walk_meters=int(c.get('wln','0'));ratio=walk_meters/walk_seconds if walk_seconds else 0
    if any(s.get('w')=='1' and int(s.get('cw','0'))*ratio>250 for s in c):root.remove(c);continue
    raw_gs=int(c.get('gs'));raw_ge=int(c.get('ge'));items=list(c)
    rides=[s for s in items if s.get('r') and s.get('dg')]
    def dated(s):return 86400+(date.fromisoformat(s.get('dg')[:10])-reference).days*86400+int(s.get('g','0'))%86400
    if rides:
     start=dated(rides[0])+raw_gs-int(c.get('js',raw_gs));end=dated(rides[-1])+raw_ge-int(c.get('je',raw_ge))
    else:start=86400+delta+raw_gs%86400;end=start+raw_ge-raw_gs
    c.set('gs',str(start));c.set('ge',str(end))
    previous=int(c.get('gs'))
    for index,s in enumerate(items):
     s.tag='S'
     if index==0:at=int(c.get('gs'))
     elif index==len(items)-1:at=int(c.get('ge'))
     elif s.get('dg'):
      at=86400+(date.fromisoformat(s.get('dg')[:10])-reference).days*86400+int(s.get('g','0'))%86400
     else:
      at=previous//86400*86400+int(s.get('g','0'))%86400
      while at<previous:at+=86400
     s.set('g',str(at));previous=at
    if not any(s.get('t')=='1' for s in items) and len(items)==2:
     # Pure walking also needs location sentinels in the legacy renderer.
     first=copy.deepcopy(items[0]);last=copy.deepcopy(items[-1]);c.insert(0,first);c.append(last)
     c.set('jdr','0');c.set('tdr',str(int(c.get('ge'))-int(c.get('gs'))))
   else:
    for k in ('gs','ge'):c.set(k,str(int(c.get(k))+delta))
    for s in c:
     if s.get('g') is not None:s.tag='S';s.set('g',str(int(s.get('g'))+delta))
  return root
 @staticmethod
 def query_at(q,seconds,reference):
  # Native protocol: reference day is centered on 86400.
  mins=(seconds-86400)//60;d=reference+timedelta(days=mins//1440)
  return dict(q,cDate=d.isoformat(),cStartHour=f'{mins%1440//60:02}:{mins%60:02}')
 @staticmethod
 def join(a,b,max_changes):
  if int(b.get('gs'))<int(a.get('ge'))+180:return None
  segments=sum(1 for c in (a,b) for s in c.findall('S') if s.get('t')=='1')
  changes=max(0,segments-1)
  if changes>max_changes:return None
  c=ET.Element('C',gs=a.get('gs'),ge=b.get('ge'),ss=a.get('ss','0'))
  for k in ('jdr','wdr','tln','wln'):c.set(k,str(int(a.get(k,'0'))+int(b.get(k,'0'))))
  c.set('tdr',str(int(b.get('ge'))-int(a.get('gs'))))
  # Replace A's final location sentinel with B's access leg, keeping its walking time.
  for n in list(a)[:-1] + list(b):c.append(copy.deepcopy(n))
  return c
 def connections(self,q):
  reference=date.fromisoformat(q.get('cDate') or self.app.now().date().isoformat());q=dict(q,cDate=reference.isoformat())
  result=ET.Element('CC');limit=getattr(self.app,'plan_timeout',3.0);deadline=time.monotonic()+limit+0.8
  direct={source:POOL.submit(self.connection,source,q,reference) for source in ('MONIS','MKS')}
  def report(source,future,started):
   import logging
   try:logging.warning('Planner %s: %d results in %.2fs',source,len(future.result()),time.monotonic()-started)
   except Exception:logging.exception('Planner %s failed',source)
  for source,future in direct.items():future.add_done_callback(lambda f,source=source,started=time.monotonic():report(source,f,started))
  wait(direct.values(),timeout=limit)
  for future in direct.values():
   if future.done():
    try:result.extend(list(future.result()))
    except Exception:
     import logging;logging.exception('Passenger planner source failed')
  # Cross-operator planning uses real source results at the same interchange point.
  # Dębica DA/PKP is a walking interchange, never an overwritten stop ID.
  # Gdy MKS jest w planerze (mks_trips), przesiadki MKS↔reszta liczy jeden planer — stary węzeł Dębica DA zbędny.
  if not self.monis.include_mks and int(q.get('nMaxTrans','1'))>0 and time.monotonic()<deadline:
   hub=self.app.network.stops[1];arrive=q.get('nSearchMode','0')=='1';first=[]
   for source in ('MONIS','MKS'):
    stage=dict(q,nLat1=str(hub['lat']) if arrive else q['nLat1'],nLng1=str(hub['lon']) if arrive else q['nLng1'],nLat2=q['nLat2'] if arrive else str(hub['lat']),nLng2=q['nLng2'] if arrive else str(hub['lon']))
    first.append((source,POOL.submit(self.connection,source,stage,reference)))
   wait([f for _,f in first],timeout=max(0,deadline-time.monotonic()))
   follow=[]
   for source,future in first:
    if not future.done():continue
    try:rows=list(future.result())[:2]
    except Exception:continue
    for row in rows:
     start=int(row.get('gs'))-180 if arrive else int(row.get('ge'))+180
     stage=self.query_at(q,start,reference)
     stage.update(nLat1=q['nLat1'] if arrive else str(hub['lat']),nLng1=q['nLng1'] if arrive else str(hub['lon']),nLat2=str(hub['lat']) if arrive else q['nLat2'],nLng2=str(hub['lon']) if arrive else q['nLng2'])
     follow.append((row,POOL.submit(self.connection,'MKS' if source=='MONIS' else 'MONIS',stage,reference)))
   wait([f for _,f in follow],timeout=max(0,deadline-time.monotonic()))
   for row,future in follow:
    if not future.done():continue
    try:other=list(future.result())
    except Exception:continue
    for item in other:
     joined=self.join(item,row,int(q.get('nMaxTrans','1'))) if arrive else self.join(row,item,int(q.get('nMaxTrans','1')))
     if joined is not None:result.append(joined)
  unique={}
  for c in result:
   identity=tuple((s.get('i'),s.get('r'),s.get('g')) for s in c.findall('S'));unique.setdefault(identity,c)
  options=list(unique.values())
  def changes(c):return max(0,sum(1 for s in c if s.get('t')=='1')-1)
  options=[c for c in options if not any(int(o.get('gs'))>=int(c.get('gs')) and int(o.get('ge'))<=int(c.get('ge')) and changes(o)<=changes(c) and (int(o.get('gs'))>int(c.get('gs')) or int(o.get('ge'))<int(c.get('ge')) or changes(o)<changes(c)) for o in options)]
  # To samo połączenie z planera i z serwera MKS: jedno (te same godziny i linie).
  seen=set();kept=[]
  for c in options:
   sig=(c.get('gs'),c.get('ge'),tuple((s.get('r') or '').strip() for s in c if s.get('t')=='1'))
   if sig in seen:continue
   seen.add(sig);kept.append(c)
  options=kept
  result=ET.Element('CC');result.extend(sorted(options,key=lambda c:(-int(c.get('gs')) if q.get('nSearchMode')=='1' else int(c.get('ge')),changes(c)))[:6]);return xml(result)
 def mks_timetable(self,sid,root,offline=False):
  live=root.findall('D')
  if len(live)<10 and not offline:return []
  last=max((int(d.get('t','0')) for d in live),default=-1)
  now=self.app.now();seconds=now.hour*3600+now.minute*60+now.second;out=[]
  months=['STYCZNIA','LUTEGO','MARCA','KWIETNIA','MAJA','CZERWCA','LIPCA','SIERPNIA','WRZEŚNIA','PAŹDZIERNIKA','LISTOPADA','GRUDNIA']
  db=sqlite3.connect('file:'+(self.app.root/'references/mks-current.sqlite').as_posix()+'?mode=ro',uri=True)
  try:
   notes={(n.strip(),o):txt.upper() for n,o,txt in db.execute('SELECT numer_lini,ozn_uwagi,tresc_uwag FROM UWAGI')}
   for offset,day in ((0,now.date()),(86400,now.date()+timedelta(days=1))):
    row=db.execute('SELECT td_rj FROM KALENDARZ WHERE dt_kal=?',(day.isoformat()+' 00:00:00',)).fetchone()
    if not row:continue
    skip=f'NIE KURSUJE {day.day} {months[day.month-1]}'
    for line,variant,deps,krn in db.execute('SELECT o.numer_lini,o.war_trasy,o.odjazdy,o.id_krn FROM ODJAZDY o WHERE o.bus_stop_id=? AND o.typ_dnia=?',(sid,row[0])).fetchall():
     k=db.execute('SELECT opis_tabl,kierunek FROM KIERUNKI WHERE numer=? AND war_trasy=?',(line,variant)).fetchone()
     if not k:continue
     parts=deps.split(',')
     for at,mark in zip(parts[::2],parts[1::2]):
      if not at.isdigit():continue
      t=int(at)+offset
      if t<=last or t<seconds:continue
      if mark and skip in notes.get((line.strip(),mark),''):continue
      uid=str(800000000+(zlib.crc32(f'{day}|{sid}|{line}|{variant}|{at}'.encode())&0x0fffffff))
      out.append(ET.Element('D',{'i':uid,'di':f'{krn}_0','n':'0','t':str(t),'r':line.strip(),'dd':k[1],'d':k[0],'p':'A','kn':''.join(ch for ch in mark if ch not in 'BKNZE'),'vr':str(t-seconds),'m':'3','v':f'{t//3600%24:02}:{t//60%60:02}','vn':'wg rozkładu','iks':day.strftime('%Y%m%d'),'ip':str(sid)}))
  finally:db.close()
  return sorted(out,key=lambda d:int(d.get('t')))
 def handle(self,method,q):
  if method=='PingService':return 'application/xml','<int>30</int>'
  if method=='CompareScheduleFile':return 'application/xml','<int>'+('1' if q.get('nIdWersja')==str(self.info['version']) and q.get('nGeneracja','1')=='1' else '0')+'</int>'
  if method=='GetScheduleFile':return 'application/octet-stream',(self.app.root/'data/mybus-combined.gz').read_bytes()
  if method=='GetConnections':return 'application/xml; charset=utf-8',self.connections(q)
  if not hasattr(self.app,'_combinedStops'):self.app._combinedStops={}
  if method=='GetTimeTableReal' and not q.get('_single') and 0<int(q.get('nBusStopId','0'))<20000000:
   sid=int(q['nBusStopId']);db=sqlite3.connect(self.app.root/'data/mybus-combined.sqlite')
   try:
    pairs=db.execute('SELECT monis_id,mks_id FROM SRG_STOP_LINKS WHERE '+('monis_id=?' if sid>=OFFSET else 'mks_id=?'),(sid-OFFSET if sid>=OFFSET else sid,)).fetchall()
   finally:db.close()
   members={sid}
   for own,other in pairs:members.update((own+OFFSET,other))
   if len(members)>1:
    result=ET.Element('Departures',time=self.app.now().strftime('%H:%M:%S'));notices=set();seen=set()
    futures=[POOL.submit(self.handle,method,dict(q,nBusStopId=str(i),nBusStopGroupId='0',_single='1')) for i in members];wait(futures,timeout=3.8)
    for future in futures:
     if not future.done():continue
     try:part=ET.fromstring(future.result()[1])
     except Exception:continue
     for d in part:
      if d.tag=='N':notices.add(d.text or '');continue
      identity=(d.get('r'),d.get('d'),d.get('t'),d.get('n'))
      if identity not in seen:seen.add(identity);result.append(d)
    departures=sorted(list(result),key=lambda d:int(d.get('t','86400')));result[:]=departures
    if notices:ET.SubElement(result,'N').text=' '.join(sorted(notices))
    return 'application/xml; charset=utf-8',xml(result)
  group_id=max(int(q.get('nBusStopGroupId','0')),int(q.get('nBusStopId','0')))
  if method=='GetTimeTableReal' and group_id>=20000000:
   db=sqlite3.connect(self.app.root/'data/mybus-combined.sqlite')
   try:row=db.execute('SELECT lst_id_przyst FROM wezly WHERE id=?',(group_id,)).fetchone()
   finally:db.close()
   if not row:
    # Older installed clients may still hold a removed blue interchange marker.
    return self.handle(method,dict(q,nBusStopId=str(group_id-10000000),nBusStopGroupId='0'))
   result=ET.Element('Departures',time=self.app.now().strftime('%H:%M:%S'));notices=set();seen=set()
   futures=[POOL.submit(self.handle,method,dict(q,nBusStopId=sid,nBusStopGroupId='0')) for sid in row[0].split(',')]
   wait(futures,timeout=3.8)
   for future in futures:
    if not future.done():continue
    try:root=ET.fromstring(future.result()[1])
    except Exception:continue
    for d in root:
     if d.tag=='N':notices.add(d.text or '');continue
     identity=(d.get('r'),d.get('d'),d.get('t'),d.get('n'))
     if identity not in seen:seen.add(identity);result.append(d)
   ET.SubElement(result,'N').text=' '.join(sorted(notices))
   departures=sorted(result.findall('D'),key=lambda d:int(d.get('t','86400')))
   for d in list(result):
    if d.tag=='D':result.remove(d)
   result.extend(departures)
   return 'application/xml; charset=utf-8',xml(result)
  if method=='GetDepartureInfo':
   sid=self.app._combinedStops.get(str(q.get('nUqTripId')))
   if sid:q=dict(q,nBusStopId=str(sid))
  args={k:v for k,v in q.items() if not k.startswith('_')};use_monis=False
  if method=='GetTimeTableReal':
   sid=int(q.get('nBusStopId','0'));use_monis=sid>=OFFSET
   if use_monis:args['nBusStopId']=str(sid-OFFSET)
  elif method in ('GetDepartureInfo','GetRouteVariantWithTransitPoints','GetVehicleTimeTable'):
   variant=q.get('cRouteVariant','');uid=q.get('nIdKursu',q.get('nUqTripId','0'));use_monis=variant.startswith('MONIS:') or (uid.lstrip('-').isdigit() and int(uid)<0)
   if method=='GetVehicleTimeTable' and uid=='0':use_monis=any(str(v.get('number'))==str(q.get('nNb')) and v.get('online') and any(self.monis.matches(v,t) for t in self.app.network.trips) for v in self.monis.rows())
   if use_monis:
    if variant:args['cRouteVariant']=variant.removeprefix('MONIS:')
    if uid.lstrip('-').isdigit() and int(uid)<0:args['nUqTripId' if method=='GetDepartureInfo' else 'nIdKursu']=str(-int(uid)-1)
    if q.get('nBusStopId'):
     sid=int(q['nBusStopId']);args['nBusStopId']=str(sid-OFFSET if sid>=OFFSET else next((own for own,mks in self.platforms.items() if mks==sid),sid))
  elif method=='GetVehicles':
   fields=('cRouteLst','cDirLst','cTrackLst','cIdLst','cNbLst','cKrsLst')
   if all(str(args.get(k,'')).strip().lower()=='%none%' for k in ('cRouteLst','cDirLst')) and not any(args.get(k) for k in ('cNbLst','cIdLst','cKrsLst')):
    return 'application/xml; charset=utf-8','<VL/>'
   args={k:('' if k in fields and str(v).strip().lower() in ('%none%','null') else v) for k,v in args.items()}
   q=args
   # Each source receives only the selected lines/variants belonging to it.
   mine={k:v for k,v in args.items()};theirs={k:v for k,v in args.items()}
   mks_lines=getattr(self.app,'_mksVehicleLines',None)
   if mks_lines is None:
    with closing(sqlite3.connect('file:'+(self.app.root/'references/mks-current.sqlite').as_posix()+'?mode=ro',uri=True)) as db:
     mks_lines=self.app._mksVehicleLines={line.strip() for line, in db.execute('SELECT DISTINCT numer FROM kierunki')}
   for field in ('cRouteLst','cDirLst','cTrackLst'):
    # Profil „Wszystko”: linie pociągów, FlixBusa i autobusów KMŁ też należą do tej strony (nie do MKS).
    extra=getattr(self.app,'_extraLineNames',None)
    if extra is None:extra=self.app._extraLineNames={self.monis.line(t) for t in self.app.network.trips}
    values=selected(q.get(field));own={x for x in values if x.startswith(('MONIS:','MPK ','PKS ')) or x in {'Dęb.–Gr.','Dęb.–Rz.','Rop.–Brz.','MONIS'} or (field=='cRouteLst' and x in extra)}
    mine[field]=','.join(x.removeprefix('MONIS:') for x in own);theirs[field]=','.join((values-own)|({x for x in values if x in mks_lines} if field=='cRouteLst' else set()))
   for field in ('cKrsLst','cIdLst'):
    values=selected(q.get(field));mine[field]=','.join(str(-int(x)-1) for x in values if x.lstrip('-').isdigit() and int(x)<0);theirs[field]=','.join(x for x in values if not x.startswith('-'))
   # A controller can still run an older MKS variant absent from the phone's
   # current timetable. Keep the chosen line, but do not constrain it to only
   # the freshly downloaded variant IDs. MONIS filters remain untouched.
   unfiltered=not any(selected(q.get(k)) for k in ('cRouteLst','cDirLst','cTrackLst','cIdLst','cNbLst','cKrsLst'))
   request_mks=unfiltered or any(theirs.get(k) for k in ('cRouteLst','cDirLst','cTrackLst','cIdLst','cNbLst','cKrsLst'))
   request_own=unfiltered or any(mine.get(k) for k in ('cRouteLst','cDirLst','cTrackLst','cIdLst','cNbLst','cKrsLst'))
   # A map's downloaded direction/track lists cannot describe every older RJ.
   # Retain line, vehicle and live-course constraints, but never reject live
   # MKS positions merely because their variant is absent from the phone.
   theirs['cDirLst']='';theirs['cTrackLst']=''
   # Start MKS before the independent controller and GTFS reads. All clients
   # selecting just lines share one snapshot, including on a cold start.
   deadline=time.monotonic()+.55
   shared=not any(theirs.get(k) for k in ('cIdLst','cNbLst','cKrsLst'))
   job=MKS.start(method,dict.fromkeys(fields,'') if shared else theirs) if request_mks else None
   result=self.convert(self.monis.vehicles(mine)) if request_own else ET.Element('VL')
   if job is not None:
    try:
     snapshot=ET.fromstring(job.result(timeout=max(0,deadline-time.monotonic())))
     result.extend(map_mks(snapshot,selected(theirs.get('cRouteLst'))) if shared else snapshot)
    except Exception:pass
   return 'application/xml; charset=utf-8',xml(result)
  elif method=='GetDispatcherMessages':
   try:return 'application/xml; charset=utf-8',MKS.get(method,q)
   except Exception:return 'application/xml','<R/>'
  else:return None
  if use_monis:
   reply=self.monis.handle(method,args)
   if not reply:return None
   root=self.convert(reply[1])
   if method=='GetTimeTableReal':
    for d in root.findall('D'):self.app._combinedStops[d.get('i')]=int(q['nBusStopId'])
   return reply[0],xml(root)
  if method=='GetRouteVariantWithTransitPoints':
   # The live course ID is authoritative even when the phone has a newer
   # timetable with the same line/variant ID. Do not substitute its new path.
   try:live_course=int(args.get('nIdKursu','0'))>0
   except ValueError:live_course=False
   if live_course:args.update(cRoute='',cRouteVariant='',nIdPodm='-1')
  try:
   if method=='GetTimeTableReal':
    job=MKS.start(method,args)
    if job is None:raise TimeoutError()
    raw=job.result(timeout=.8)
   else:raw=MKS.get(method,args)
   if method=='GetTimeTableReal':
    root=ET.fromstring(raw)
    for d in root.findall('D'):self.app._combinedStops[d.get('i')]=int(q['nBusStopId'])
    # Użytkownik 2026-12-07: wszystkie odjazdy bez limitu. Serwer MKS zwraca najwyżej 10 — dalsze
    # dopisujemy z pobranego rozkładu MKS (dziś i jutro), tylko późniejsze od ostatniego z MKS.
    extra=self.mks_timetable(int(q['nBusStopId']),root)
    if extra:
     root.extend(extra)
     for d in extra:self.app._combinedStops[d.get('i')]=int(q['nBusStopId'])
     return 'application/xml; charset=utf-8',xml(root)
   return 'application/xml; charset=utf-8',raw
  except Exception:
   if method=='GetTimeTableReal':
    root=ET.Element('Departures',time=self.app.now().strftime('%H:%M:%S'))
    ET.SubElement(root,'N').text='Brak bieżących danych MKS. Godziny według pobranego rozkładu.'
    try:
     sid=int(q['nBusStopId'])
     for row in self.mks_timetable(sid,root,offline=True):
      self.app._combinedStops[row.get('i')]=sid
      root.append(row)
    except (OSError,sqlite3.Error,ValueError,KeyError):pass
    return 'application/xml; charset=utf-8',xml(root)
   raise ValueError('Brak połączenia z MKS')
