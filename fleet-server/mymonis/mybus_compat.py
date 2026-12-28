"""MONIS adapter for the supplied test APK's read-only timetable protocol."""
import math,re,sqlite3,hashlib,threading
from datetime import datetime,date,timedelta
from pathlib import Path
import xml.etree.ElementTree as ET
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
try:from .transport_types import on_tracks
except ImportError:from transport_types import on_tracks
try:from . import regional_live as live
except ImportError:import regional_live as live
VERSION=50
_FLEET_POOL=ThreadPoolExecutor(max_workers=3,thread_name_prefix='mybus-fleet')
_FLEET_LOCK=threading.Lock()
SHORT={'Dębica - Grudna':'MONIS','Dębica - Rzeszów':'MONIS','Brzeziny Berdechów - Ropczyce':'MONIS'}
def xml(node):return ET.tostring(node,encoding='unicode',short_empty_elements=True)
def selected(value):return {x.strip(" []'\"") for x in str(value or '').split(',') if x.strip(" []'\"")}
class Compat:
 def __init__(self,app):
  self.app=app
  if not hasattr(app,'_compatInfo'):app._compatInfo={}
  if not hasattr(app,'_patternTrips'):
   patterns={}
   for trip in app.network.trips:patterns.setdefault(trip['_pattern'],[]).append(trip)
   app._patternTrips=patterns
  if not hasattr(app,'_compatVehicleTrips'):app._compatVehicleTrips={}
 def days(self):
  d=self.app.now().date();return (d,d+timedelta(days=1))
 def database(self):
  path=self.app.root/'data/mybus-monis-server.sqlite'
  if not path.exists():path=self.app.root/'data/mybus-monis.sqlite'
  c=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True);c.row_factory=sqlite3.Row;return closing(c)
 def line(self,t,n=None):
  if t.get('_rtLine'):return t['_rtLine']
  name=(n or self.app.network).lines[t['_line']]['name'];return SHORT.get(name,name)
 def matches(self,vehicle,trip):
  p=vehicle.get('payload') or {}
  return any(str(p.get('duty')) in (str(a['duty']),str(a['label'])) and str(p.get('tripNo'))==str(a['tripNo']) for a in trip.get('aliases',[])) and (not p.get('departure') or p['departure']==trip['departure'])
 def rows(self):
  provider=getattr(self.app,'controller_provider',None) or self.app.vehicle_provider
  if not provider:return []
  # On a passenger node the fleet provider goes back over the LAN. Let
  # it populate its own cache, but never block all map and stop requests.
  with _FLEET_LOCK:
   previous,job=getattr(self.app,'_fleetRead',(None,None))
   if previous is not provider or job is None or job.done():
    job=_FLEET_POOL.submit(provider)
    self.app._fleetRead=(provider,job)
  try:return job.result(timeout=.25)
  except OSError:return []
 def departures(self,q):
  now=self.app.now();sid=self.app.network.canonical_stop(int(q.get('nBusStopId','0')));seconds=now.hour*3600+now.minute*60+now.second
  root=ET.Element('Departures',time=now.strftime('%H:%M:%S'))
  ET.SubElement(root,'N').text='Godziny bez zgłoszenia pojazdu są godzinami rozkładowymi.'
  result=[];fleet=self.rows();rt_snapshot=None
  with self.database() as origin_db:
   origins_by_pattern={}
   if origin_db.execute("SELECT 1 FROM sqlite_master WHERE name='SRG_COURSE_ORIGINS'").fetchone():
    for pattern,origin in origin_db.execute("SELECT variant,origin FROM SRG_COURSE_ORIGINS WHERE line='MONIS'"):origins_by_pattern.setdefault(pattern,[]).append(origin)
  try:from .engine import service
  except ImportError:from engine import service
  net=self.app.network
  if not hasattr(self.app,'_localStops'):
   stops={}
   for t in net.trips:
    if self.line(t)!='MONIS':continue
    for i,stop in enumerate(t['route'][:-1]):stops.setdefault(stop['id'],[]).append((t,i))
   self.app._localStops=stops
  # Use one controller snapshot per request. Only activation-only trips
  # can suppress a scheduled run, irrespective of the GTFS library size.
  import copy
  rules=copy.copy(net)
  rules.live_provider=lambda:fleet
  if not hasattr(self.app,'_detourTrips'):
   self.app._detourTrips=[t for t in net.trips if t.get('activationOnly')]
  rules.trips=self.app._detourTrips
  local=self.app._localStops.get(sid,[])
  notes=set()
  # Użytkownik 2026-12-07: najbliższe odjazdy także z następnego dnia (jak MKS: t=86400+sekundy), cała lista bez limitu.
  for offset,day in ((0,now.date()),(86400,now.date()+timedelta(days=1))):
   with self.database() as c:
    transport=',k.transport AS transport' if getattr(self.app,'_boardOnly',False) else ''
    rows=c.execute('SELECT o.*,k.opis_tabl AS kierunek'+transport+' FROM odjazdy o JOIN kierunki k ON k.numer=o.numer_lini AND k.war_trasy=o.war_trasy JOIN kalendarz d ON d.td_rj=o.typ_dnia WHERE o.bus_stop_id=? AND d.dt_kal=?',(sid,day.isoformat()+' 00:00:00')).fetchall()
   rows=list(rows)
   known={(r['war_trasy'],int(v)) for r in rows if r['numer_lini']=='MONIS' for v in r['odjazdy'].split(',')[::2] if v.isdigit()}
   for t,i in local:
    times=net.timed(t)
    if t.get('activationOnly') and offset:continue
    if t.get('activationOnly') and not rules.enabled(t,day):
     notes.add("MONIS → "+t['direction']+" · wariant tylko po aktywacji przez kierowcę")
     continue
    if not t.get('activationOnly') and (not service(t,day) or not rules.enabled(t,day)):continue
    at=times[i]

    if at is None and t.get('activationOnly'):
     notes.add("MONIS → "+t['direction']+" · "+str(t.get('duty') or t['aliases'][0]['duty'])+" · godzina nieustalona")
     continue
    estimated=at is None
    if estimated:
     left=next((k for k in range(i-1,-1,-1) if times[k] is not None),None)
     right=next((k for k in range(i+1,len(times)) if times[k] is not None),None)
     if left is None or right is None:
      notes.add("MONIS → "+t['direction']+" · brak godziny")
      continue
     at=round(times[left]+(times[right]-times[left])*(i-left)/(right-left))
    if (t['_pattern'],at*60) in known:continue
    known.add((t['_pattern'],at*60))
    rows.append(dict(odjazdy=str(at*60)+',',kierunek=t['direction'],war_trasy=t['_pattern'],numer_lini='MONIS',localTrip=t,estimated=estimated))
   seen=set();by_pattern={}
   for row in rows:
    pattern=row['war_trasy']
    if 'localTrip' not in row.keys() and pattern not in by_pattern:
     # Compute each candidate's service and times once per day and stop,
     # even when this variant runs hundreds of times. Preserve loop visits.
     candidates=self.app._patternTrips.get(pattern,[])
     enabled=[t for t in candidates if rules.enabled(t,day)]
     hours={}
     for t in enabled:
      if not service(t,day):continue
      times=net.timed(t)
      for when in {(times[i] or 0)*60 for i,s in enumerate(t['route']) if s['id']==sid}:
       hours.setdefault(when,[]).append(t)
     by_pattern[pattern]=hours if enabled or not candidates else None
    if 'localTrip' not in row.keys() and by_pattern[pattern] is None:continue
    for value in row['odjazdy'].split(',')[::2]:
     if not value.isdigit():continue
     at=int(value);direction=row['kierunek'];pattern=row['war_trasy'];key=(at,direction,row['numer_lini'],pattern)
     # Prefer the known full route when the original departures repeat the same time.
     if key in seen:continue
     seen.add(key)
     matching=[row['localTrip']] if 'localTrip' in row.keys() else by_pattern[pattern].get(at,[])
     actual=[v for v in fleet if v.get('online') and not v.get('simulation') and not v.get('estimated') and any(self.matches(v,t) for t in matching)] if not offset else []
     observations=actual or [None]
     # Pociągi: prognoza PKP PLK (GTFS-RT TripUpdates). Bez pozycji — tylko przesunięcie godziny.
     train=next((t for t in matching if t.get('source')=='PKP'),None) if not offset and not actual else None
     delay=None
     if train:
      try:
       try:from .rzeszow_rt import train_delay
       except ImportError:from rzeszow_rt import train_delay
       index=next(i for i,s in enumerate(train['route']) if s['id']==sid and (self.app.network.timed(train)[i] or 0)*60==at)
       delay=train_delay(train,day,index)
      except Exception:delay=None
     rt_vehicle=None;rt_trip=None
     if not offset and not actual and not train:
      buses=[t for t in matching if t.get('source') in live.rt.FEEDS]
      if buses:
       if rt_snapshot is None:rt_snapshot=live.departure_snapshot(net)
       for t in buses:
        row_rt=live.prediction_for(rt_snapshot,t,day)
        if row_rt is None:continue
        point=next((x for x in t['route'] if x['id']==sid and x.get('departureMinutes') is not None and round(x['departureMinutes']*60)==at),{})
        delay=live.stop_delay(row_rt,point,day,at)
        if row_rt.get('number') is not None:rt_vehicle=row_rt
        if rt_vehicle is not None or delay is not None:
         rt_trip=t
         break
     for v in observations:
      predicted=at;vehicle='0';mode=0
      if rt_vehicle is not None:vehicle=str(rt_vehicle['number']);mode=2
      if delay is not None:predicted+=delay
      if v:
       try:from .engine import vehicle_state,minute
       except ImportError:from engine import vehicle_state,minute
       matched=next(t for t in matching if self.matches(v,t))
       state=vehicle_state(v.get('payload'),matched);vehicle=str(v['number']);mode=2
       # The online driver's clock deviation is independent of GPS fix age or
       # distance to the first stop. Do not silently revert to scheduled time.
       if state['shift'] is not None:predicted+=state['shift']
      predicted+=offset
      if predicted<seconds:continue
      hhmm=f'{predicted//3600%24:02}:{predicted//60%60:02}'
      identity='|'.join(map(str,(day,sid,row['numer_lini'],pattern,at,vehicle)))
      uid=str(int.from_bytes(hashlib.sha256(identity.encode()).digest()[:4],'big')&0x3fffffff)
      attrs={'i':uid,'t':str(predicted),'d':direction,'dd':pattern,'n':vehicle,'r':row['numer_lini'],'m':str(mode),'v':hhmm,'p':'T' if any(on_tracks(t) for t in matching) else 'A','vn':('Sterownik online '+vehicle) if mode else 'wg rozkładu','vr':'-1','iks':day.strftime('%Y%m%d')}
      if 'transport' in row.keys() and row['transport']=='T':attrs['p']='T'
      if q.get('_lcd') is True:
       attrs['rt']='1' if delay is not None or (v and state['shift'] is not None) else '0'
       active=matched if v else rt_trip or train or (matching[0] if len(matching)==1 else None)
       if active:
        point=next((s for s in active['route'] if s['id']==sid and s.get('departureMinutes') is not None and round(s['departureMinutes']*60)==at),None)
        if point and point.get('arrivalMinutes') is not None:
         attrs['arr']=str(round(point['arrivalMinutes']*60)+predicted-at)
      if 'estimated' in row.keys() and row['estimated']:
       attrs['vn']='Godzina szacowana · '+attrs['vn'].replace('wg rozkładu','MONIS')
       attrs['d']+=' (ok.)'
      if row['numer_lini']=='MONIS':
       origins=origins_by_pattern.get(pattern,[])
       if origins:attrs['vn']+=' · Początek kursu: '+' / '.join(origins)
      duties=sorted({str(t.get('duty')) for t in matching if t.get('duty')})
      if duties:attrs['vn']+=' · Kursówka: '+' / '.join(duties)
      if rt_vehicle is not None:
       attrs['vn']='GTFS-RT przewoźnika'
       self.app._compatVehicleTrips[uid]=dict(rt_trip,_rtDelay=delay or 0,_rtNumber=rt_vehicle['label'])
      elif rt_trip is not None and delay is not None:
       attrs['vn']='Prognoza GTFS-RT · '+rt_trip['operator']
       self.app._compatVehicleTrips[uid]=dict(rt_trip,_rtDelay=delay,_rtNumber='',_rtLabel=attrs['vn'])
      if delay is not None and not v and train is not None:
       attrs['vn']=('opóźnienie %d min' % round(delay/60) if delay>=60 else 'punktualnie')+(' wg KMŁ' if 'KML' in train.get('sourceTripId','') else ' wg PKP PLK')
       self.app._compatVehicleTrips[uid]=dict(train,_rtDelay=delay,_rtNumber='',_rtLabel='prognoza PKP PLK')
      self.app._compatInfo[uid]=(day,sid,attrs,at)
      result.append((predicted,attrs))
  if notes:root.find('N').text+=' '+'; '.join(sorted(notes))
  for _,attrs in sorted(result,key=lambda r:r[0]):ET.SubElement(root,'D',attrs)
  if len(self.app._compatInfo)>4096:self.app._compatInfo={k:v for k,v in list(self.app._compatInfo.items())[-2048:]}
  if len(self.app._compatVehicleTrips)>4096:self.app._compatVehicleTrips=dict(list(self.app._compatVehicleTrips.copy().items())[-2048:])
  return xml(root)
 def vehicles(self,q):
  root=ET.Element('VL');routes=selected(q.get('cRouteLst'));numbers=selected(q.get('cNbLst'))|selected(q.get('cIdLst'));variants=selected(q.get('cDirLst'))|selected(q.get('cTrackLst'));ids=selected(q.get('cKrsLst'));courses=[self.app._compatInfo[i] for i in ids if i in self.app._compatInfo and self.app._compatInfo[i][0] in self.days()]
  # Match the user's selected route. Never turn absent GPS into a measured position.
  filtered=bool(routes or numbers or variants or courses)
  if routes=={'%none%'}:return xml(root)
  if routes and routes.intersection(('Dęb.–Gr.','Dęb.–Rz.','Rop.–Brz.')):routes.add('MONIS')
  known=self.app.network.patterns
  def accepts_variant(variant):
   return not variants or variant in variants or (bool(routes) and not any(v in known and self.app.network.lines[known[v]['line']]['name'] in routes for v in variants))
  for v in self.rows():
   p=v.get('payload') or {}
   if not v.get('online') or v.get('simulation') or v.get('estimated'):continue
   if not all(isinstance(p.get(k),(float,int)) and math.isfinite(p[k]) for k in ('lat','lon')):continue
   idle=p.get('duty') in (None,'') and p.get('tripNo') in (None,'') and not p.get('route') and p.get('direction') in (None,'','Bez kursu')
   if idle:
    if numbers and str(v['number']) not in numbers:continue
    attrs={k:'' for k in ['id','nb','nr','wt','kr','op','ik','lp','dp','dw','x','y','px','py','o','s','p','nk','is','vt','c','nnr','nwt','nop','nkr','nap','kwi']}
    attrs.update(id=str(v['number']),nb=str(v['number']),nr='',wt='',kr='',op='Bez kursu',ik='0',lp='0',dp='0',dw='0',x=str(p['lon']),y=str(p['lat']),px=str(p['lon']),py=str(p['lat']),o='0',s='0',p='A',nk='0',vt='A',c='',nap='0',kwi='')
    attrs['is']='0'
    ET.SubElement(root,'V',attrs);continue
   trip=next((t for t in self.app.network.trips if self.matches(v,t)),None)
   if not trip:
    # A controller on an older duty still has a measured position. Keep its
    # advertised line or match the local operator; do not attach a made-up trip.
    reported=str(p.get('lineNumber') or p.get('line') or '').strip()
    if courses or (numbers and str(v['number']) not in numbers):continue
    if routes and reported not in routes and not (not reported and 'MONIS' in routes):continue
    if variants and not routes and not numbers:continue
    ET.SubElement(root,'V',dict(id=str(v['number']),nb=str(v['number']),nr=reported,wt='',kr='',op=str(p.get('direction') or 'Brak dopasowania RJ'),ik='0',lp='0',dp='0',dw='0',x=str(p['lon']),y=str(p['lat']),px=str(p['lon']),py=str(p['lat']),o='0',s='0',p='A',nk='0',vt='A',kwi=str(p.get('duty') or ''),**{'is':'0'}))
    continue
   try:from .engine import vehicle_state,minute
   except ImportError:from engine import vehicle_state,minute
   meta=vehicle_state(p,trip)
   line=self.line(trip)
   if routes and line not in routes:continue
   if numbers and str(v['number']) not in numbers:continue
   if not accepts_variant(trip['_pattern']):continue
   if courses and not any(info[2]['dd']==trip['_pattern'] and any(s['id']==info[1] and (self.app.network.timed(trip)[i] or 0)*60==info[3] for i,s in enumerate(trip['route'])) for info in courses):continue
   attrs={k:'' for k in ['id','nb','nr','wt','kr','op','ik','lp','dp','dw','x','y','px','py','o','s','p','nk','is','vt','c','nnr','nwt','nop','nkr','nap','kwi']}
   description='Odchyłka: '+meta['delay']+' · Aktualny: '+meta['currentStop']+' · Następny: '+meta['nextStop']
   attrs.update(id=str(v['number']),nb=str(v['number']),nr=line,wt=trip['_pattern'],kr='T',op=trip['direction'],ik='0',lp=str(meta['index']+1 if meta['index'] is not None else 0),dp='0',dw='0',x=str(p['lon']),y=str(p['lat']),px=str(p['lon']),py=str(p['lat']),o=str(meta['signed'] or 0),s='0',p='A',nk='0',vt='A',c='',nnr='',nwt='',nop='',nkr='',nap='0',kwi='')
   attrs['kwi']=str(p.get('duty') or trip.get('duty') or '');attrs['is']='0';ET.SubElement(root,'V',attrs)
   course=str(0x40000000+self.app.network.trips.index(trip));self.app._compatVehicleTrips[course]=trip
   # Native myBus draws its waiting clock when ik=0. Keep x/y untouched:
   # waiting for the timetable is independent of the actual GPS position.
   minute_now=self.app.now().hour*60+self.app.now().minute+self.app.now().second/60
   start=trip['route'][0].get('departureMinutes')
   if start is None:start=minute(trip.get('departure'))
   waiting=p.get('coursePhase') in ('waiting','paused') or p.get('paused') is True or (meta['index']==0 and start is not None and 0<start-minute_now<18*60)
   root[-1].set('ik','0' if waiting else course)
  sources=getattr(self.app,'_gpsLines',None)
  if sources is None:
   sources={self.line(t) for t in self.app.network.trips if t.get('source')}
   self.app._gpsLines=sources
  # The small base profile contains an optional MPK/PKS transfer network.
  # Local-only requests should never force its construction.
  if (filtered or sources) and (not routes or routes.intersection(sources) or any(x.startswith(('MPK ','PKS ')) for x in routes)):
   if live.rail_index(self.app.network)[0]:live.rt.train_updates()
   for attrs in self.rzeszow_vehicles(routes,numbers,variants,courses):ET.SubElement(root,'V',attrs)
   for attrs in self.train_vehicles(routes,numbers,variants,courses):ET.SubElement(root,'V',attrs)
  return xml(root)
 def train_vehicles(self,routes,numbers,variants,courses):
  # Użytkownik 2026-12-08 06:06: pociągi na mapie wg opóźnień. PKP PLK nie podaje GPS, więc pozycja jest
  # SZACOWANA: interpolacja między stacjami po godzinach rozkładu przesuniętych o prognozę PKP PLK.
  # Pokazujemy tylko kursy, dla których jest prognoza; opis mówi wprost, że to nie GPS.
  n=self.app.network
  national,local=live.rail_index(n)
  trains=national if routes or numbers or variants or courses else local
  if not trains:return []
  try:from .rzeszow_rt import train_delay
  except ImportError:from rzeszow_rt import train_delay
  now=self.app.now();day=now.date();minute=now.hour*60+now.minute+now.second/60;result=[]
  for k,t,service_day,day_slot in ((k,t,day-timedelta(days=slot),slot) for k,t in trains for slot in (0,1,2)):
   line=self.line(t)
   if routes and line not in routes:continue
   if variants and t['_pattern'] not in variants and not routes:continue
   if courses and not any(info[2]['r']==line for info in courses):continue
   if not live.runs_on(t,service_day) or not n.enabled(t,service_day):continue
   times=n.timed(t);known=[(i,m-day_slot*1440) for i,m in enumerate(times) if m is not None]
   if len(known)<2 or not known[0][1]-5<=minute<=known[-1][1]+120:continue
   index=next((i for i,m in known if m>=minute),known[-1][0])
   try:delay=train_delay(t,service_day,index)
   except Exception:delay=None
   if delay is None:continue
   shifted=[(i,m+delay/60) for i,m in known]
   if not shifted[0][1]<=minute<=shifted[-1][1]:continue
   for (a,ta),(b,tb) in zip(shifted,shifted[1:]):
    if ta<=minute<=tb:break
   f=0 if tb<=ta else (minute-ta)/(tb-ta);sa,sb=t['route'][a],t['route'][b]
   lat=sa['lat']+(sb['lat']-sa['lat'])*f;lon=sa['lon']+(sb['lon']-sa['lon'])*f
   # myBus czyta nb przez Integer.valueOf (g4/e.smali) — tekst typu „3806/7 Zefir” psuł całą listę pojazdów.
   # nb = numer pociągu (pierwsza grupa cyfr), pełna nazwa idzie do opisu.
   name=(t.get('tripShortName') or line).strip();digits=''
   for ch in str(t.get('trainNumber') or name):
    if ch.isdigit():digits+=ch
    elif digits:break
   number=str(int(digits)) if digits and int(digits)<2**31 else str(k)
   if numbers and number not in numbers and name not in numbers:continue
   course=str(0x60000000+k*3+day_slot)
   self.app._compatVehicleTrips[course]=dict(t,_rtDelay=delay,_rtNumber=number,_rtServiceDay=service_day,_rtLabel='pozycja szacowana z opóźnienia PKP PLK (nie GPS)')
   attrs={k:'' for k in ['id','nb','nr','wt','kr','op','ik','lp','dp','dw','x','y','px','py','o','s','p','nk','is','vt','c','nnr','nwt','nop','nkr','nap','kwi']}
   attrs.update(id=course,nb=number,nr=line,wt=t['_pattern'],kr='T',op=' '.join(x for x in (t.get('trainName','').strip(),t['direction']) if x),positionSource='estimated',ik=course,lp=str(b+1),dp='0',dw='0',x='%.6f'%lon,y='%.6f'%lat,px='%.6f'%lon,py='%.6f'%lat,o=str(int(delay)),s='0',p='T',nk='0',vt='T',nap='0',kwi='')
   attrs['kwi']=str(t.get('duty') or '');attrs['is']='0';result.append(attrs)
  return result
 def rzeszow_vehicles(self,routes,numbers,variants,courses):
  # GPS MPK/PKS Rzeszów z publicznego GTFS-RT, tylko dla kursów obecnych w sieci tego profilu.
  n=self.app.network
  if not hasattr(self.app,'_hasNativeRt'):self.app._hasNativeRt=any(t.get('source') in ('MPK','PKS','TARNOW','KRKA','KRKM','KRKT','WAW','KMLB','PKP') for t in n.trips)
  if not self.app._hasNativeRt:n=self.transfer_network(for_map=True)
  index,labels,sources=live.bus_index(n)
  variants_map=getattr(n,'_rtVariants',{});result=[]
  day=self.app.now().date()
  pairs=[(live.match_vehicle(index,v,day),v) for v in live.rt.vehicles(sources=sources)] if sources else []
  live.rail_index(n)
  if n._has_kml:
   try:from . import kml_rt
   except ImportError:import kml_rt
   pairs+=kml_rt.vehicles(n,day)
  for trip,v in pairs:
   if not trip:
    if v['source'] not in live.LOCAL or courses:continue
    line=live.fallback_line(labels,v)
    if routes and line not in routes:continue
    if numbers and str(v['number']) not in numbers and str(v['id']) not in numbers:continue
    if variants and not routes and not numbers:continue
    attrs=dict.fromkeys(('wt','kr','c','nnr','nwt','nop','nkr','kwi'),'')
    attrs.update(dict.fromkeys(('ik','lp','dp','dw','o','s','nk','is','nap'),'0'))
    attrs.update(id=str(v['id']),nb=str(v['number']),nr=line,op=v['source']+' · GPS bez dopasowania kursu',x=str(v['lon']),y=str(v['lat']),px=str(v['lon']),py=str(v['lat']),p='A',vt='A')
    result.append(attrs)
    continue
   if v.get('delay') is None and v.get('predictions'):
    midnight=datetime.combine(live.service_day(trip,v,day),datetime.min.time(),live.WARSAW).timestamp()
    applicable=[(i,s) for i,s in enumerate(trip['route']) if s.get('seq') in v['predictions']]
    if applicable:
     _,stop=applicable[0];v=dict(v,delay=round(v['predictions'][stop['seq']]-midnight-stop['departureMinutes']*60))
   line=self.line(trip,n);variant=variants_map.get(trip['id'],trip['_pattern'])
   if routes and line not in routes:continue
   if numbers and str(v['number']) not in numbers and str(v['id']) not in numbers:continue
   if variants and not routes and variant not in variants:continue
   if courses and not any(info[2]['r']==line for info in courses):continue
   course=str(0x50000000+(v['id']%0x0fffffff))
   self.app._compatVehicleTrips[course]=dict(trip,_rtLine=line,_rtVariant=variant,_rtDelay=v['delay'] or 0,_rtNumber=v['label'])
   attrs={k:'' for k in ['id','nb','nr','wt','kr','op','ik','lp','dp','dw','x','y','px','py','o','s','p','nk','is','vt','c','nnr','nwt','nop','nkr','nap','kwi']}
   attrs.update(id=str(v['id']),nb=str(v['number']),nr=line,wt=variant,kr='T',op=trip['direction'],ik=course,lp='0',dp='0',dw='0',x=str(v['lon']),y=str(v['lat']),px=str(v['lon']),py=str(v['lat']),o=str(int(v['delay'] or 0)),s='0',p='A',nk='0',vt='A',nap='0',kwi='')
   if trip.get('source')=='PKP':
    if not (routes or numbers or variants or courses or live.debica_train(trip)):continue
    attrs.update(p='T',vt='T',op=' '.join(x for x in (trip.get('trainName',''),trip['direction']) if x))
   if on_tracks(trip):attrs.update(p='T',vt='T')
   attrs['kwi']=str(trip.get('duty') or '');attrs['is']='0';result.append(attrs)
  return result
 def route(self,q):
  line=q.get('cRoute','');variant=q.get('cRouteVariant','')
  if not variant:
   info=self.app._compatInfo.get(q.get('nIdKursu',''))
   if info and info[0] in self.days():variant=info[2]['dd'];line=info[2]['r']
   elif q.get('nIdKursu') in self.app._compatVehicleTrips:
    t=self.app._compatVehicleTrips[q['nIdKursu']];variant=t.get('_rtVariant',t['_pattern']);line=self.line(t)
  root=ET.Element('R',r=line,t='')
  p=self.app.network.patterns.get(variant)
  if not p:
   match=re.fullmatch(r'O(\d+)-(\d+)',variant)
   if match:
    sid,index=map(int,match.groups());record=self.app.network.original_departures.get(sid,{});routes=record.get('routes',[])
    if index<len(routes):
     route=routes[index];p={'direction':route['destination'],'stops':self.app.network.departure_path(sid,route)}
  db_stops={}
  if not p:
   # Warianty spoza sieci (D = dokumentacja MONIS, R = MPK/PKS Rzeszów na wspólnych przystankach):
   # trasa i współrzędne z tej samej bazy, którą pobiera myBus.
   with self.database() as c:
    row=c.execute('SELECT opis_tabl,trasa FROM kierunki WHERE war_trasy=? AND (numer=? OR ?=\'\') LIMIT 1',(variant,line,line)).fetchone()
    if row:
     stops=[int(x) for x in str(row['trasa']).split(',') if x.strip().lstrip('-').isdigit()]
     p={'direction':row['opis_tabl'],'stops':stops}
     for s in c.execute('SELECT id,nazwa,lat,lon FROM przystanki WHERE id IN (%s)'%','.join('?'*len(stops)),stops) if stops else []:
      db_stops[s['id']]={'id':s['id'],'name':s['nazwa'],'lat':s['lat'],'lon':s['lon']}
  if not p:return xml(root)
  root.set('t',variant);root.set('op',p['direction'])
  for index,(a,b) in enumerate(zip(p['stops'],p['stops'][1:])):
   sa,sb=self.app.network.stops.get(a) or db_stops.get(a) or {},self.app.network.stops.get(b) or db_stops.get(b) or {}
   if not all(isinstance(s.get(k),(float,int)) for s in (sa,sb) for k in ('lat','lon')):continue
   segment=ET.SubElement(root,'S',i1=str(a),i2=str(b))
   geometry=self.app.route_geometry(variant,index,index+1) if hasattr(self.app,'route_geometry') else None
   for s in geometry or (sa,sb):ET.SubElement(segment,'P',x=str(s['lon']),y=str(s['lat']))
  # Native myBus draws one stop marker per segment's i1, including a terminal
  # self-segment. The public MKS protocol ends with exactly this empty record.
  if p['stops']:
   last=p['stops'][-1];ET.SubElement(root,'S',i1=str(last),i2=str(last))
  return xml(root)
 def transfer_network(self,for_map=False):
  # MKS positions come from its own service. Only the planner needs to
  # import an entire MKS timetable and calculate the walking transfers.
  lock='_mapBuildLock' if for_map else '_transferBuildLock'
  with self.app.__dict__.setdefault(lock,threading.RLock()):
   return self._build_transfer_network(for_map)
 def _build_transfer_network(self,for_map=False):
  # Profil MONIS: linie MPK/PKS Rzeszów stające na przystankach MONIS (data/rzeszow-transfer.json z build_mybus_compat)
  # dołączone tylko do wyszukiwarki połączeń, żeby działały przesiadki. Bez pliku — sama sieć MONIS.
  path=self.app.root/'data/rzeszow-transfer.json';base=self.app.network
  # Profile łączone (combined/regional/wszystko): także kursy MKS Dębica z bazy MKS (mks_trips.py).
  mks=self.app.root/'references/mks-current.sqlite' if not for_map and getattr(self,'include_mks',False) else None
  if mks is not None and not mks.exists():mks=None
  if not path.exists() and mks is None:return base
  key=(id(base),path.stat().st_mtime_ns if path.exists() else 0,mks.stat().st_mtime_ns if mks else 0)
  attr='_transferNetworkMks' if mks else '_transferNetwork'
  cached=getattr(self.app,attr,None)
  if cached and cached[0]==key:return cached[1]
  try:from .engine import Network
  except ImportError:from engine import Network
  import json
  payload=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'trips':[]};extra=list(payload['trips'])
  if mks:
   try:from .mks_trips import load as load_mks
   except ImportError:from mks_trips import load as load_mks
   extra+=load_mks(mks)
  n=Network({'trips':[{k:v for k,v in t.items() if not k.startswith('_')} for t in base.trips]+extra},share_routes=True)
  n.original_departures=base.original_departures
  n._rtVariants=payload.get('variants',{})
  for name in ('live_provider','current_day'):
   if hasattr(base,name):setattr(n,name,getattr(base,name))
  setattr(self.app,attr,(key,n));return n
 def connections(self,q):
  try:from .engine import minute,distance
  except ImportError:from engine import minute,distance
  import copy
  n=self.transfer_network();day=date.fromisoformat(q.get('cDate') or self.app.now().date().isoformat());start=minute(q.get('cStartHour',''))
  # Wspólny planer krajowy: respektuj wybór do czterech przesiadek.
  changes=min(4,int(q.get('nMaxTrans','1')));arrive=q.get('nSearchMode','0')=='1';root=ET.Element('CC')
  if start is None or not 0<=changes<=4 or not 2020<=day.year<=2100:raise ValueError('Nieprawidłowa data, godzina lub liczba przesiadek')
  if q.get('cPrefVehicleFlags'):return xml(root) # Accessibility cannot be inferred from absent data.
  points=[]
  for i in (1,2):
   p={'lat':float(q['nLat'+str(i)]),'lon':float(q['nLng'+str(i)])}
   if not math.isfinite(p['lat']) or not math.isfinite(p['lon']) or not -90<=p['lat']<=90 or not -180<=p['lon']<=180:raise ValueError('Nieprawidłowy punkt')
   points.append(p)
  def candidates(p):
   rows=sorted((distance(p,s),sid) for sid,s in n.stops.items() if isinstance(s.get('lat'),(int,float)) and isinstance(s.get('lon'),(int,float)))
   # dojście pieszo do przystanku do 600 m (2026-12-08), 4 najbliższe
   # plus najbliższy przystanek każdego przewoźnika (MONIS, MPK, PKP, FlixBus, PKS, KMŁ, MKS — zakresy id)
   picked=[r for r in rows[:4] if r[0]<=600];kinds={sid//1000000 for _,sid in picked}
   for meters,sid in rows:
    if meters>600:break
    if sid//1000000 not in kinds:picked.append((meters,sid));kinds.add(sid//1000000)
   return [(sid,0 if meters<20 else math.ceil(meters/75)) for meters,sid in picked[:8]]
  skip=selected(q.get('cSkipRoutes'))
  if skip:network=copy.copy(n);network.trips=[t for t in n.trips if self.line(t,n) not in skip]
  else:network=n   # bez kopii: cache kursów dnia (_occurrences/_windowed) zostaje między zapytaniami
  results=[]
  # Kilka kolejnych połączeń, nie tylko najbliższe (2026-12-08: wyszukiwarka zwracała 1 wynik):
  # po każdej rundzie szukamy znowu od minuty po najwcześniejszym odjeździe, dopóki starczy czasu.
  import time as _time
  t0=_time.time();budget=max(1.0,getattr(self.app,'plan_timeout',3.0)*0.3);search=start;origins=candidates(points[0]);targets=candidates(points[1])
  for _round in range(5):
   before=len(results)
   self._plan_round(network,origins,targets,day,search,changes,arrive,results)
   fresh=results[before:]
   if not fresh or _time.time()-t0>budget:break
   search=(max(j['arrival'] for j in fresh)-1) if arrive else (min(j['departure'] for j in fresh)+1)
  return self._connections_xml(n,points,day,arrive,start,results,root)
 def _plan_round(self,network,origins,targets,day,start,changes,arrive,results):
  # najpierw okno 8 h; gdy pusto (np. wieczorem, następny kurs dopiero rano) — pełna doba
  before=len(results)
  self._plan_window(network,origins,targets,day,start,changes,arrive,results,480)
  if len(results)==before and hasattr(network,'_windowed'):self._plan_window(network,origins,targets,day,start,changes,arrive,results,1440)
 def _plan_window(self,network,origins,targets,day,start,changes,arrive,results,horizon):
  import copy
  if not arrive and hasattr(network,'_windowed'):
   # 2026-12-08: jedno przeszukanie ze wszystkich przystanków startowych naraz + okno 8 h
   # (myBus czeka max 5 s; wcześniej osobny przebieg na każdy przystanek startowy → 6–18 s).
   access=dict(origins)
   rounds=network._plan_rounds(None,day,start,changes,True,horizon=horizon,sources={sid:(start+a,[]) for sid,a in origins},targets=dict(targets))
   for destination,egress in targets:
    found=[]
    for boarding,labels in enumerate(rounds):
     cands=[]
     for sid,(arrival,path) in labels.items():
      if not path:continue
      if sid==destination:cands.append((arrival,path))
      else:
       mins=next((m for tgt,m in network.walks.get(sid,[]) if tgt==destination),None)
       if mins is not None:cands.append((arrival+mins,path+[{'kind':'walk','from':sid,'to':destination,'minutes':mins,'depart':arrival,'arrive':arrival+mins}]))
     if cands:
      arrival,path=min(cands,key=lambda x:x[0])
      if any(f['arrival']<=arrival and f['transfers']<=boarding for f in found):continue
      found.append({'arrival':arrival,'departure':path[0]['depart'],'duration':arrival-path[0]['depart'],'transfers':boarding,'legs':path,'date':day.isoformat()})
    for j in found:
     j=copy.deepcopy(j);origin=j['legs'][0]['from'];a=access.get(origin,0)
     if a:j['legs'].insert(0,{'kind':'walk','from':-1,'to':origin,'depart':j['departure']-a,'arrive':j['departure']});j['departure']-=a
     if egress:j['legs'].append({'kind':'walk','from':destination,'to':-2,'depart':j['arrival'],'arrive':j['arrival']+egress});j['arrival']+=egress
     board=next((i for i,l in enumerate(j['legs']) if l['kind']=='bus'),None)
     if board:
      at=j['legs'][board]['depart']
      for leg in reversed(j['legs'][:board]):
       duration=leg['arrive']-leg['depart'];leg['arrive']=at;leg['depart']=at-duration;at-=duration
      j['departure']=at
     if j['departure']<start:continue
     results.append(j)
   return
  if arrive and hasattr(network,'_arrive_rounds'):
   # tryb „przyjazd”: jedno przeszukanie wstecz ze wszystkich przystanków docelowych naraz
   egress_of=dict(targets)
   rounds=network._arrive_rounds(day,start,changes,True,horizon,{sid:(start-e,[]) for sid,e in targets})
   for origin,access in origins:
    found=[]
    for boarding,labels in enumerate(rounds):
     cands=[]
     for sid,(depart,path) in labels.items():
      if not path:continue
      if sid==origin:cands.append((depart,path))
      else:
       mins=next((m for tgt,m in network.walks.get(origin,[]) if tgt==sid),None)
       if mins is not None:cands.append((depart-mins,[{'kind':'walk','from':origin,'to':sid,'minutes':mins,'depart':depart-mins,'arrive':depart}]+path))
     if cands:
      depart,path=max(cands,key=lambda x:x[0])
      if any(f['departure']>=depart and f['transfers']<=boarding for f in found):continue
      found.append({'departure':depart,'arrival':path[-1]['arrive'],'duration':path[-1]['arrive']-depart,'transfers':boarding,'legs':path,'date':day.isoformat()})
    for j in found:
     j=copy.deepcopy(j);destination=j['legs'][-1]['to'];egress=egress_of.get(destination,0)
     if access:j['legs'].insert(0,{'kind':'walk','from':-1,'to':origin,'depart':j['departure']-access,'arrive':j['departure']});j['departure']-=access
     if egress:j['legs'].append({'kind':'walk','from':destination,'to':-2,'depart':j['arrival'],'arrive':j['arrival']+egress});j['arrival']+=egress
     board=next((i for i,l in enumerate(j['legs']) if l['kind']=='bus'),None)
     if board:
      at=j['legs'][board]['depart']
      for leg in reversed(j['legs'][:board]):
       duration=leg['arrive']-leg['depart'];leg['arrive']=at;leg['depart']=at-duration;at-=duration
      j['departure']=at
     if j['arrival']>start:continue
     results.append(j)
   return
  for origin,access in origins:
   for destination,egress in targets:
    if origin==destination:continue
    at=start-egress if arrive else start+access
    for j in (network.plan_arrive if arrive else network.plan)(origin,destination,day,at,changes,True):
     j=copy.deepcopy(j)
     if access:j['legs'].insert(0,{'kind':'walk','from':-1,'to':origin,'depart':j['departure']-access,'arrive':j['departure']});j['departure']-=access
     if egress:j['legs'].append({'kind':'walk','from':destination,'to':-2,'depart':j['arrival'],'arrive':j['arrival']+egress});j['arrival']+=egress
     board=next((i for i,l in enumerate(j['legs']) if l['kind']=='bus'),None)
     if board:
      at=j['legs'][board]['depart']
      for leg in reversed(j['legs'][:board]):
       duration=leg['arrive']-leg['depart'];leg['arrive']=at;leg['depart']=at-duration;at-=duration
      j['departure']=at
     if arrive and j['arrival']>start or not arrive and j['departure']<start:continue
     results.append(j)
 def _connections_xml(self,n,points,day,arrive,start,results,root):
  results=[j for j in results if not any(other['departure']>=j['departure'] and other['arrival']<=j['arrival'] and other['transfers']<=j['transfers'] and (other['departure']>j['departure'] or other['arrival']<j['arrival'] or other['transfers']<j['transfers']) for other in results)]
  unique=[]
  for j in sorted(results,key=lambda j:((-j['departure'] if arrive else j['arrival']),j['transfers'])):
   identity=[(leg['kind'],leg.get('sourceTrip'),leg['depart'],leg['arrive']) for leg in j['legs']]
   if any(x[0]==identity for x in unique):continue
   unique.append((identity,j))
  trips={t['id']:t for t in n.trips}
  def stop(sid):return n.stops[sid] if sid>=0 else dict(points[0 if sid==-1 else 1],id=sid,name='Początek podróży' if sid==-1 else 'Cel podróży')
  for _,j in unique[:6]:
   legs=j['legs'];walk_time=sum(l['arrive']-l['depart'] for l in legs if l['kind']=='walk');ride_time=sum(l['arrive']-l['depart'] for l in legs if l['kind']=='bus')
   now=self.app.now();start_dt=now.replace(year=day.year,month=day.month,day=day.day,hour=0,minute=0,second=0,microsecond=0)+timedelta(minutes=j['departure'])
   connection=ET.SubElement(root,'C',gs=str(int(round(j['departure']*60))+86400),ge=str(int(round(j['arrival']*60))+86400),jdr=str(int(round(ride_time*60))),tdr=str(int(round((j['arrival']-j['departure'])*60))),wdr=str(int(round(walk_time*60))),tln='0',wln=str(int(round(walk_time*75))),ss=str(max(0,int((start_dt-now).total_seconds()))))
   def node(s,at,walk=False,board=False,t=None,duration=0,geometry=()):
    # Native 2.x reserves 0..86399 for yesterday; requested day starts at 86400.
    attrs={'i':str(s['id']),'n':s['name'],'x':str(s['lon']),'y':str(s['lat']),'w':'1' if walk else '0','t':'1' if board else '0','r':self.line(t,n) if t else '', 'v':('T' if on_tracks(t) else 'A') if t else 'W', 'g':str(int(round(at*60))+86400),'dg':(day+timedelta(days=at//1440)).isoformat(),'cw':str(int(round(duration*60))),'o':'0','uti':'0','vn':'','dem':'0'}
    result=ET.SubElement(connection,'S',attrs);shape=ET.SubElement(result,'G')
    for p in geometry:
     if all(isinstance(p.get(k),(float,int)) for k in ('lat','lon')):ET.SubElement(shape,'P',x=str(p['lon']),y=str(p['lat']))
   # The original client always skips the first/last location when building bus legs.
   node(stop(legs[0]['from']),j['departure'],walk=True)
   for leg in legs:
    s=stop(leg['from']);t=trips.get(leg.get('sourceTrip'))
    if not t:
     node(s,leg['depart'],walk=True,duration=leg['arrive']-leg['depart'],geometry=[s,stop(leg['to'])]);continue
    route=leg.get('stops') or [s,stop(leg['to'])]
    full=t['route'];times=n.timed(t);first=next(i for i,p in enumerate(full) if p['id']==leg['from']);offset=leg['depart']-times[first]
    visible=[]
    for index,p in enumerate(route):
     if not all(isinstance(p.get(k),(int,float)) for k in ('lat','lon')):continue
     at=next((times[i]+offset for i in range(first,len(full)) if full[i]['id']==p['id'] and times[i] is not None),None)
     if at is not None:visible.append((index,p,at))
    # Native myBus treats each S/G as the outgoing shape to the next S.
    # A whole bus leg on its boarding S overshoots that next stop and draws
    # a diagonal back across the map. Retain intermediate GPS without inventing times.
    for index,(position,p,at) in enumerate(visible):
     shape=route[position:visible[index+1][0]+1] if index+1<len(visible) else ()
     if index+1<len(visible) and hasattr(self.app,'route_geometry'):shape=self.app.route_geometry(t['_pattern'],first+position,first+visible[index+1][0]) or shape
     node(p,at,board=index==0,t=t,geometry=shape)
   node(stop(legs[-1]['to']),j['arrival'],walk=True)
  return xml(root)
 def handle(self,method,q):
  if method=='PingService':return 'application/xml','<int>30</int>'
  if method=='CompareScheduleFile':return 'application/xml','<int>'+('1' if q.get('nIdWersja')==str(VERSION) and q.get('nGeneracja','1')=='1' else '0')+'</int>'
  if method=='GetScheduleFile':return 'application/octet-stream',(self.app.root/'data/mybus-monis.gz').read_bytes()
  if method=='GetTimeTableReal':return 'application/xml; charset=utf-8',self.departures(q)
  if method=='GetDepartureInfo':
   uid=q.get('nUqTripId','');info=self.app._compatInfo.get(uid)
   if not info:self.departures(q);info=self.app._compatInfo.get(uid)
   if not info or info[0] not in self.days() or str(info[1])!=str(self.app.network.canonical_stop(int(q.get('nBusStopId','0')))):return 'application/xml','<D/>'
   return 'application/xml; charset=utf-8',xml(ET.Element('D',info[2]))
  if method=='GetVehicles':return 'application/xml; charset=utf-8',self.vehicles(q)
  if method=='GetRouteVariantWithTransitPoints':return 'application/xml; charset=utf-8',self.route(q)
  if method=='GetVehicleTimeTable':
   trip=self.app._compatVehicleTrips.get(q.get('nIdKursu',''))
   if trip is not None and '_rtDelay' in trip:
    # MPK/PKS Rzeszów: rozkład kursu przesunięty o opóźnienie z GTFS-RT przewoźnika.
    now=self.app.now();seconds=now.hour*3600+now.minute*60+now.second+(now.date()-trip.get('_rtServiceDay',now.date())).days*86400;delay=int(trip['_rtDelay'])
    if trip.get('source')=='PKP':
     try:
      try:from .rzeszow_rt import train_delay
      except ImportError:from rzeszow_rt import train_delay
      fresh=train_delay(trip,trip.get('_rtServiceDay',now.date()),0)
      if fresh is not None:delay=fresh
     except Exception:pass
    direction=' '.join(x for x in (trip.get('trainName','').strip(),trip['direction']) if x) if trip.get('source')=='PKP' else trip['direction']
    root=ET.Element('Schedules',nr=self.line(trip),o=direction+(' · '+trip['_rtLabel'] if trip.get('_rtLabel') else ' · pojazd '+str(trip.get('_rtNumber',''))+' · GPS przewoźnika'))
    for stop_index,s in enumerate(trip['route']):
     at=s.get('departureMinutes') if s.get('departureMinutes') is not None else s.get('arrivalMinutes')
     if at is None:continue
     stop_delay=delay
     if trip.get('source')=='PKP':
      fresh=train_delay(trip,trip.get('_rtServiceDay',now.date()),stop_index)
      if fresh is not None:stop_delay=fresh
     left=int(at*60)+stop_delay-seconds
     if left>43200:left-=86400   # kurs nocny: GTFS liczy godziny po północy jako 24:xx
     elif left<-43200:left+=86400
     if left<-60:continue
     ET.SubElement(root,'S',s=str(max(0,left)),id=str(s['id']),name=s['name'])
    return 'application/xml; charset=utf-8',xml(root)
   if trip is None:
    v=next((v for v in self.rows() if str(v.get('number'))==str(q.get('nNb')) and v.get('online')),None)
    trip=next((t for t in self.app.network.trips if v and self.matches(v,t)),None)
   v=next((v for v in self.rows() if str(v.get('number'))==str(q.get('nNb')) and v.get('online')),None)
   try:from .engine import vehicle_state,minute
   except ImportError:from engine import vehicle_state,minute
   meta=vehicle_state(v.get('payload') if v else {},trip) if trip else None
   info=('Odchyłka: '+meta['delay']+' · Aktualny: '+meta['currentStop']+' · Następny: '+meta['nextStop']) if meta else 'Brak aktywnego kursu'
   root=ET.Element('Schedules',nr=self.line(trip) if trip else '',o=trip['direction'] if trip else ('Nr taborowy '+str(v['number'])+' · Bez kursu' if v else ''))
   if trip and v:
    now=self.app.now();seconds=now.hour*3600+now.minute*60+now.second;times=self.app.network.timed(trip)
    try:from .estimated_times import cached_estimates
    except ImportError:from estimated_times import cached_estimates
    display_times=cached_estimates(self.app,trip,times)
    shift=meta['shift'] or 0;start=meta['index'] or 0
    anchor=times[start] if start<len(times) and times[start] is not None else times[0]
    day=min((-1,0,1),key=lambda d:abs(anchor*60+shift+d*86400-seconds))
    for i,s in enumerate(trip['route']):
     if i<start:continue
     # Missing timetable times are not missing stops. The native client shows -1 as a dash.
     remaining=None if display_times[i] is None else display_times[i]*60+shift+day*86400-seconds
     seconds_left=-1 if remaining is None else max(0,int(remaining))
     if times[i] is None and remaining is not None:seconds_left=-seconds_left-2
     ET.SubElement(root,'S',s=str(seconds_left),id=str(s['id']),name=s['name'])
   return 'application/xml; charset=utf-8',xml(root)
  if method=='GetDispatcherMessages':return 'application/xml','<R/>'
  if method=='GetConnections':return 'application/xml; charset=utf-8',self.connections(q)
  return None
