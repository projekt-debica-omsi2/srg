from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlparse,parse_qs,urlencode
from datetime import date,datetime,timedelta
from http.cookies import SimpleCookie
from zoneinfo import ZoneInfo
import argparse,json,html,urllib.request,hashlib
try:
 from .engine import Network,minute,hhmm,key,distance,service as service_for_view
except ImportError:
 from engine import Network,minute,hhmm,key,distance,service as service_for_view
def local_duty_request(app,url):
 # Only the fleet server sees the latest published SRG duties immediately.
 path,_,query=url.partition('?')
 method=path.rsplit('/',1)[-1]
 if method not in ('GetTimeTableReal','GetDepartureInfo','GetRouteVariantWithTransitPoints','GetVehicleTimeTable'):return False
 args=parse_qs(query)
 combined=any('/'+p+'/' in path for p in ('combined','regional','wszystko'))
 raw=args.get('nBusStopId',[''])[0]
 sid=int(raw) if raw.isdecimal() and len(raw)<12 else 0
 if combined:sid-=10000000
 if not hasattr(app,'_dutyStops'):
  trips=[t for t in app.network.trips if any(a.get('duty') in {'S-24','S-25','S-27','B','S-5','S-6','S-9','S-66','WIELOPOLE-1','WIELOPOLE-2'} for a in t.get('aliases',[]))]
  trips.extend(t for t in app.network.trips if t.get('source','').startswith('SRGMobile ') and t not in trips)
  app._dutyPatterns={t['_pattern'] for t in trips}
  app._dutyStops={s['id'] for t in trips for s in t['route']}
 if app.network.canonical_stop(sid) in app._dutyStops:return True
 variant=args.get('cRouteVariant',[''])[0].removeprefix('MONIS:')
 return variant in app._dutyPatterns

def duty_index(network):
 # Same interpolation as the online stop board. Never change a timetable time.
 result={}
 for t in network.trips:
  if not t.get('aliases') or t.get('operator','MONIS')!='MONIS':continue
  times=network.timed(t)
  for i,s in enumerate(t['route'][:-1]):
   at=times[i]
   if at is None:
    a=next((k for k in range(i-1,-1,-1) if times[k] is not None),None)
    b=next((k for k in range(i+1,len(times)) if times[k] is not None),None)
    if a is None or b is None:continue
    at=round(times[a]+(times[b]-times[a])*(i-a)/(b-a))
   result.setdefault((s['id'],t['_pattern'],at*60),[]).append(t)
 return result

def annotate_duty(row,index,sid):
 stamp=row.get('iks','')
 if len(stamp)!=8 or not stamp.isdigit():return False
 try:day=date(int(stamp[:4]),int(stamp[4:6]),int(stamp[6:]))
 except ValueError:return False
 pattern=row.get('dd','').removeprefix('MONIS:')
 note=row.get('vn','')
 prefix,_,labels=note.partition(' · Kursówka: ')
 names=set(labels.split(' / ')) if labels else set()
 # A delayed live departure may coincide with another scheduled bus.
 if row.get('n','0')=='0':
  for t in index.get((sid,pattern,int(row.get('t'))%86400),()):
   if not t.get('activationOnly') and service_for_view(t,day):
    names.update(a['duty'] for a in t['aliases'])
 if 'S-24!' in names and ('S-24' in names):
  names.discard('S-24!')
  names.add('S-24')
 if not names:return False
 text=prefix+' · Kursówka: '+' / '.join(sorted(names))
 if text==note:return False
 row.set('vn',text)
 return True

def passenger_label(row,lines,vehicle=False):
 field='nr' if vehicle else 'r'
 if row.get(field,'').strip()!='MONIS':return False
 label=row.get('kwi','') if vehicle else row.get('vn','').partition(' · Kursówka: ')[2]
 names=label.split(' / ')
 pattern=row.get('wt' if vehicle else 'dd','').removeprefix('MONIS:')
 choices=lines.get(pattern,{})
 numbers={choices[n] for n in names if n in choices}
 if len(numbers)!=1:return False
 number=numbers.pop()
 row.set(field,number if number.isdigit() else '')
 if not vehicle and 'S-66' in names:
  names=[n for n in names if not n.startswith('WIELOPOLE-')]
  row.set('vn',row.get('vn').partition(' · Kursówka: ')[0]+' · Kursówka: '+' / '.join(names))
 return True

def pattern_lines(app):
 mapping=getattr(app,'passenger_lines',None)
 if not mapping:return {}
 if getattr(app,'_line_source',None) is not mapping:
  lookup={}
  for t in app.network.trips:
   for alias in t.get('aliases',[]):
    k=(alias['duty'],alias['tripNo'])
    if k in mapping:
     group=lookup.setdefault(t['_pattern'],{})
     if k[0] in group and group[k[0]]!=mapping[k]:group[k[0]]=''
     else:group[k[0]]=mapping[k]
  app._line_lookup=lookup
  app._line_source=mapping
 return app._line_lookup

def merge_monis_departures(body,index=None,sid=None,lines=None):
 # Keep all source IDs for details.
 from xml.etree import ElementTree as ET
 if (b'MONIS' if isinstance(body,bytes) else 'MONIS') not in body:return body
 root=ET.fromstring(body)
 groups={};changed=False
 for d in root.findall('D'):
  if d.get('r','').strip()!='MONIS' or not d.get('t','').isdigit():continue
  if index and annotate_duty(d,index,sid):changed=True
  destination=key(' '.join(d.get('d','').removesuffix(' (ok.)').split()))
  if not destination:continue
  destination={'debica':'debica dworzec autobusowy','rzeszow':'rzeszow dworzec autobusowy'}.get(destination,destination)
  groups.setdefault((d.get('iks'),d.get('t'),destination),[]).append(d)
 for rows in groups.values():
  if len(rows)<2:continue
  live={r.get('n') for r in rows if r.get('n') not in ('','0',None)}
  if len(live)>1:continue
  def rank(r):
   return (r.get('n') in live,not r.get('d','').endswith(' (ok.)'),'Kursówka:' in r.get('vn',''),'S-6' in r.get('vn',''))
  best=max(rows,key=rank)
  labels=[];duties=[];variants=[]
  for r in [best]+[x for x in rows if x is not best]:
   note=r.get('vn','')
   for field in note.split(' · '):
    if field.startswith('Kursówka: '):
     duties.extend(field.partition(':')[2].strip().split(' / '))
    elif field and (r is best or field.startswith('Początek kursu: ')):labels.append(field)
   variants.append({'i':r.get('i'),'dd':r.get('dd')})
   if r is not best:root.remove(r)
  if duties:labels.append('Kursówka: '+' / '.join(dict.fromkeys(duties)))
  best.set('vn',' · '.join(dict.fromkeys(labels)))
  best.set('srgVariants',json.dumps(variants,separators=(',',':')))
  changed=True
 if lines:
  for row in root.findall('D'):
   if passenger_label(row,lines):changed=True
 return ET.tostring(root,encoding='utf-8') if changed else body

def local_buses():
 if __package__:from . import rzeszow_rt
 else:import rzeszow_rt
 return rzeszow_rt.vehicles(sources={'MPK','PKS'})

def idle_positions(path,reported=None):
 # Only line-filtered map requests need extra positions. Keep targeted queries exact.
 import xml.etree.ElementTree as ET
 parsed=urlparse(path)
 args=parse_qs(parsed.query)
 if any(args.get(k) for k in ('cIdLst','cNbLst','cKrsLst')):return
 if not any(args.get(k) for k in ('cRouteLst','cDirLst','cTrackLst')):return
 profile=parsed.path.split('/')[-3]
 if profile not in ('combined','regional','wszystko','rzeszow'):return
 if __package__:from . import combined_compat as cc
 else:import combined_compat as cc
 job=None
 if profile!='rzeszow':
  job=cc.MKS.start('GetVehicles',dict.fromkeys(('cRouteLst','cDirLst','cTrackLst','cIdLst','cNbLst','cKrsLst'),''))
 routes=cc.selected(args.get('cRouteLst',[''])[0])
 if profile!='combined' and routes!={'_'}:
  for v in local_buses():
   if v.get('tripId'):continue
   attrs=dict.fromkeys(('lp','dp','dw','o','s','nk','is','nap'),'0')
   attrs.update(id=str(v['id'] if profile=='rzeszow' else -1-v['id']),nb=str(v['number']),nr='S',wt='',kr='',ik='0',
                op=v['source']+' · Bez kursu',p='A',vt='A',x=str(v['lon']),y=str(v['lat']),px=str(v['lon']),py=str(v['lat']))
   yield ET.Element('V',attrs)
 if job is not None:
  try:snapshot=ET.fromstring(job.result(timeout=.55))
  except Exception:return
  variants=cc.selected(args.get('cTrackLst',[''])[0])|cc.selected(args.get('cDirLst',[''])[0])
  for v in snapshot.findall('V'):
   if reported is not None:reported.add(v.get('id'))
   if normalize_vehicle(v):
    if '_' not in routes and not any('MKS-'+v.get(k,'') in variants for k in ('ik','nk')):continue
   elif routes=={'_'} or v.get('ik')!='0' or v.get('nr','').strip():continue
   if v.get('id'):
    try:
     if not (0<float(v.get('x','0'))<180 and 0<float(v.get('y','0'))<90):continue
    except ValueError:continue
    yield v

if __package__:from .technical_live import technical_run,kind,normalize_vehicle,match_variants
else:from technical_live import technical_run,kind,normalize_vehicle,match_variants

def bridge_gps_gap(app,root,path):
 # Only reuse a recent complete group if that entire operator is missing.
 # Never widen a vehicle, route or trip filter or extend the cache on replay.
 import time,copy
 parsed=urlparse(path)
 profile=parsed.path.split('/')[-3] if parsed.path.count('/')>=3 else ''
 if profile not in ('combined','regional','wszystko','rzeszow'):return False
 if any(parse_qs(parsed.query).get(k) for k in ('cRouteLst','cTrackLst','cDirLst','cIdLst','cNbLst','cKrsLst')):return False
 now=time.monotonic()
 cache=app.__dict__.setdefault('_lastMapGroups',{})
 groups={'MPK':[],'PKS':[],'MKS':[]}
 for v in root.findall('V'):
  raw=v.get('id','')
  if not raw.removeprefix('-').isdigit():continue
  n=int(raw)
  if profile!='rzeszow':
   if 0<n<10000000:groups['MKS'].append(v)
   n=-1-n
  if 70000000<=n<80000000:groups['MPK'].append(v)
  if 80000000<=n<90000000:groups['PKS'].append(v)
 changed=False
 for source,items in groups.items():
  key=(profile,source)
  if items:
   cache[key]=(now,copy.deepcopy(items))
  else:
   stamp,saved=cache.get(key,(-100,[]))
   if 0<=now-stamp<=20:
    for v in copy.deepcopy(saved):
     v.set('positionSource','lastKnown')
     v.set('op',v.get('op','')+' · ostatnia pozycja')
     root.append(v)
     changed=True
 return changed

def technical_gap(app,root,path,reported):
 import time,copy
 url=urlparse(path)
 if not any('/'+p+'/' in url.path for p in ('combined','regional','wszystko')):return False
 args=parse_qs(url.query)
 if any(args.get(k) for k in ('cIdLst','cNbLst','cKrsLst')):return False
 if any(args.get(k) for k in ('cRouteLst','cDirLst','cTrackLst')):
  if '_' not in {s.strip(" []'\"") for s in args.get('cRouteLst',[''])[0].split(',')}:return False
 cache=app.__dict__.setdefault('_lastTechnical',{})
 if not cache and not any(v.get('nr')=='_' for v in root.findall('V')):return False
 now=time.monotonic()
 seen=set()
 for v in root.findall('V'):
  vid=v.get('id','')
  if not vid.isdigit() or not 0<int(vid)<10000000:continue
  seen.add(vid)
  if v.get('positionSource')=='lastKnown':continue
  if v.get('nr')=='_' and v.get('ik','').isdigit() and int(v.get('ik'))>0 and v.get('x') and v.get('y'):
   cache[vid]=(now,copy.deepcopy(v))
  else:cache.pop(vid,None)
 changed=False
 for vid,(stamp,v) in list(cache.items()):
  if now-stamp>45 or (vid in reported and vid not in seen):
   cache.pop(vid,None)
  elif vid not in seen:
   old=copy.deepcopy(v)
   old.set('positionSource','lastKnown')
   old.set('op',old.get('op','')+' · ostatnia pozycja')
   root.append(old)
   changed=True
 return changed

def classic_vehicle_xml(body,lines=None,path='',app=None):
 # Legacy Android reads these attributes unconditionally even without a next trip.
 from xml.etree import ElementTree as ET
 root=ET.fromstring(body)
 changed=bridge_gps_gap(app,root,path) if app is not None else False
 seen={v.get('id') for v in root.findall('V')}
 reported=set()
 for v in idle_positions(path,reported):
  if v.get('id') and v.get('id') not in seen:
   seen.add(v.get('id'))
   root.append(v)
   changed=True
 idle_ids=None
 for v in root.findall('V'):
  mks=v.get('id','').isdigit() and 0<int(v.get('id'))<10000000 and '/rzeszow/' not in path and '/compat/' not in path
  if mks and v.get('positionSource')!='lastKnown' and normalize_vehicle(v):
   changed=True
  elif technical_run(v.get('nr',''),v.get('op','')) and not v.get('op','').startswith('Następny kurs:'):
   v.set('nr','_')
   if not v.get('op','').strip():v.set('op','Przejazd techniczny')
   changed=True
  elif v.get('ik')=='0' and v.get('id','').isdigit() and int(v.get('id'))<10000000 and '/rzeszow/' not in path and '/compat/' not in path and (not v.get('nr','').strip() or v.get('op','').startswith('Następny kurs:')):
   # Show the assigned departure while waiting, without starting the trip.
   line=v.get('nnr','').strip()
   destination=v.get('nop','').strip()
   if technical_run(line,destination):
    line='_'
    if destination in ('','_','-'):destination='Przejazd techniczny'
   assigned=line not in ('','-') and destination not in ('','_','-',line)
   v.set('nr',line if assigned else 'S')
   v.set('wt',v.get('nwt','') if assigned else '')
   v.set('kr',v.get('nkr','') if assigned else '')
   v.set('op',destination if assigned else 'Bez kursu')
   changed=True
  if v.get('ik') in ('0','-1') and not v.get('nr','').strip() and v.get('op','').startswith(('MPK · GPS','PKS · GPS')):
   if idle_ids is None:idle_ids={x['id'] for x in local_buses() if not x.get('tripId')}
   raw=v.get('id','')
   if raw.removeprefix('-').isdigit() and (int(raw) if not raw.startswith('-') else -1-int(raw)) in idle_ids:
    v.set('nr','S')
    v.set('op',v.get('op').split(' · ')[0]+' · Bez kursu')
    changed=True
  if mks and app is not None and match_variants(app,v):changed=True
  if lines and passenger_label(v,lines,True):changed=True
  for field in ('c','nnr','nwt','nop','nkr','kwi'):
   if field not in v.attrib:
    v.set(field,'')
    changed=True
  if not v.get('nap'):
   v.set('nap','0')
   changed=True
 if app is not None and technical_gap(app,root,path,reported):changed=True
 if parse_qs(urlparse(path).query).get('cRouteLst',[''])[0].strip(" []'\"")== '_':
  for v in root.findall('V'):
   if v.get('nr','').strip()!='_':
    root.remove(v)
    changed=True
 return ET.tostring(root,encoding='utf-8') if changed else body

def n1_departures(app,sid,body):
 import sqlite3
 from contextlib import closing
 from xml.etree import ElementTree as ET
 sid={182:119,189:116,284:116}.get(sid,sid)
 if sid not in (119,706,116):return body
 db=app.root/'data/mybus-combined.sqlite'
 if not db.exists():return body
 now=app.now()
 clock=now.hour*3600+now.minute*60+now.second
 root=ET.fromstring(body)
 changed=False
 try:
  with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)) as c:
   for days in (0,1):
    day=now.date()+timedelta(days=days)
    stamp=day.strftime('%Y%m%d')
    query="""SELECT o.odjazdy,k.opis_tabl,k.war_trasy,k.id_krn FROM kalendarz d
      JOIN odjazdy o ON d.td_rj=o.typ_dnia JOIN kierunki k ON k.id_krn=o.id_krn
      WHERE d.dt_kal=? AND o.bus_stop_id=? AND o.numer_lini='_    '
      AND o.id_krn IN (790001,790021,790024)"""
    for raw,dest,var,ident in c.execute(query,(day.isoformat()+' 00:00:00',sid)):
     sec=int(raw.split(',')[0])
     t=sec+86400*days
     if t<clock or any(x.get('r','').strip()=='_' and x.get('iks')==stamp and x.get('t') in (str(t),str(sec)) for x in root.findall('D')):continue
     row=ET.Element('D',{'i':str(ident),'di':'0_0','n':'0','t':str(t),'r':'_','dd':var,'d':dest,'p':'A','kn':'','vr':str(t-clock),'m':'3','v':f'{sec//3600:02}:{sec//60%60:02}','vn':'','iks':stamp,'ip':str(sid)})
     root.insert(next((i for i,x in enumerate(root) if x.tag=='D' and x.get('t','').isdigit() and int(x.get('t'))>t),len(root)),row)
     changed=True
 except sqlite3.Error:return body
 return ET.tostring(root,encoding='utf-8') if changed else body

def map_query(path):
 # Classic myBus sends two sentinels when favorites are empty after upgrade.
 base,_,query=path.partition('?')
 if not base.endswith('/SchedulesService.svc/GetVehicles'):return path
 args=parse_qs(query,keep_blank_values=True)
 fields=('cRouteLst','cDirLst')
 if all(args.get(k)==['%none%'] for k in fields) and all(
     all(v in ('','%none%') for v in args.get(k,[]))
     for k in ('cTrackLst','cIdLst','cNbLst','cKrsLst')):
  for k in (*fields,'cTrackLst','cIdLst','cNbLst','cKrsLst'):args.pop(k,None)
  return base+('?' + urlencode(args,doseq=True) if args else '')
 return path

ROOT=Path(__file__).parent
E=lambda x:html.escape(str(x),quote=True)
NOTICE='Dane testowe z rozkładu SRG. Pokazujemy tylko znane godziny. Dni kursowania, ferie i święta wymagają potwierdzenia przewoźnika.'

class PassengerApp:
 def __init__(self,root=ROOT,base='',feed='http://127.0.0.1:8790/api/vehicles',now=None,build_mode=False):
  self.root=Path(root);self.base=base.rstrip('/');self.network=Network(json.loads((self.root/'data/schedules.json').read_text(encoding='utf-8-sig')),share_routes=build_mode);self.feed=feed;self.now=now or (lambda:datetime.now(ZoneInfo('Europe/Warsaw')))
  original=self.root/'data/original-departures.json'
  if original.exists():self.network.import_departures(json.loads(original.read_text(encoding='utf-8-sig')))
  n=self.network
  self.dataset_version='';self.dataset=b''
  if not build_mode:
   bundle={'schema':1,'stops':list(n.stops.values()),'lines':list(n.lines.values()),'patterns':list(n.patterns.values()),'trips':n.trips,'walks':n.walks,'original':n.original_departures,'snapshot':getattr(n,'original_snapshot','')}
   raw=json.dumps(bundle,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf8')
   self.dataset_version=hashlib.sha256(raw).hexdigest();self.dataset=raw
  self.vehicle_provider=None
  self.network.live_provider=lambda:self.vehicle_provider() if self.vehicle_provider else []
  self.network.current_day=lambda:self.now().date()
  # No planner warm-up here. Automatic data updates may replace this
  # instance on boot. Build a profile once, when an actual query needs it.
 def response(self,h,status,body,content='text/html; charset=utf-8',headers=None):
  if status==200 and h.path.partition('?')[0].endswith('/SchedulesService.svc/GetRouteVariantWithTransitPoints') and 'xml' in content:
   if __package__:from .local_roads import expand
   else:from local_roads import expand
   body=expand(body)
  if status==200 and h.path.partition('?')[0].endswith('/SchedulesService.svc/GetVehicles') and 'xml' in content:
   body=classic_vehicle_xml(body,pattern_lines(self),h.path,self)
  if status==200 and h.path.partition('?')[0].endswith('/SchedulesService.svc/GetTimeTableReal') and 'xml' in content:
   if any(label in (body.encode() if isinstance(body,str) else body).upper() for label in (b'DOJAZD',b'ZJAZD',b'WYJAZD',b'TECHNICZNY')):
    import xml.etree.ElementTree as ET
    tree=ET.fromstring(body)
    for row in tree.findall('D'):
     if technical_run(row.get('r'),row.get('d')):row.set('r','_')
    body=ET.tostring(tree,encoding='utf-8')
   group=parse_qs(urlparse(h.path).query).get('nBusStopGroupId',['0'])[0]
   if group in ('','0','-1'):
    sid=parse_qs(urlparse(h.path).query).get('nBusStopId',['0'])[0]
    sid=int(sid) if sid.isdecimal() and len(sid)<12 else 0
    if any('/'+p+'/' in h.path for p in ('combined','regional','wszystko')):
     if __package__:from .technical_live import departures
     else:from technical_live import departures
     body=departures(self,sid,n1_departures(self,sid,body))
    if 10000000<=sid<20000000:sid-=10000000
    if not hasattr(self,'_dutyIndex'):self._dutyIndex=duty_index(self.network)
    body=merge_monis_departures(body,self._dutyIndex,self.network.canonical_stop(sid),pattern_lines(self))
  try:h._mybusStatus=(status,len(body) if body is not None else 0)
  except Exception:pass
  return self._response(h,status,body,content,headers)
 def _response(self,h,status,body,content='text/html; charset=utf-8',headers=None):
  if isinstance(body,str):body=body.encode('utf8')
  h.send_response(status);h.send_header('Content-Type',content);h.send_header('Content-Length',str(len(body)));h.send_header('Cache-Control','no-store');h.send_header('X-Content-Type-Options','nosniff')
  for k,v in (headers or {}).items():h.send_header(k,v)
  h.end_headers();h.wfile.write(body)
 def handle(self,h):
  h.path=map_query(h.path)
  url=urlparse(h.path)
  if url.path in {self.base+'/'+p+'/SchedulesService.svc/GetConnections' for p in ('combined','regional','wszystko')}:
   try:
    if __package__:from .mks_plan import search
    else:from mks_plan import search
    result=search(self,{k:v[-1] for k,v in parse_qs(url.query).items()})
   except (ValueError,KeyError):result=None
   except Exception:
    import logging
    logging.exception('MKS planner fallback')
    result=None
   if result:
    self.response(h,200,result,'application/xml; charset=utf-8',{'X-MyBus-Node':'mks-local'})
    return True
  if url.path in {self.base+'/'+p+'/SchedulesService.svc/GetRouteVariantWithTransitPoints' for p in ('combined','regional','wszystko')}:
   if __package__:from .local_roads import route
   else:from local_roads import route
   result=route(self,{k:v[-1] for k,v in parse_qs(url.query).items()})
   if result:
    self.response(h,200,result,'application/xml; charset=utf-8')
    return True
  if 'GetRouteVariantWithTransitPoints' in h.path or h.path.startswith('/mymonis/technical-routes.json'):
   if __package__:from .technical_live import technical_response
   else:from technical_live import technical_response
   if technical_response(self,h):return True
  if h.path.startswith('/mymonis/node-data/'):
   if __package__:from .node_snapshot import serve
   else:from node_snapshot import serve
   return serve(self,h)
  if '/SchedulesService.svc/' in h.path:
   if __package__:from . import passenger_bridge as bridge
   else:import passenger_bridge as bridge
   if not local_duty_request(self,h.path) and bridge.forward(self,h):return True
  # Dziennik zapytań myBusa (2026-12-08: „nie działa wszystko” — bez logów nie widać, co telefon wysyła).
  # Bez adresów IP; plik ograniczony do ok. 5 MB.
  if '/SchedulesService.svc/' not in h.path:return self._handle(h)
  import time,traceback
  start=time.time();error=''
  try:return self._handle(h)
  except Exception:error=traceback.format_exc(limit=6);raise
  finally:
   try:
    log=Path(__file__).parent/'mybus-requests.log'
    if log.exists() and log.stat().st_size>5_000_000:log.replace(log.with_suffix('.log.1'))
    with log.open('a',encoding='utf-8') as f:f.write('%s %.2fs %s %s%s\n'%(time.strftime('%Y-%m-%d %H:%M:%S'),time.time()-start,getattr(h,'_mybusStatus',''),h.path[:400],('\n'+error) if error else ''))
   except Exception:pass
 def _handle(self,h):
  url=urlparse(h.path)
  if self.base and not (url.path==self.base or url.path.startswith(self.base+'/')):return False
  path=url.path[len(self.base):] or '/';q={k:v[-1] for k,v in parse_qs(url.query).items()};lite=path.startswith('/lite');home=self.base+('/lite' if lite else '/')
  try:from .schedule_download import handle as download_schedule, metadata as schedule_metadata
  except ImportError:from schedule_download import handle as download_schedule, metadata as schedule_metadata
  if download_schedule(self,h,path):return True
  try:answer=schedule_metadata(self,path,q)
  except (OSError,ValueError,KeyError):return self.response(h,503,'Rozkład chwilowo niedostępny') or True
  if answer is not None:return self.response(h,200,answer,'application/xml; charset=utf-8') or True
  # Legacy clients poll dispatcher messages even with the map closed.
  # This method only proxies MKS and needs no timetable or planner graph.
  if path in ('/combined/SchedulesService.svc/GetDispatcherMessages','/regional/SchedulesService.svc/GetDispatcherMessages','/wszystko/SchedulesService.svc/GetDispatcherMessages','/rzeszow/SchedulesService.svc/GetDispatcherMessages','/compat/SchedulesService.svc/GetDispatcherMessages'):
   messages='<R/>'
   if not path.startswith(('/rzeszow/','/compat/')):
    try:from .combined_compat import MKS
    except ImportError:from combined_compat import MKS
    try:messages=MKS.get('GetDispatcherMessages',q)
    except Exception:pass
   return self.response(h,200,messages,'application/xml; charset=utf-8') or True
  if path=='/techniczne.txt':
   if __package__:from .technical_live import daily_text
   else:from technical_live import daily_text
   return self.response(h,200,daily_text(self),'text/plain; charset=utf-8') or True
  if path=='/techniczne':
   file=Path(getattr(self,'regional_source_root',ROOT)).parent/'dane/data-updates/mks-technical.json'
   rows=json.loads(file.read_bytes()) if file.exists() else []
   page='<meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>MKS Dębica · _</title><style>body{font:17px system-ui;max-width:42em;margin:auto;padding:1em;color:#142941}p{border-top:1px solid #ccc;padding:1em 0}b{color:#075ca1}</style><h1>_ · Przejazdy techniczne</h1>MKS Dębica · Odjazdy zaobserwowane na mapie MKS. Lista jest częściowa. Godziny dotyczą wyłącznie podanych dni.'
   for day in sorted({r['day'] for r in rows},reverse=True):
    page+='<h2>'+E(day)+'</h2>'
    for r in sorted((x for x in rows if x['day']==day),key=lambda x:x['at']):
     page+='<p><b>_   '+E(r['at'])+' · '+E(kind(r['origin'],r['destination']))+'</b><br>'+E(r['origin'])+' → '+E(r['destination'])+'</p>'
   return self.response(h,200,page) or True
  if path=='/regional/sources':
   try:
    try:from .regional_compat import get_app
    except ImportError:from regional_compat import get_app
    sources=json.loads((get_app(self).root/'data/sources.json').read_text(encoding='utf-8'))
    body='<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Źródła rozkładów Rzeszowa</title><h1>Źródła danych</h1>'
    for source in sources:body+='<h2>'+E(source['source']+' Rzeszów')+'</h2><p>Pobrano: '+E(source['importDate'])+'. Dane przetworzone do wspólnego profilu.</p><p><a href="'+E(source['sourceUrl'])+'">Plik źródłowy</a></p><pre style="white-space:pre-wrap">'+E(json.dumps(source,ensure_ascii=False,indent=2))+'</pre>'
    body+='<p>ZTM Rzeszów / Gmina Miasto Rzeszów: źródło <a href="https://otwartedane.erzeszow.pl/dataset/rozklad-jazdy-transxchange">Open Data Rzeszów</a>. Dane przetworzone. Gmina Miasto Rzeszów nie ponosi odpowiedzialności za szkody wynikające z ponownego wykorzystania informacji z naruszeniem warunków ich udostępniania lub przepisów prawa.</p>'
    return self.response(h,200,body) or True
   except OSError:return self.response(h,503,'Dane są przygotowywane') or True
  if path.startswith('/regional/SchedulesService.svc/'):
   try:
    try:from .regional_compat import handle
    except ImportError:from regional_compat import handle
    reply=handle(self,path.rsplit('/',1)[-1],q)
    if not reply:return self.response(h,404,'Nieobsługiwana metoda') or True
    return self.response(h,200,reply[1],reply[0]) or True
   except (ValueError,KeyError):return self.response(h,400,'Nieprawidłowe dane zapytania') or True
  if path.startswith('/wszystko/SchedulesService.svc/'):
   try:
    try:from .regional_compat import handle_all
    except ImportError:from regional_compat import handle_all
    reply=handle_all(self,path.rsplit('/',1)[-1],q)
    if not reply:return self.response(h,404,'Nieobsługiwana metoda') or True
    return self.response(h,200,reply[1],reply[0]) or True
   except (ValueError,KeyError):return self.response(h,400,'Nieprawidłowe dane zapytania') or True
  if path.startswith('/rzeszow/SchedulesService.svc/'):
   try:
    try:from .regional_compat import handle_rzeszow
    except ImportError:from regional_compat import handle_rzeszow
    reply=handle_rzeszow(self,path.rsplit('/',1)[-1],q)
    if not reply:return self.response(h,404,'Nieobsługiwana metoda') or True
    return self.response(h,200,reply[1],reply[0]) or True
   except (ValueError,KeyError):return self.response(h,400,'Nieprawidłowe dane zapytania') or True
  if path.startswith('/combined/SchedulesService.svc/'):
   try:
    try:from .combined_compat import Combined
    except ImportError:from combined_compat import Combined
    reply=Combined(self).handle(path.rsplit('/',1)[-1],q)
    if not reply:return self.response(h,404,'Nieobsługiwana metoda') or True
    return self.response(h,200,reply[1],reply[0]) or True
   except (ValueError,KeyError):return self.response(h,400,'Nieprawidłowe dane zapytania') or True
  if path.startswith('/compat/SchedulesService.svc/'):
   try:
    try:from .mybus_compat import Compat
    except ImportError:from mybus_compat import Compat
    result=Compat(self).handle(path.rsplit('/',1)[-1],q)
    if result:return self.response(h,200,result[1],result[0]) or True
    return self.response(h,501,'Funkcja niedostępna w wariancie testowym','text/plain; charset=utf-8') or True
   except (ValueError,KeyError):return self.response(h,400,'Nieprawidłowe parametry','text/plain') or True
  prefs=SimpleCookie();prefs.load(h.headers.get('Cookie',''));simulations=prefs.get('mymonis_sim',type('C',(),{'value':'0'})()).value!='0'
  prefHeaders={}
  if path=='/api/dataset-version':return self.response(h,200,json.dumps({'schema':1,'version':self.dataset_version}),'application/json') or True
  if path=='/api/dataset':return self.response(h,200,self.dataset,'application/json') or True
  if q.get('simulations') in ('0','1'):
   simulations=q['simulations']=='1';prefHeaders['Set-Cookie']='mymonis_sim='+q['simulations']+'; Path='+(self.base or '/')+'; SameSite=Lax; Max-Age=31536000'
  if path=='/api/route':
   pattern=self.network.patterns.get(q.get('id',''))
   if not pattern:return self.response(h,404,'Nie znaleziono trasy') or True
   return self.response(h,200,json.dumps({'direction':pattern['direction'],'stops':[self.network.stops[i] for i in pattern['stops']]},ensure_ascii=False),'application/json') or True
  if path=='/api/stops':
   return self.response(h,200,json.dumps(list(self.network.stops.values()),ensure_ascii=False),'application/json') or True
  if path.startswith('/assets/'):
   name=path[8:];allowed={'style.css':'text/css','map.js':'application/javascript','leaflet.js':'application/javascript','leaflet.css':'text/css','roads.json':'application/json','apple-touch-icon.png':'image/png','myMonis-0.1.apk':'application/vnd.android.package-archive','myMonis-0.3.apk':'application/vnd.android.package-archive','myMonis-0.4.apk':'application/vnd.android.package-archive','myMonis-0.5.apk':'application/vnd.android.package-archive','myMonis-0.6.apk':'application/vnd.android.package-archive','ui.js':'application/javascript','settings.js':'application/javascript'}
   if name not in allowed:return self.response(h,404,'Nie znaleziono') or True
   return self.response(h,200,(self.root/'www'/name).read_bytes(),allowed[name]) or True
  if path=='/api/vehicles':
   try:
    if self.vehicle_provider:rows=self.vehicle_provider()
    else:
     with urllib.request.urlopen(self.feed,timeout=3) as f:rows=json.load(f)['vehicles']
    result={'available':True,'vehicles':[v for v in self.network.vehicles(rows,q.get('trip')) if simulations or not v['simulation']]}
   except Exception:result={'available':False,'vehicles':[],'message':'Brak połączenia z serwerem pojazdów'}
   return self.response(h,200,json.dumps(result,ensure_ascii=False),'application/json') or True
  try:
   screen=q.get('screen','home');current=self.now()
   for field in ('origin','destination'):
    if q.get(field,'').isdigit():q[field]=str(self.network.canonical_stop(int(q[field])))
   if screen=='stop' and q.get('id','').isdigit():q['id']=str(self.network.canonical_stop(int(q['id'])))
   if screen=='stop':q={k:v for k,v in q.items() if k not in ('date','time')}
   day=date.fromisoformat(q.get('date') or current.date().isoformat())
   if not 2020<=day.year<=2100:raise ValueError('Podaj prawidłową datę.')
   clock=q.get('time') or current.strftime('%H:%M');start=minute(clock)
   if start is None:raise ValueError('Podaj godzinę HH:MM.')
   n=self.network;cookies=SimpleCookie();cookies.load(h.headers.get('Cookie',''));fav=set(int(x) for x in cookies.get('mymonis_fav',type('C',(),{'value':''})()).value.split(',') if x.isdigit());headers=dict(prefHeaders);linefav=set(cookies.get('mymonis_lines',type('C',(),{'value':''})()).value.split(','))
   if 'favoriteLine' in q:
    lid=q['favoriteLine']
    if lid not in n.lines:raise ValueError('Nieznana linia.')
    linefav.symmetric_difference_update({lid});headers['Set-Cookie']='mymonis_lines='+','.join(sorted(x for x in linefav if x in n.lines))+'; Path='+(self.base or '/')+'; SameSite=Lax; Max-Age=31536000'
    headers['Location']=home+'?'+urlencode({k:v for k,v in q.items() if k!='favoriteLine'})
    return self.response(h,303,'',headers=headers) or True
   if 'favorite' in q:
    i=int(q['favorite']);fav.symmetric_difference_update({i});fav={x for x in fav if x in n.stops};headers['Set-Cookie']='mymonis_fav='+','.join(str(x) for x in sorted(fav)[:50])+'; Path='+ (self.base or '/')+'; SameSite=Lax; Max-Age=31536000'
    clean={k:v for k,v in q.items() if k!='favorite'};headers['Location']=home+'?'+urlencode(clean)
    return self.response(h,303,'',headers=headers) or True
   def link(screen,text,**values):return '<a href="'+E(home+'?'+urlencode({'screen':screen,**values}))+'">'+E(text)+'</a>'
   def stopname(i):return n.stops.get(int(i),{}).get('name','Nieznany przystanek')
   def tabs(items,active):
    return '<div class="classicTabs">'+''.join('<a class="'+('active' if value==active else '')+'" href="'+E(home+'?'+urlencode(values))+'"><i>'+self.icon(icon)+'</i><span>'+E(text)+'</span></a>' for value,text,icon,values in items)+'</div>'
   def item(title,detail,href):return '<a class="row" href="'+E(href)+'"><strong>'+E(title)+'</strong><span>'+E(detail)+'</span><b class="chevron">&gt;</b></a>'
   screen=q.get('screen','home');body='';title='MONIS - informacja pasażerska'
   if screen=='home':
    body='<div class="menu">'
    for view,label,icon in [('stops','Szukaj przystanku','▣'),('lines','Szukaj linii','↔'),('vehicle','Szukaj pojazdu (nr taborowy)','▤'),('plan','Planer podróży','⇄'),('map','Mapa przystanków','⌖'),('settings','Ustawienia aplikacji','⚙'),('about','Informacje o programie','ⓘ'),('privacy','Prywatność','ⓘ')]:
     body+='<a class="menuRow" href="'+E(home+'?screen='+view)+'"><i>'+self.icon(view)+'</i><b>'+label+'</b></a>'
    body+='</div><div class="homeCity">MONIS · Dębica i okolice</div>'
   elif screen in ('stops','favorites','nearest'):
    title='Ulubione przystanki' if screen=='favorites' else 'Przystanki'
    body=tabs([(v,t,i,{'screen':v}) for v,t,i in [('stops','Wszystkie','stops'),('nearest','Najbliższe','map'),('favorites','Ulubione','star')]],screen)
    body+='<form class="searchStrip" method="get"><input type="hidden" name="screen" value="'+screen+'"><input name="q" aria-label="Szukaj przystanku" placeholder="Wpisz nazwę lub numer przystanku…" value="'+E(q.get('q',''))+'"><button>Szukaj</button></form>'
    rows=[s for s in n.stops.values() if (key(q.get('q','')) in key(s['name']) or q.get('q','')==str(s['id'])) and (screen!='favorites' or s['id'] in fav)]
    if screen=='nearest':
     if q.get('lat') and q.get('lon'):
      point={'lat':float(q['lat']),'lon':float(q['lon'])};rows=sorted(rows,key=lambda s:distance(point,s))[:20]
     else:
      rows=[];body+='<button id="locate">Znajdź przystanki w pobliżu</button><p id="locationStatus"></p>'
    else:rows=sorted(rows,key=lambda s:key(s['name']))
    for s in rows:
     destinations=sorted(set(p['direction'] for p in n.patterns.values() if s['id'] in p['stops']))
     href=home+'?'+urlencode({'screen':'stop','id':s['id'],'date':day.isoformat(),'time':clock})
     body+='<div class="stopCard"><a class="stopName" href="'+E(href)+'">'+self.icon('bus')+'<span>'+E(s['name'])+'</span><small>'+str(s['id'])+'</small></a><p class="stopDirection">→ '+E(', '.join(destinations))+'</p><div class="routeChips">'
     for lid in sorted(set(p['line'] for p in n.patterns.values() if s['id'] in p['stops'])):
      body+=link('line',n.lines[lid]['name'],id=lid)
     body+='</div></div>'
    if not rows and screen!='nearest':body+='<p>Nie znaleziono przystanków.</p>'
   elif screen=='settings':
    title='Ustawienia';body='<form method="get"><input type="hidden" name="screen" value="settings"><label>Symulacje rozkładu<select name="simulations"><option value="1"'+(' selected' if simulations else '')+'>Włączone</option><option value="0"'+(' selected' if not simulations else '')+'>Wyłączone</option></select></label><button>Zapisz ustawienia</button></form>'+'<h2>Wygląd i obsługa</h2><p>'+link('home','Menu główne')+'</p><p><a href="'+self.base+'/lite">Wersja uproszczona</a></p><p><a href="'+self.base+'/assets/myMonis-0.6.apk">Pobierz aplikację Android</a></p><p></p>'
    body+='<form id="displaySettings"><h2>Lista przystanków</h2><label>Domyślna zakładka<select data-pref="stopTab"><option value="stops">Wszystkie</option><option value="nearest">Najbliższe</option><option value="favorites">Ulubione</option></select></label><label><input type="checkbox" data-pref="showIds"> Pokazuj numer przystanku</label><label><input type="checkbox" data-pref="showLines"> Pokazuj linie przystanku</label><label><input type="checkbox" data-pref="showDirections"> Pokazuj kierunek przystanku</label><h2>Lista linii</h2><label>Domyślna zakładka<select data-pref="lineTab"><option value="all">Wszystkie linie</option><option value="favorite">Ulubione linie</option></select></label><h2>Mapa</h2><label><input type="checkbox" data-pref="showBusDirection"> Pokazuj kierunek docelowy</label><label>Domyślny typ mapy<select data-pref="layer"><option value="roads">Zwykła</option><option value="satellite">Satelitarna</option><option value="hybrid">Hybrydowa</option></select></label><label>Odświeżanie<select data-pref="refresh"><option value="15">15 s</option><option value="30">30 s</option><option value="55">55 s</option><option value="60">60 s</option></select></label><button>Zapisz ustawienia</button><span id="settingsSaved" role="status"></span></form>'
   elif screen=='privacy':
    title='Prywatność';body='<p>Położenie telefonu służy do obliczenia odległości od przystanków i pozostaje na urządzeniu. Nie śledzimy pasażera w tle.</p><p>Ulubione i ustawienie symulacji zapisują się na tym urządzeniu. Serwer otrzymuje standardowe żądania strony, adres IP oraz wybrane przystanki i datę podróży.</p>'
   elif screen=='about':
    title='O programie';body='<h2>myMonis</h2><p>Wersja 0.6 · niezależna informacja pasażerska MONIS.</p><p>Przystanki, kierunki, rozkłady, planowanie podróży i mapa pojazdów SRG.</p>'
   elif screen=='lines':
    title='Linie autobusowe';chosen=q.get('tab','all')
    body=tabs([('all','Wszystkie linie','lines',{'screen':'lines'}),('favorite','Ulubione linie','star',{'screen':'lines','tab':'favorite'})],chosen)
    body+='<form method="get" class="searchStrip"><input type="hidden" name="screen" value="lines"><input type="hidden" name="tab" value="'+E(chosen)+'"><input name="q" aria-label="Szukaj linii" placeholder="Wpisz nazwę trasy…" value="'+E(q.get('q',''))+'"><button>Szukaj</button></form><h2 class="sectionTitle">'+self.icon('bus')+' Linie autobusowe</h2><div class="lineGrid">'
    count=0
    for line in sorted(n.lines.values(),key=lambda l:l['name']):
     if chosen=='favorite' and line['id'] not in linefav:continue
     if key(q.get('q','')) not in key(line['name']):continue
     count+=1;lid=line['id']
     body+='<div class="lineCell"><a class="lineBadge" href="'+E(home+'?'+urlencode({'screen':'line','id':lid}))+'">'+E(line['name'])+'</a><a class="starToggle" aria-label="'+('Usuń linię z ulubionych' if lid in linefav else 'Dodaj linię do ulubionych')+'" href="'+E(home+'?'+urlencode({'screen':'lines','tab':chosen,'favoriteLine':lid}))+'">'+('★' if lid in linefav else '☆')+'</a></div>'
    body+='</div>'
    if not count:body+='<p>Brak linii w tym widoku.</p>'
   elif screen=='line':
    line=n.lines[q['id']];title='Warianty tras'
    body='<h2 class="sectionTitle">'+E(line['name'])+'</h2>'
    for pid in line['patterns']:
     pattern=n.patterns[pid];body+=item(pattern['direction'],stopname(pattern['stops'][0])+' – '+stopname(pattern['stops'][-1]),home+'?'+urlencode({'screen':'pattern','id':pid}))
   elif screen=='pattern':
    p=n.patterns[q['id']];title='Wariant trasy'
    body='<h2 class="variantHeader">'+self.icon('bus')+' '+E(p['direction'])+'</h2><p class="variantEnds">'+E(stopname(p['stops'][0])+' – '+stopname(p['stops'][-1]))+'</p><div class="stopChain">'
    for i,sid in enumerate(p['stops']):
     body+='<a class="stopNode '+('first' if i==0 else 'last' if i==len(p['stops'])-1 else '')+'" href="'+E(home+'?'+urlencode({'screen':'stop','id':sid,'date':day.isoformat(),'time':clock}))+'"><i></i><span>'+E(stopname(sid))+'</span><small>'+str(sid)+'</small></a>'
    body+='</div><div class="actions">'+link('map','Pokaż trasę na mapie',pattern=p['id'])+'</div>'
   elif screen=='stop' and int(q.get('id','0')) in n.original_departures:
    sid=int(q['id']);record=n.original_departures[sid];title=record['name'];mode=q.get('view','next')
    body=tabs([(v,t,i,{'screen':'stop','id':sid,'view':v}) for v,t,i in [('next','Najbliższe odjazdy','bus'),('day','Rozkład jazdy','calendar'),('hours','Rozkład godzinowy','calendar')]],mode)
    body+='<h2 class="stopHeading">'+self.icon('bus')+'<span>'+E(title)+'</span></h2><p>Rozkład ze strony MONIS · '+E(n.original_snapshot)+'</p>'
    def active_code(code):
     if code.startswith('6'):return day.weekday()==5 and service_for_view({'serviceCode':code,'serviceDays':[5]},day)
     if code.startswith('H'):return service_for_view({'serviceCode':'D'},day) and not service_for_view({'serviceCode':'S'},day)
     return service_for_view({'serviceCode':code},day)
    if mode=='next':
     departures=sorted(({'time':dep['time'],'code':dep.get('code',''),'direction':route['destination'],'via':route.get('via','')} for route in record.get('routes',[]) for dep in route.get('departures',[]) if minute(dep['time']) is not None and minute(dep['time'])>=start and active_code(dep.get('code',''))),key=lambda r:r['time'])
     for dep in departures:body+='<div class="departureRow">'+self.icon('bus')+'<span>'+E(dep['direction'])+('<small>przez '+E(dep['via'])+'</small>' if dep['via'] else '')+'<small>'+E(dep['code'])+'</small></span><b>'+E(dep['time'])+'</b></div>'
     if not departures:body+='<p>Brak odjazdów.</p>'
    elif mode=='hours':
     grouped={}
     for route in record.get('routes',[]):
      for dep in route.get('departures',[]):grouped.setdefault(dep['time'][:2],[]).append((dep,route['destination']))
     body+='<div class="hourTable">'
     for hour,rows in sorted(grouped.items()):body+='<div class="hourRow"><b>'+E(hour)+'</b><div>'+''.join('<span>'+E(dep['time'][3:]+' '+destination)+'<sup>'+E(dep.get('code',''))+'</sup></span> ' for dep,destination in sorted(rows,key=lambda x:x[0]['time']))+'</div></div>'
     body+='</div><p>Wszystkie godziny wraz z oznaczeniami dni kursowania.</p>'
    else:
     for route in record.get('routes',[]):
      body+='<h2>'+E(route['destination'])+'</h2>'+('<p>przez '+E(route['via'])+'</p>' if route.get('via') else '')+'<div class="originalTimes">'
      for dep in route.get('departures',[]):body+='<span>'+E(dep['time'])+'<sup>'+E(dep.get('code',''))+'</sup></span>'
      body+='</div>'
     body+='<p>Wszystkie godziny wraz z oznaczeniami dni kursowania.</p>'
    body+='<details><summary>Objaśnienia oznaczeń</summary><ul>'+''.join('<li>'+E(x)+'</li>' for x in record.get('legend',[]))+'</ul></details>'
    if any(sid in p['stops'] for p in n.patterns.values()):body+='<div class="actions">'+link('plan','Zaplanuj stąd',origin=sid)+link('map','Pokaż na mapie',stop=sid)+'</div>'
   elif screen=='stop':
    sid=int(q['id']);title=stopname(sid);mode=q.get('view','next')
    if sid not in n.stops:raise ValueError('Nieznany przystanek.')
    body=tabs([(v,t,i,{'screen':'stop','id':sid,'view':v,'date':day.isoformat(),'time':clock}) for v,t,i in [('next','Najbliższe odjazdy','bus'),('day','Rozkład jazdy','calendar'),('hours','Rozkład godzinowy','calendar')]],mode)
    body+='<h2 class="stopHeading">'+self.icon('bus')+'<span>'+E(title)+'</span><small>'+str(sid)+'</small></h2>'
    rows=[dict(r,displayDate=day.isoformat()) for r in n.departures(sid,day,start if mode=='next' else 0,200)]
    if mode=='hours':
     grouped={}
     for r in rows:grouped.setdefault(r['time'][:2],[]).append(r)
     body+='<div class="hourTable">'
     for hour,departures in sorted(grouped.items()):
      body+='<div class="hourRow"><b>'+hour+'</b><div>'
      for r in departures:body+=link('trip',r['time'][3:]+' '+r['direction'],id=r['trip'],date=r['serviceDate'])
      body+='</div></div>'
     body+='</div>'
    else:
     body+='<div class="departureColumns"><span>Kierunek</span><span>Odjazd</span></div>';shown_date=None
     for r in rows:
      if shown_date!=r['displayDate']:
       shown_date=r['displayDate'];body+='<h3 class="dayHeading">'+E(shown_date)+'</h3>'
      body+='<a class="departureRow" href="'+E(home+'?'+urlencode({'screen':'trip','id':r['trip'],'date':r['serviceDate']}))+'">'+self.icon('bus')+'<span>'+E(r['direction'])+'<small>Rozkład '+E(r['serviceCode'] or 'roboczy')+'</small></span><b>'+E(r['time'])+'</b></a>'
    if not rows:body+='<p>Brak odjazdów.</p>'
    body+='<div class="actions">'+link('stop','★ Usuń z ulubionych' if sid in fav else '☆ Dodaj do ulubionych',id=sid,favorite=sid,date=day.isoformat(),time=clock,view=mode)+link('plan','Zaplanuj stąd',origin=sid)+link('map','Pokaż na mapie',stop=sid)+'</div>'
   elif screen=='trip':
    t=next(t for t in n.trips if t['id']==q['id']);title=t['direction'];body='<h2>'+E(t['departure']+' - '+t['arrival'])+'</h2><p>Oznaczenie: '+E(t.get('serviceCode') or 'niepodane')+'</p>'
    if not service_for_view(t,day):body+='<p class="serviceWarning">Kurs nie kursuje w tym dniu.</p>'
    body+='<p class="actions">'+link('map','Mapa tego kierunku',pattern=t['_pattern'])+'</p>'
    if lite:body+=self.live_list(t['id'],simulations)
    if not lite:body+='<div id="vehicles" data-trip="'+E(t['id'])+'">Sprawdzanie pojazdów…</div>'
    for s in t['route']:body+=item((s.get('time') or '-')+' · '+s['name'],'Przystanek',home+'?'+urlencode({'screen':'stop','id':s['id'],'date':day.isoformat()}))
    if not lite:body+='<script src="'+self.base+'/assets/map.js"></script>'
   elif screen=='plan':
    title='Zaplanuj podróż';body='<form method="get"><input type="hidden" name="screen" value="plan">'
    for field,label in [('origin','Skąd'),('destination','Dokąd')]:
     body+='<label>'+label+('<input class="stopFilter" data-select="'+field+'" placeholder="Wpisz nazwę przystanku" aria-label="Szukaj: '+label+'">' if not lite else '')+'<select name="'+field+'"><option value="">Wybierz przystanek</option>'
     for s in sorted((s for s in n.stops.values() if any(s['id'] in p['stops'] for p in n.patterns.values())),key=lambda s:(key(s['name']),s['id'])):body+='<option value="'+str(s['id'])+'"'+(' selected' if q.get(field)==str(s['id']) else '')+'>'+E(s['name']+' - w stronę: '+', '.join(sorted(set(p['direction'] for p in n.patterns.values() if s['id'] in p['stops']))))+'</option>'
     body+='</select></label>'
    if not lite:body+='<button type="button" id="swapStops">⇅ Zamień przystanki</button>'
    body+='<div class="journeyMode"><label><input type="radio" name="when" value="depart"'+(' checked' if q.get('when')!='arrive' else '')+'> Odjazd</label><label><input type="radio" name="when" value="arrive"'+(' checked' if q.get('when')=='arrive' else '')+'> Przyjazd</label></div>'
    body+=self.datetime_fields(day,clock,lite)+'<label>Przesiadki<select name="changes">'+''.join('<option value="'+str(i)+'"'+(' selected' if q.get('changes','1')==str(i) else '')+'>'+('Bez przesiadek' if not i else 'Do '+str(i)+(' przesiadki' if i==1 else ' przesiadek'))+'</option>' for i in range(3))+'</select></label><label><input type="checkbox" name="walk" value="1"'+(' checked' if 'origin' not in q or q.get('walk')=='1' else '')+'> Dojście do pobliskiego przystanku (do 250 m)</label><button class="primary">Szukaj połączenia</button></form>'
    if q.get('origin') and q.get('destination'):
     journeys=(n.plan_arrive if q.get('when')=='arrive' else n.plan)(int(q['origin']),int(q['destination']),day,start,int(q.get('changes','1')),q.get('walk')=='1')
     for j in journeys:
      body+='<article class="journey"><h2>'+hhmm(j['departure'])+' - '+hhmm(j['arrival'])+(' · następny dzień' if j['arrival']>=1440 else ' · poprzedni dzień' if j['departure']<0 else '')+'</h2><p>'+str(j['duration'])+' min · przesiadki: '+str(j['transfers'])+'</p>'
      for leg in j['legs']:
       if leg['kind']=='walk':body+='<p class="walking">Pieszo: '+E(stopname(leg['from']))+' - '+E(stopname(leg['to']))+' · '+str(leg['minutes'])+' min</p>'
       else:body+='<div class="leg"><b>'+hhmm(leg['depart'])+(' (+1 dzień)' if leg['depart']>=1440 else ' (-1 dzień)' if leg['depart']<0 else '')+' '+E(stopname(leg['from']))+'</b><p>MONIS → '+E(leg['direction'])+'</p><b>'+hhmm(leg['arrive'])+(' (+1 dzień)' if leg['arrive']>=1440 else ' (-1 dzień)' if leg['arrive']<0 else '')+' '+E(stopname(leg['to']))+'</b><p>'+link('trip','Szczegóły kursu i pojazdy',id=leg['sourceTrip'],date=leg['serviceDate'])+'</p></div>'
      body+='</article>'
     if not journeys:body+='<p>Brak połączenia.</p>'
   elif screen=='vehicle':
    title='Pojazd po numerze taborowym';body=self.vehicle_screen(q.get('nr',''),home)
   elif screen=='map':
    title='Mapa autobusów'
    if lite:body=self.live_list(simulations=simulations)+link('map','Odśwież pojazdy')
    else:
     body='<div class="mapStage"><div id="map" data-pattern="'+E(q.get('pattern',''))+'" data-stop="'+E(q.get('stop',''))+'"></div><button id="mapLayersButton" class="mapFloat" aria-label="Warstwy mapy">＋</button><div id="mapLayers" hidden><button data-layer="roads">Mapa zwykła</button><button data-layer="satellite">Mapa satelitarna</button><button data-layer="hybrid">Mapa hybrydowa</button></div><div id="mapSettings" hidden><h2>Ustawienia mapy</h2><label>Przystanki<select id="mapMode"><option value="point">Wokół wybranego punktu</option><option value="gps">Wokół aktualnej pozycji</option><option value="favorites">Ulubione</option></select></label><label>Autocentrowanie<select id="mapCenter"><option value="none">Wyłączone</option><option value="gps">Do aktualnej pozycji</option><option value="content">Do zawartości mapy</option></select></label><label>Odległość: <b id="radiusValue">1000 m</b><input id="mapRadius" type="range" min="100" max="5000" step="100" value="1000"></label><label><input id="showSimulations" type="checkbox"'+(' checked' if simulations else '')+'> Symulacje rozkładu</label><button id="closeMapSettings">OK</button></div><p id="mapStatus" role="status"></p><div class="mapToolbar"><button id="mapSettingsButton" aria-label="Ustawienia mapy">⚙</button><button id="mapLocate" aria-label="Moja pozycja">◎</button><button id="fitMap" aria-label="Cała zawartość">⌗</button><button id="networkMap" aria-label="Cała sieć">▧</button><button id="refreshMap" aria-label="Odśwież">↻</button></div></div><div id="vehicles" class="vehicleList"></div><script src="'+self.base+'/assets/leaflet.js"></script><script src="'+self.base+'/assets/map.js"></script>'
   else:raise ValueError('Nie znaleziono widoku.')
   if screen=='trip':
    body='<div class="simulationSwitch"><label><input id="showSimulations" type="checkbox"'+(' checked' if simulations else '')+'> Symulacje rozkładu</label><span></span></div>'+body
   if lite and screen in ('map','trip'):
    body=body.replace('<input id="showSimulations" type="checkbox"'+(' checked' if simulations else '')+'> Symulacje rozkładu',link(screen,'Wyłącz symulacje' if simulations else 'Włącz symulacje',**{**{k:v for k,v in q.items() if k not in ('screen','simulations')},'simulations':'0' if simulations else '1'}))
   nav=''.join(link(s,t) for s,t in [('home','Start'),('stops','Przystanki'),('lines','Linie'),('vehicle','Pojazd'),('plan','Podróż'),('map','Mapa'),('favorites','Ulubione')])
   styles='<style>header{background:#175174;padding:12px}.brand{font-size:28px;font-weight:bold;color:white;text-decoration:none}header small{display:block;color:white}body{font-family:Arial,sans-serif;background:#eef3f6;color:#183248;margin:0}h1{background:#175174;color:white;padding:14px;margin:0}h2{font-size:18px}a{color:#145a82}nav{padding:10px;background:#d3e9f4}nav a{margin-right:12px}main{padding:12px}label{display:block;margin:10px 0}input,select{max-width:100%}button{padding:8px}.row{display:block;border-bottom:1px solid #acbec9;padding:13px 4px;text-decoration:none}.row span{display:block}.chevron{display:none}.notice{padding:12px;font-size:12px;background:#fff0ca}.leg{border-left:4px solid #25779f;padding:8px}.journey{border:1px solid #a9bbc7;padding:12px;margin-top:16px}</style>' if lite else '<script src="'+self.base+'/assets/settings.js"></script><link rel="stylesheet" href="'+self.base+'/assets/style.css"><link rel="stylesheet" href="'+self.base+'/assets/leaflet.css">'
   head='<!DOCTYPE html><html lang="pl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="apple-mobile-web-app-capable" content="yes"><link rel="apple-touch-icon" href="'+self.base+'/assets/apple-touch-icon.png"><title>'+E(title)+' - myMonis</title>'+styles+'</head>'
   page=head+'<body data-base="'+E(self.base)+'"><header><a class="brand" href="'+E(home)+'">my<span>Monis</span></a><small>Informacja pasażerska · wersja 0.6</small></header><nav>'+nav+'</nav><main><h1>'+E(title)+'</h1>'+body+'</main><footer><p class="notice">'+(NOTICE if screen=='about' else '')+'</p><p>'+('<a href="'+self.base+'/">Wersja pełna</a>' if lite else '<a href="'+self.base+'/lite">Wersja lekka dla starych telefonów</a>')+'</p><small>Dane mapy: © OpenStreetMap contributors · ODbL 1.0</small></footer></body></html>'
   if not lite:
    if screen!='map':page=page.replace('</body>','<div class="bottomTools">'+link('home','⌂ Menu')+link('map','◎ Mapa')+link('favorites','★ Ulubione')+link('settings','⚙ Ustawienia')+'</div></body>')
    page=page.replace('<body data-base=', '<body class="screen-'+screen+'" data-base=')
    if screen!='home':
     page=page.replace('<header>', '<header><a class="backHome" href="'+E(home)+'">‹</a>')
    page=page.replace('</body>','<script src="'+self.base+'/assets/ui.js"></script></body>')
   if lite:
    for tag in ('header','nav','main','footer','article'):
     page=page.replace('<'+tag+'>','<div class="legacy-'+tag+'">').replace('</'+tag+'>','</div>')
    page=page.replace('<article class="journey">','<div class="journey">')
    page=page.replace('header{','.legacy-header{').replace('header small{','.legacy-header small{').replace('nav{','.legacy-nav{').replace('nav a{','.legacy-nav a{').replace('main{','.legacy-main{')
   self.response(h,200,page,headers=headers)
  except (ValueError,KeyError,StopIteration) as e:self.response(h,400,'<html><meta charset="utf-8"><h1>myMonis</h1><p>'+E(str(e) or 'Sprawdź dane formularza.')+'</p><a href="'+home+'">Wróć</a></html>')
  return True
 def icon(self,name):
  paths={'stops':'M7 4h10v14H7z M9 7h6 M9 11h6 M9 18v3 M15 18v3','lines':'M4 7h15l-3-3 M20 17H5l3 3','plan':'M5 20V4h14v16z M9 8h6 M9 12h6 M9 16h4','map':'M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2z M9 3v16 M15 5v16','settings':'M12 4v3 M12 17v3 M4 12h3 M17 12h3 M6 6l2 2 M16 16l2 2 M6 18l2-2 M16 8l2-2 M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0','star':'M12 2l3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1z','bus':'M6 3h12v15H6z M8 6h8v5H8z M8 18v3 M16 18v3 M8 14h1 M15 14h1','calendar':'M4 5h16v16H4z M4 10h16 M8 2v6 M16 2v6 M8 14h2 M14 14h2 M8 17h2','about':'M12 10v7 M12 6v1 M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0'}
  return '<svg viewBox="0 0 24 24" width="28" height="28" aria-hidden="true"><path d="'+paths.get(name,paths['stops'])+'" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
 def vehicle_screen(self,number,home):
  # 2026-12-09: wyszukiwanie po numerze taborowym (w myBus 2.0 tego nie ma). Tylko dane ze źródeł, bez zgadywania.
  try:from . import fleet
  except ImportError:import fleet
  body='<form class="searchStrip" method="get"><input type="hidden" name="screen" value="vehicle"><input name="nr" inputmode="numeric" aria-label="Numer taborowy" placeholder="Wpisz numer taborowy, np. 052…" value="'+E(number)+'"><button>Szukaj</button></form>'
  if not number.strip():
   active=fleet.active_numbers()
   body+='<h2 class="sectionTitle">'+self.icon('bus')+' Teraz na serwerze MKS</h2>'
   body+=('<div class="routeChips">'+''.join('<a href="'+E(home+'?'+urlencode({'screen':'vehicle','nr':n.zfill(3)}))+'">'+E(n.zfill(3))+'</a>' for n in active)+'</div>') if active else '<p>Serwer MKS nie zwrócił teraz żadnych pojazdów.</p>'
   return body
  try:srg=self.vehicle_provider() if self.vehicle_provider else json.load(urllib.request.urlopen(self.feed,timeout=3))['vehicles']
  except Exception:srg=[]
  r=fleet.lookup(number,srg);label=r['number'].zfill(3) if r['number'].isdigit() else r['number']
  body+='<h2 class="sectionTitle">'+self.icon('bus')+' Pojazd '+E(label)+'</h2>'
  def osm(lat,lon):return '<a href="https://www.openstreetmap.org/?mlat='+E(lat)+'&mlon='+E(lon)+'#map=17/'+E(lat)+'/'+E(lon)+'">Pokaż położenie na mapie</a>'
  for v in r['mks']:
   body+='<div class="stopCard"><p><b>MKS Dębica · na żywo</b></p>'
   if v.get('nr'):body+='<p>Linia <b>'+E(v['nr'])+'</b> → '+E(v.get('op',''))+'</p>'
   else:body+='<p>Bez kursu</p>'
   if v.get('p'):body+='<p>Godzina kursu wg MKS: '+E(v['p'])+'</p>'
   if v.get('o','').lstrip('-').isdigit() and v.get('nr'):s=int(v['o']);body+='<p>Odchyłka wg MKS: '+('-' if s<0 else '+')+str(abs(s)//60)+' min '+str(abs(s)%60)+' s</p>'
   if v.get('nnr') or v.get('nop'):body+='<p>Następny kurs: '+E(((v.get('nnr') or '')+' → '+(v.get('nop') or '')).strip(' →'))+'</p>'
   if v.get('kwi'):body+='<p>Kod zadania MKS: '+E(v['kwi'])+'</p>'
   if v.get('y') and v.get('x'):body+='<p>'+osm(v['y'],v['x'])+'</p>'
   body+='</div>'
  for v in r['srg']:
   p=v.get('payload') or {}
   body+='<div class="stopCard"><p><b>Sterownik SRG · '+('online' if v.get('online') else 'offline')+'</b></p><p>Kierunek: '+E(p.get('direction') or '—')+'</p><p>Następny przystanek: '+E(p.get('nextStop') or '—')+'</p>'
   if p.get('lat') and p.get('lon'):body+='<p>'+osm(p['lat'],p['lon'])+'</p>'
   body+='</div>'
  if not r['mks'] and not r['srg']:body+='<p>'+('Brak połączenia z serwerem MKS, nie wiadomo, czy pojazd jeździ.' if r['mksError'] else 'Pojazdu o tym numerze nie ma teraz na trasie (ani w MKS, ani wśród sterowników SRG).')+'</p>'
  if r['profiles']:
   body+='<h2>Profil pojazdu (spis floty MKS)</h2>'
   for row in r['profiles']:
    years=row['od']+'–'+('dziś' if row['do'] in ('-','') else row['do'])
    body+='<div class="stopCard"><p><b>'+E(row['model'])+'</b></p><p>Nadwozie: '+E(row['nadwozie'])+'</p><p>W MKS: '+E(years)+' · '+E(row['status'])+'</p><p>Numery w grupie: '+E(row['numer'])+'</p>'+('<p>'+E(row['uwagi'])+'</p>' if row.get('uwagi') else '')+'</div>'
   body+='<p class="notice">Profil ze spisu floty MKS Dębica zebranego z phototrans (05.12.2026). Grupy numerów to zakresy z tego spisu.</p>'
  else:body+='<p>Tego numeru nie ma w spisie floty MKS.</p>'
  return body
 def live_list(self,trip=None,simulations=True):
  try:
   with urllib.request.urlopen(self.feed,timeout=3) as f:rows=json.load(f)['vehicles']
   result=[v for v in self.network.vehicles(rows,trip) if simulations or not v['simulation']]
   return ''.join('<div class="row"><b>'+E('Symulacja' if v['simulation'] else 'Autobus '+v['number'])+'</b><p>'+E(v['direction'])+'</p><p>Następny: '+E(v.get('nextStop') or '-')+'</p></div>' for v in result) or '<p>Brak świeżych pozycji autobusów.</p>'
  except Exception:return '<p>Serwer pojazdów jest teraz niedostępny.</p>'
 def datetime_fields(self,day,clock,lite):
  if lite:return '<label>Data i godzina<input name="date" value="'+day.isoformat()+'" aria-label="Data"><input name="time" value="'+clock+'" aria-label="Godzina"></label>'
  return '<input type="hidden" name="date" value="'+day.isoformat()+'"><input type="hidden" name="time" value="'+clock+'"><button type="button" id="pickDateTime" class="dateTimeField">'+day.strftime('%d-%m-%Y')+' '+clock+'</button>'

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--host',default='127.0.0.1');p.add_argument('--port',type=int,default=8795);args=p.parse_args();app=PassengerApp()
 class Handler(BaseHTTPRequestHandler):
  def do_GET(self):app.handle(self)
 ThreadingHTTPServer((args.host,args.port),Handler).serve_forever()
