"""Passenger model: lines/patterns/trips/stops are distinct from vehicle identities."""
from datetime import datetime,date,timedelta
import hashlib,math,unicodedata,copy

def key(s):return ''.join(c for c in unicodedata.normalize('NFD',s.casefold().replace('ł','l')) if not unicodedata.combining(c))
def minute(s):
 try:
  h,m=map(int,s.split(':'));return h*60+m if 0<=h<24 and 0<=m<60 else None
 except (ValueError,AttributeError):return None
def hhmm(t):return '%02d:%02d'%((t//60)%24,t%60)

def vehicle_state(payload,trip):
 """Normalize both controller contracts; 1.4.98 called its selected stop nextStop."""
 import re
 p=payload or {};route=p.get('route') if isinstance(p.get('route'),list) and p['route'] else trip['route']
 current=p.get('currentStop');next_stop=p.get('nextStop');index=p.get('currentStopIndex')
 if isinstance(index,bool) or not isinstance(index,int) or not 0<=index<len(route):index=None
 legacy='currentStop' not in p and 'currentStopIndex' not in p
 if legacy:current=next_stop;next_stop=None
 if index is None and current not in (None,'','—'):
  try:from .stop_names import key as stop_key
  except ImportError:from stop_names import key as stop_key
  hits=[i for i,s in enumerate(route) if stop_key(s.get('name',''))==stop_key(current)]
  if len(hits)==1:index=hits[0]
 if current in (None,'','—') and index is not None:current=route[index].get('name')
 if next_stop in (None,'','—') and index is not None and index+1<len(route):next_stop=route[index+1].get('name')
 delay=str(p.get('delay') or '—');match=re.fullmatch(r'\s*([+−-]?)(\d+):(\d{2})\s*',delay);signed=None
 if match and int(match[3])<60:signed=(-1 if match[1] in ('-','−') else 1)*(int(match[2])*60+int(match[3]))
 return {'currentStop':current or '—','nextStop':next_stop or '—','index':index,'delay':delay,'signed':signed,'shift':-signed if signed is not None else None,'legacy':legacy}
def distance(a,b):
 if any(not isinstance(x.get(k),(int,float)) or not math.isfinite(x[k]) for x in (a,b) for k in ('lat','lon')):return float('inf')
 r=math.pi/180;dy=(b['lat']-a['lat'])*r;dx=(b['lon']-a['lon'])*r;q=math.sin(dy/2)**2+math.cos(a['lat']*r)*math.cos(b['lat']*r)*math.sin(dx/2)**2
 return 12742000*math.asin(min(1,math.sqrt(q)))
def city(name):
 for prefix in ['DĘBICA','RZESZÓW','ROPCZYCE','BRZEZINY BERDECHÓW','GRUDNA']:
  if name.startswith(prefix):return prefix.title()
 return name.title()
try:
 from .calendar_rules import runs_on as service
except ImportError:
 from calendar_rules import runs_on as service

# Przesiadka pieszo między przystankami (użytkownik 2026-12-08 09:22: dojście na piechotę między MKS/MPK/PKS/PKP/MONIS).
try:from .transport_types import rail_station
except ImportError:from transport_types import rail_station
WALK_METERS=450
STATION_WALK_METERS=1000
class Network:
 def __init__(self,data,share_routes=False):
  # Large immutable GTFS routes can be shared by the API and transfer planner.
  # Trip metadata remains private, and alias normalization copies affected stops.
  self.station_aliases={68:1,56:14,163:134}
  self.trips=[dict(t,route=[dict(s) if s['id'] in self.station_aliases else s for s in t['route']]) for t in data['trips']] if share_routes else copy.deepcopy(data['trips']);self.stops={};self.patterns={};self.lines={};self.original_departures={}
  # Passenger station groups; source controller IDs and schedules remain untouched.
  self.station_aliases={68:1,56:14,163:134}
  for trip in self.trips:
   for stop in trip['route']:
    if stop['id'] in self.station_aliases:
     stop['sourceStopId']=stop['id'];stop['id']=self.station_aliases[stop['id']]
  for t in self.trips:
   t['activationOnly']=bool(t.get('aliases')) and all(str(a.get('duty','')).endswith('!') for a in t['aliases'])
   route=t['route'];ends=sorted([city(route[0]['name']),city(route[-1]['name'])]);line=hashlib.sha1('|'.join(ends).encode()).hexdigest()[:10]
   if t.get('lineId'):line=t['lineId']
   pattern=hashlib.sha1(((t.get('lineId','')+'|') if t.get('lineId') else '') .encode()+','.join(str(s['id']) for s in route).encode()).hexdigest()[:12]
   self.lines.setdefault(line,{'id':line,'name':t.get('lineNumber') or ' - '.join(ends),'number':t.get('lineNumber'),'operator':t.get('operator','MONIS'),'patterns':[]})
   if pattern not in self.patterns:self.patterns[pattern]={'id':pattern,'line':line,'direction':' '.join(x for x in (t.get('trainName','').strip(),route[-1]['name']) if x) if t.get('source')=='PKP' else route[-1]['name'],'stops':[s['id'] for s in route]};self.lines[line]['patterns'].append(pattern)
   t['_line']=line;t['_pattern']=pattern
   for s in route:
    if s['id'] not in self.stops:self.stops[s['id']]={k:s.get(k) for k in ('id','name','lat','lon')}
  rail_stops={s['id'] for t in self.trips if rail_station(t) for s in t['route']}
  reach=2 if rail_stops else 1
  cells={};self.walks={}
  for sid,stop in self.stops.items():
   if isinstance(stop.get('lat'),(int,float)) and isinstance(stop.get('lon'),(int,float)):cells.setdefault((math.floor(stop['lat']/.005),math.floor(stop['lon']/.008)),[]).append((sid,stop))
  for sid,stop in self.stops.items():
   self.walks[sid]=[]
   if not isinstance(stop.get('lat'),(int,float)) or not isinstance(stop.get('lon'),(int,float)):continue
   y,x=math.floor(stop['lat']/.005),math.floor(stop['lon']/.008)
   for dy in range(-reach,reach+1):
    for dx in range(-reach,reach+1):
     for other,b in cells.get((y+dy,x+dx),[]):
      meters=distance(stop,b)
      if other!=sid and meters<=(STATION_WALK_METERS if sid in rail_stops or other in rail_stops else WALK_METERS):self.walks[sid].append((other,max(1,math.ceil(meters/75))))
 def import_departures(self,data):
  import re
  def normalized(name):return re.sub(r'[^a-z0-9]','',key(name))
  names={normalized(s['name']):i for i,s in self.stops.items()}
  stations={'debicada':1,'ropczyceda':14}
  for source in data['stops']:
   namekey=normalized(source['name']);sid=stations.get(namekey,names.get(namekey))
   if sid is None:
    sid=100000+int(source['id']);self.stops[sid]={'id':sid,'name':source['name'],'lat':None,'lon':None}
   self.original_departures[sid]=copy.deepcopy(source)
   for route in self.original_departures[sid].get('routes',[]):
    dest=normalized(route.get('destination',''))
    aliases={'grudna':'GRUDNA SKRZYŻOWANIE','ropczyce':'ROPCZYCE DWORZEC AUTOBUSOWY','rzeszowda':'RZESZÓW DWORZEC AUTOBUSOWY','debicada':'DĘBICA DWORZEC AUTOBUSOWY','ropczyceda':'ROPCZYCE DWORZEC AUTOBUSOWY','rzeszowdworzecautobusowy':'RZESZÓW DWORZEC AUTOBUSOWY'}
    if dest in aliases:route['destination']=aliases[dest]
    if dest in ('rzeszow','rzeszowda','rzeszowdworzecautobusowy'):
     departures=route.get('departures',[])
     saturday=key(route.get('via','')).strip()=='sobota' or (bool(departures) and all(str(d.get('code','')).startswith('6') for d in departures))
     if saturday:route['destination']='RZESZÓW DWORZEC LOKALNY'
  self.original_snapshot=data.get('snapshot_date','')
 def departure_path(self,sid,route):
  sid=self.canonical_stop(sid)
  # Geometry/stop-order only: departure boards do not supply a full trip's times.
  dest=key(route.get('destination',''));via=key(route.get('via','')).strip()
  if dest in ('rzeszow','rzeszow dworzec autobusowy','rzeszow dworzec lokalny') and via in ('','sobota'):
   trip=next((t for t in self.trips if t['route'][0]['id']==1 and key(t['direction'])=='rzeszow dworzec autobusowy'),None)
   if trip:
    corridor=trip['route']
    if dest=='rzeszow dworzec lokalny' or via=='sobota':
     terminal=next((i for i,s in enumerate(corridor) if s['id']==33),None)
     if terminal is not None:corridor=corridor[:terminal+1]
    index=next((i for i,s in enumerate(corridor) if s['id']==sid),None)
    if index is None:
     # Imported board IDs remain intact. Match an unambiguous named platform in
     # this direction, never the opposite-direction route or nearest GPS point.
     names={key(self.stops.get(sid,{}).get('name',''))}
     aliases={100588:3,100386:15,100324:18}
     target=aliases.get(sid)
     choices=[i for i,s in enumerate(corridor) if (s['id']==target if target else key(s['name']) in names)]
     if len(choices)==1:index=choices[0]
    if index is not None:return [sid]+[s['id'] for s in corridor[index+1:]]
  if dest in ('ropczyce','ropczyce dworzec autobusowy') and via in ('','sobota'):
   matches=[];name=key(self.stops.get(sid,{}).get('name',''))
   named_aliases={100588:{3},100386:{15,55},100324:{18,52},100322:{40}}
   for trip in self.trips:
    corridor=trip['route'];end=next((i for i,s in enumerate(corridor) if s['id']==14),None)
    if end is None:continue
    for i,stop in enumerate(corridor[:end]):
     if stop['id']==sid or key(stop['name'])==name or stop['id'] in named_aliases.get(sid,set()):
      matches.append([sid]+[s['id'] for s in corridor[i+1:end+1]])
   unique={tuple(path) for path in matches}
   if len(unique)==1:return list(next(iter(unique)))
  if dest in ('grudna','grudna skrzyzowanie') and via in ('','jaworze dolne'):
   trip=next((t for t in self.trips if not t.get('activationOnly') and t['route'][0]['id']==1 and key(t['direction'])=='grudna skrzyzowanie'),None)
   if trip:
    corridor=trip['route'];target={100248:152,100223:171}.get(sid,sid)
    index=next((i for i,s in enumerate(corridor) if s['id']==target),None)
    if index is not None:return [sid]+[s['id'] for s in corridor[index+1:]]
  if sid!=1 or dest!='pilzno' or via:return [sid]
  trip=next((t for t in self.trips if not t.get('activationOnly') and t['route'][0]['id']==1 and key(t['direction'])=='grudna skrzyzowanie'),None)
  if not trip:return [sid]
  path=[]
  for stop in trip['route']:
   path.append(stop['id'])
   if key(stop['name'])=='pilzno zajezdnia':return path
  return [sid]
 def canonical_stop(self,sid):return self.station_aliases.get(sid,sid)
 def enabled(self,t,day=None):
  if t.get("source") in ("MPK","PKS","PKP","FLIX","KMLB","MKS","TARNOW","KRKA","KRKM","KRKT","WAW","GPA","NOVA","PLUS"):return True   # kursy z GTFS (MPK, PKS, pociągi, FlixBus) bez aktywacji przez sterownik
  if day is not None and hasattr(self,'current_day') and day!=self.current_day():return not t.get('activationOnly')
  try:rows=self.live_provider() if hasattr(self,'live_provider') else []
  except Exception:rows=[]
  def matches(trip):return any(v.get('online') and not v.get('simulation') and any(str((v.get('payload') or {}).get('duty')) in (str(a['duty']),str(a['label'])) and str((v.get('payload') or {}).get('tripNo'))==str(a['tripNo']) for a in trip.get('aliases',[])) for v in rows)
  if t.get('activationOnly'):return matches(t)
  if matches(t):return True
  return not any(other.get('activationOnly') and other['_line']==t['_line'] and other['direction']==t['direction'] and other['departure']==t['departure'] and matches(other) for other in self.trips)
 def timed(self,t,offset=0):
  if t.get("source") in ("MPK","PKS","PKP","FLIX","KMLB","MKS","TARNOW","KRKA","KRKM","KRKT","WAW","GPA","NOVA","PLUS"):return [s["arrivalMinutes"]+offset if i==len(t["route"])-1 else s["departureMinutes"]+offset for i,s in enumerate(t["route"])]
  times=[];previous=None
  for i,s in enumerate(t['route']):
   m=minute(s.get('time'))
   if i==0:m=minute(t['departure'])
   if i==len(t['route'])-1:m=minute(t['arrival'])
   if m is None:times.append(None);continue
   if previous is not None:
    while m<previous:m+=1440
   previous=m;times.append(m+offset)
  return times
 def departures(self,stop,day,after=0,limit=30):
  result=[]
  for offset in (-1,0):
   service_day=day+timedelta(days=offset)
   for t in self.trips:
    if not service(t,service_day) or not self.enabled(t,service_day):continue
    times=self.timed(t,offset*1440)
    for i,s in enumerate(t['route'][:-1]):
     if s['id']==stop and ((times[i] is None and offset==0) or (times[i] is not None and after<=times[i]<1440)):result.append({'trip':t['id'],'line':t['_line'],'direction':t['direction'],'time':hhmm(times[i]) if times[i] is not None else '—','minutes':times[i],'serviceDate':service_day.isoformat(),'serviceCode':t.get('serviceCode',''),'conditional':True})
  unique={}
  for r in sorted(result,key=lambda r:r['minutes'] if r['minutes'] is not None else 1440):unique.setdefault((r['line'],key(r['direction']),r['minutes']),r)
  return list(unique.values())[:limit]
 def _occurrences(self,day,offsets):
  # Timetables are immutable per generation. Cache multiple service dates;
  # only controller activation (not every new GPS fix) invalidates them.
  own='live_provider' in self.__dict__;old=self.__dict__.get('live_provider');snap=[]
  if hasattr(self,'live_provider'):
   try:snap=self.live_provider()
   except Exception:snap=[]
  live=tuple(sorted((str(v.get('number','')),bool(v.get('online')),str((v.get('payload') or {}).get('duty')),str((v.get('payload') or {}).get('tripNo')),str((v.get('payload') or {}).get('departure'))) for v in snap))
  key=(day,offsets,id(self.trips),len(self.trips),live);cache=self.__dict__.setdefault('_occDates',{})
  if key in cache:return cache[key]
  if hasattr(self,'live_provider'):self.live_provider=lambda:snap
  try:value=[(t,self.timed(t,d*1440),d) for d in offsets for t in self.trips if service(t,day+timedelta(days=d)) and self.enabled(t,day+timedelta(days=d))]
  finally:
   if own:self.live_provider=old
   elif 'live_provider' in self.__dict__:del self.live_provider
  if len(cache)>=(1 if len(self.trips)>5000 else 6):cache.pop(next(iter(cache)),None)
  cache[key]=value;return value

 def plan(self,origin,destination,day,start,max_transfers=1,walking=True):
  if origin not in self.stops or destination not in self.stops:raise ValueError('Wybierz przystanek początkowy i końcowy.')
  if origin==destination:raise ValueError('Wybierz dwa różne przystanki.')
  if start is None:raise ValueError('Podaj godzinę HH:MM.')
  if not 0<=max_transfers<=2:raise ValueError('Liczba przesiadek: od 0 do 2.')
  results=[]
  # Etykiety (najwcześniejsze przyjazdy po każdym wsiadaniu) nie zależą od celu — liczone raz na przystanek startowy.
  ckey=(origin,day,start,max_transfers,walking,id(self.trips),len(self.trips));cache=self.__dict__.setdefault('_planCache',{})
  rounds=cache.get(ckey)
  if rounds is None:
   rounds=self._plan_rounds(origin,day,start,max_transfers,walking)
   if len(cache)>64:cache.clear()
   cache[ckey]=rounds
  for boarding,next_labels in enumerate(rounds):
   candidates=[]
   for sid,(arrival,path) in next_labels.items():
    if sid==destination:candidates.append((arrival,path))
    elif walking:
     mins=next((mins for target,mins in self.walks.get(sid,[]) if target==destination),None)
     if mins is not None:candidates.append((arrival+mins,path+[{'kind':'walk','from':sid,'to':destination,'minutes':mins,'depart':arrival,'arrive':arrival+mins}]))
   if candidates:
    arrival,path=min(candidates,key=lambda x:x[0]);results.append({'arrival':arrival,'departure':path[0]['depart'],'duration':arrival-path[0]['depart'],'transfers':boarding,'legs':path,'date':day.isoformat()})
  if walking:
   mins=next((mins for target,mins in self.walks.get(origin,[]) if target==destination),None)
   if mins is not None:results.append({'arrival':start+mins,'departure':start,'duration':mins,'transfers':0,'legs':[{'kind':'walk','from':origin,'to':destination,'minutes':mins,'depart':start,'arrive':start+mins}],'date':day.isoformat()})
  unique=[]
  for result in sorted(results,key=lambda x:(x['arrival'],x['transfers'])):
   if any(x['arrival']<=result['arrival'] and x['transfers']<=result['transfers'] for x in unique):continue
   unique.append(result)
  return unique[:6]
 def _windowed(self,day,start,horizon):
  # 2026-12-08: myBus czeka na planer max 5 s — skanujemy tylko kursy z odjazdem w oknie [start, start+horizon].
  import time
  occurrences=self._occurrences(day,(-1,0,1))
  key=(day,start,horizon,id(occurrences));cache=self.__dict__.get('_winCache')
  if cache and cache[0]==key and time.monotonic()-cache[1]<30:return cache[2]
  value=[]
  for o in occurrences:
   ts=[x for x in o[1] if x is not None]
   if ts and max(ts)>=start and min(ts)<=start+horizon:value.append(o)
  self._winCache=(key,time.monotonic(),value);return value
 def _plan_rounds(self,origin,day,start,max_transfers,walking,horizon=None,sources=None,targets=None):
  # sources: {stop_id: (czas, ścieżka)} — wiele przystanków startowych naraz (planer myBusa).
  labels=dict(sources) if sources else {origin:(start,[])};rounds=[]
  occurrences=self._windowed(day,start,horizon) if horizon else self._occurrences(day,(-1,0,1))
  indexed=self.__dict__.get('_boardingIndex')
  if indexed is None or indexed[0] is not occurrences:
   by_stop={}
   for pos,(trip,times,offset) in enumerate(occurrences):
    for stop in trip['route'][:-1]:
     if stop.get('pickup')!='1':by_stop.setdefault(stop['id'],set()).add(pos)
   indexed=(occurrences,by_stop);self._boardingIndex=indexed
  finish={}
  for sid,cost in (targets or {}).items():
   for other,walk in [(sid,0)]+(self.walks.get(sid,[]) if walking else []):finish[other]=min(finish.get(other,float('inf')),cost+walk)
  best_arrival=float('inf')
  for boarding in range(max_transfers+1):
   reachable={}
   for sid,(at,path) in labels.items():
    if at>=best_arrival:continue
    buffer=3 if path else 0
    choices=[(sid,0)]+(self.walks.get(sid,[]) if walking else [])
    for target,mins in choices:
     arrival=at+mins+buffer
     leg=({'kind':'walk','from':sid,'to':target,'minutes':mins,'depart':at,'arrive':at+mins} if sid!=target else None)
     if target not in reachable or arrival<reachable[target][0]:reachable[target]=(arrival,path+([leg] if leg else []))
   next_labels={}
   possible=set()
   for sid in reachable:possible.update(indexed[1].get(sid,()))
   for occurrence_index in sorted(possible):
    t,times,day_offset=occurrences[occurrence_index]
    for i,s in enumerate(t['route'][:-1]):
     if s['id'] not in reachable or times[i] is None or s.get('pickup')=='1':continue
     at,path=reachable[s['id']]
     if at>times[i] or times[i]>=best_arrival or any(p.get('trip')==t['id']+':'+str(day_offset) for p in path):continue
     for j in range(i+1,len(times)):
      if times[j] is None or t['route'][j].get('dropOff')=='1':continue
      target=t['route'][j]['id'];arrival=t['route'][j].get('arrivalMinutes',times[j]-day_offset*1440)+day_offset*1440
      if arrival>start+1440:continue
      if target in next_labels and arrival>=next_labels[target][0]:continue
      leg={'kind':'bus','trip':t['id']+':'+str(day_offset),'sourceTrip':t['id'],'line':t['_line'],'direction':t['direction'],'from':s['id'],'to':target,'depart':times[i],'arrive':arrival,'serviceCode':t.get('serviceCode',''),'stops':t['route'][i:j+1],'conditional':True,'serviceDate':(day+timedelta(days=day_offset)).isoformat()}
      next_labels[target]=(arrival,path+[leg])
     break   # wsiadamy na najwcześniejszym możliwym przystanku kursu; dalej przyjazdy są te same
   for sid,cost in finish.items():
    if sid in next_labels:best_arrival=min(best_arrival,next_labels[sid][0]+cost)
   rounds.append(next_labels);labels=next_labels
  return rounds
 def _arrive_rounds(self,day,deadline,max_transfers,walking,horizon,sinks):
  # 2026-12-08: wersja plan_arrive dla wielu przystanków docelowych naraz (planer myBusa, tryb „przyjazd”).
  # sinks: {stop_id: (najpóźniejszy przyjazd, [])}; zwraca etykiety (odjazd, ścieżka) po każdym wsiadaniu.
  occurrences=self._occurrences(day,(-1,0))
  indexed=self.__dict__.get('_alightingIndex')
  if indexed is None or indexed[0] is not occurrences:
   by_stop={}
   for pos,(trip,times,offset) in enumerate(occurrences):
    for stop in trip['route'][1:]:
     if stop.get('dropOff')!='1':by_stop.setdefault(stop['id'],set()).add(pos)
   indexed=(occurrences,by_stop);self._alightingIndex=indexed
  labels=dict(sinks);rounds=[]
  for boarding in range(max_transfers+1):
   reachable={}
   for sid,(at,path) in labels.items():
    buffer=3 if path else 0
    for target,mins in [(sid,0)]+(self.walks.get(sid,[]) if walking else []):
     latest=at-mins-buffer
     leg={'kind':'walk','from':target,'to':sid,'minutes':mins,'depart':at-mins,'arrive':at} if target!=sid else None
     if target not in reachable or latest>reachable[target][0]:reachable[target]=(latest,([leg] if leg else [])+path)
   next_labels={}
   possible=set()
   for sid in reachable:possible.update(indexed[1].get(sid,()))
   for pos in sorted(possible):
    t,times,offset=occurrences[pos];known=[x for x in times if x is not None]
    if not known or min(known)>deadline or max(known)<deadline-horizon:continue
    # O(n) na kurs: idąc od końca pamiętamy najbliższy przystanek, na którym da się wysiąść
    # (czas odjazdu z i nie zależy od wyboru j, więc wystarczy dowolne wykonalne j>i).
    route=t['route'];identity=t['id']+':'+str(offset);alight=None
    for k in range(len(times)-1,-1,-1):
     if alight is not None and times[k] is not None and times[k]>=deadline-1440 and route[k].get('pickup')!='1':
      j,sid,arrived,path=alight;target=route[k]['id'];depart=times[k]
      if target not in next_labels or depart>next_labels[target][0]:
       leg={'kind':'bus','trip':identity,'sourceTrip':t['id'],'line':t['_line'],'direction':t['direction'],'from':target,'to':sid,'depart':depart,'arrive':arrived,'serviceCode':t.get('serviceCode',''),'stops':route[k:j+1],'conditional':True,'serviceDate':(day+timedelta(days=offset)).isoformat()}
       next_labels[target]=(depart,[leg]+path)
     if k==0:break
     sid=route[k]['id']
     if sid not in reachable or times[k] is None or route[k].get('dropOff')=='1':continue
     latest,path=reachable[sid]
     arrived=route[k].get('arrivalMinutes',times[k]-offset*1440)+offset*1440
     if arrived>latest or any(p.get('trip')==identity for p in path):continue
     alight=(k,sid,arrived,path)
   rounds.append(next_labels);labels=next_labels
  return rounds
 def plan_arrive(self,origin,destination,day,deadline,max_transfers=1,walking=True):
  if origin not in self.stops or destination not in self.stops:raise ValueError('Wybierz przystanek początkowy i końcowy.')
  if origin==destination:raise ValueError('Wybierz dwa różne przystanki.')
  if deadline is None or not 0<=max_transfers<=2:raise ValueError('Sprawdź godzinę i liczbę przesiadek.')
  labels={destination:(deadline,[])};results=[]
  occurrences=self._occurrences(day,(-1,0))
  for boarding in range(max_transfers+1):
   reachable={}
   for sid,(at,path) in labels.items():
    buffer=3 if path else 0
    for target,mins in [(sid,0)]+(self.walks.get(sid,[]) if walking else []):
     latest=at-mins-buffer
     leg={'kind':'walk','from':target,'to':sid,'minutes':mins,'depart':at-mins,'arrive':at} if target!=sid else None
     if target not in reachable or latest>reachable[target][0]:reachable[target]=(latest,([leg] if leg else [])+path)
   next_labels={}
   for t,times,offset in occurrences:
    for j in range(1,len(times)):
     sid=t['route'][j]['id']
     if sid not in reachable or times[j] is None or t['route'][j].get('dropOff')=='1':continue
     latest,path=reachable[sid];identity=t['id']+':'+str(offset)
     arrived=t['route'][j].get('arrivalMinutes',times[j]-offset*1440)+offset*1440
     if arrived>latest or any(p.get('trip')==identity for p in path):continue
     for i in range(j):
      if times[i] is None or times[i]<deadline-1440 or t['route'][i].get('pickup')=='1':continue
      target=t['route'][i]['id'];depart=times[i]
      leg={'kind':'bus','trip':identity,'sourceTrip':t['id'],'line':t['_line'],'direction':t['direction'],'from':target,'to':sid,'depart':depart,'arrive':arrived,'serviceCode':t.get('serviceCode',''),'stops':t['route'][i:j+1],'conditional':True,'serviceDate':(day+timedelta(days=offset)).isoformat()}
      if target not in next_labels or depart>next_labels[target][0]:next_labels[target]=(depart,[leg]+path)
   candidates=[]
   for sid,(depart,path) in next_labels.items():
    if sid==origin:candidates.append((depart,path))
    elif walking:
     mins=next((mins for target,mins in self.walks.get(origin,[]) if target==sid),None)
     if mins is not None:candidates.append((depart-mins,[{'kind':'walk','from':origin,'to':sid,'minutes':mins,'depart':depart-mins,'arrive':depart}]+path))
   if candidates:
    depart,path=max(candidates,key=lambda x:x[0]);arrival=path[-1]['arrive'];results.append({'departure':depart,'arrival':arrival,'duration':arrival-depart,'transfers':boarding,'legs':path,'date':day.isoformat()})
   labels=next_labels
  if walking:
   mins=next((m for target,m in self.walks.get(origin,[]) if target==destination),None)
   if mins is not None:results.append({'departure':deadline-mins,'arrival':deadline,'duration':mins,'transfers':0,'legs':[{'kind':'walk','from':origin,'to':destination,'minutes':mins,'depart':deadline-mins,'arrive':deadline}],'date':day.isoformat()})
  unique=[]
  for r in sorted(results,key=lambda x:(-x['departure'],x['transfers'])):
   if not any(x['departure']>=r['departure'] and x['transfers']<=r['transfers'] for x in unique):unique.append(r)
  return unique[:6]
 def vehicles(self,rows,trip_id=None):
  trip=next((t for t in self.trips if t['id']==trip_id),None) if trip_id else None;out=[]
  if trip_id and trip is None:return []
  for v in rows:
   p=v.get('payload') or {};simulation=bool(v.get('simulation'));number=str(v.get('number',''))
   if not number or (not simulation and not v.get('online')):continue
   if p.get('direction') in (None,'','Bez kursu'):continue
   if trip:
    aliases=trip.get('aliases',[])
    if not any(str(p.get('duty')) in (str(a['duty']),str(a['label'])) and str(p.get('tripNo'))==str(a['tripNo']) for a in aliases):continue
    if p.get('departure') and p['departure']!=trip['departure']:continue
   valid=all(isinstance(p.get(k),(int,float)) and math.isfinite(p[k]) for k in ('lat','lon'))
   if simulation and not valid:continue
   state='simulation' if simulation else 'live' if valid and v.get('gpsFresh') else 'lastKnown' if valid else 'waiting'
   matched=trip or next((t for t in self.trips if any(str(p.get('duty')) in (str(a['duty']),str(a['label'])) and str(p.get('tripNo'))==str(a['tripNo']) for a in t.get('aliases',[]))),None)
   metadata=vehicle_state(p,matched) if matched else {'currentStop':p.get('currentStop') or '—','nextStop':p.get('nextStop') or '—','index':p.get('currentStopIndex')}
   out.append({'id':('sim:' if simulation else 'bus:')+number,'number':number if not simulation else None,'lat':p['lat'] if valid else None,'lon':p['lon'] if valid else None,'direction':p.get('direction') or 'Bez kursu','currentStop':metadata['currentStop'],'currentStopIndex':metadata['index'],'nextStop':metadata['nextStop'],'delay':None if simulation else p.get('delay'),'simulation':simulation,'online':bool(v.get('online')),'positionStatus':state,'gpsSeen':v.get('gpsSeen'),'lastSeen':v.get('lastSeen')})

  return out # Never collapse physical controllers by duty, trip or coordinates.
