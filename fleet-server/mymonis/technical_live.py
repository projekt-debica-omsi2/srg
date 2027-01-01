"""MKS technical trips: combine two public vehicle snapshots, never infer departure times."""
from pathlib import Path
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
import json,sqlite3,sys,time,urllib.request,urllib.error,xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
ROOT=Path(__file__).resolve().parent
DATA=ROOT.parent/'dane/data-updates'
FILE=DATA/'mks-technical.json'

def technical_run(line,destination):
 import html,unicodedata
 title=html.unescape(str(destination or '')).upper().replace('Ł','L').replace(chr(92),' ')
 title=' '.join(''.join(c for c in unicodedata.normalize('NFD',title) if not unicodedata.combining(c)).split())
 kinds=('DOJAZD NA PETLE','DOJAZD DO PETLI','ZJAZD DO ZAJEZDNI','WYJAZD Z ZAJEZDNI','ZJAZD NA ZAJEZDNIE','PRZEJAZD TECHNICZNY','KURS TECHNICZNY','PRZEJAZD SLUZBOWY')
 return str(line).strip()=='_' or any(title==k or title.startswith(k+' ') for k in kinds)

def normalize_vehicle(v):
 # A scheduled next run cannot replace an active passenger service.
 waiting=v.get('ik','0').strip() in ('','0','-1')
 pending=waiting and (not v.get('nr','').strip() or v.get('op','').startswith('Następny kurs:')) and not technical_run('',v.get('op'))
 if pending and technical_run(v.get('nnr'),v.get('nop')):
  v.set('wt',v.get('nwt',''))
  v.set('kr',v.get('nkr',''))
  v.set('op',v.get('nop',''))
 elif not technical_run(v.get('nr'),v.get('op')):
  return False
 v.set('nr','_')
 v.set('op',label(v.get('op','')))
 return True

def match_variants(app,v):
 if not (v.get('nr')=='_' or technical_run(v.get('nnr'),v.get('nop'))):return False
 path=Path(getattr(app,'regional_source_root',ROOT)).parent/'dane/data-updates'/FILE.name
 try:
  stamp=path.stat().st_mtime_ns
  cache=getattr(app,'_technicalVariants',None)
  if cache is None or cache[0]!=stamp:
   cache=(stamp,{r['trip']:r for r in json.loads(path.read_bytes())})
   app._technicalVariants=cache
 except (OSError,ValueError,KeyError):return False
 changed=False
 for field,trip in [('wt',v.get('ik')),('nwt',v.get('nk'))]:
  if field=='wt':
   if v.get('nr')!='_':continue
   if trip in (None,'','0','-1') and technical_run(v.get('nnr'),v.get('nop')):trip=v.get('nk')
  elif not technical_run(v.get('nnr'),v.get('nop')):continue
  row=cache[1].get(trip)
  if row and v.get(field,'').strip() in ('',row['variant']):
   v.set(field,'MKS-'+trip)
   changed=True
 return changed

def label(value):
 import html
 title=' '.join(html.unescape(str(value)).upper().replace(chr(92),' ').split())
 return title if technical_run('',title) else 'PRZEJAZD TECHNICZNY'

def description(row):
 # Original MKS announcements captured before the collector retained the text.
 return row.get('label') or {('2026-12-31','866'):'DOJAZD NA PĘTLĘ',('2026-12-31','865'):'ZJAZD DO ZAJEZDNI',('2026-12-31','431'):'PRZEJAZD TECHNICZNY'}.get((row['day'],row['trip']),'PRZEJAZD TECHNICZNY')

def kind(start,end):
 if end.upper().startswith('ZAJEZDNIA MKS'):return 'Zjazd do zajezdni'
 if start.upper().startswith('ZAJEZDNIA MKS'):return 'Dojazd na pętlę'
 return 'Przejazd techniczny'

def collect(folder=DATA):
 from combined_compat import MKS
 from auto_updates import atomic_json
 path=folder/FILE.name
 records=json.loads(path.read_bytes()) if path.exists() else []
 pending=folder/'mks-technical-pending.json'
 queue=json.loads(pending.read_bytes()) if pending.exists() else []
 seen={(r['day'],r['trip'],r['at']) for r in records}
 queue=[r for r in queue if (r['day'],r['trip'],r['at']) not in seen]
 failed=limited=False
 try:
  with urllib.request.urlopen('http://rj.mks.debica.pl/Routes/CNR_GetVehicles?r=',timeout=10) as f:
   now=parsedate_to_datetime(f.headers['Date']).astimezone(ZoneInfo('Europe/Warsaw'))
   rows=[]
   for e in ET.fromstring(f.read(1000000)).findall('p'):
    try:v=json.loads(e.text)
    except (ValueError,TypeError):continue
    if isinstance(v,list) and len(v)>26 and (technical_run(v[2],v[25]) or technical_run(v[19],v[26])):rows.append(v)
  vehicles={}
  limited=False
  if any(technical_run(v[19],v[26]) for v in rows):
   try:vehicles={e.get('nb'):e for e in ET.fromstring(MKS.get('GetVehicles',{}))}
   except (OSError,ValueError,ET.ParseError) as err:
    failed=True
    limited=getattr(err,'code',0)==429
  for v in rows:
   x=vehicles.get(str(v[1]))
   for current in (True,False):
    line,var,clock=(v[2],v[3],v[16]) if current else (v[19],v[20],v[18])
    if not technical_run(line,v[25 if current else 26]) or not var:continue
    if current:trip=str(v[5])
    elif x is not None and technical_run(x.get('nnr'),x.get('nop')) and x.get('nwt')==var:trip=x.get('nk','')
    else:continue
    if not trip.isdigit() or int(trip)<=0:continue
    try:at=datetime.strptime(clock,'%H:%M').time()
    except (ValueError,TypeError):continue
    date=now.date()
    if not current and now.hour>=20 and at.hour<4:date+=timedelta(days=1)
    if current and now.hour<4 and at.hour>=20:date-=timedelta(days=1)
    key=(date.isoformat(),trip,clock)
    if key in seen or any((r['day'],r['trip'],r['at'])==key for r in queue):continue
    queue.append(dict(day=key[0],trip=trip,at=clock,variant=var,line=str(line).strip(),label=label(v[25 if current else 26])))
 except urllib.error.HTTPError as e:
  if e.code==429:raise
  failed=True
 except (OSError,ValueError,ET.ParseError):failed=True
 # Persist the complete batch before requesting any individual route.
 atomic_json(pending,queue)
 if limited:raise RuntimeError('MKS rate limited')
 db=ROOT/'references/mks-current.sqlite'
 active=folder/'active.json'
 if active.exists():db=folder/'generations'/json.loads(active.read_bytes())['generation']/'references/mks-current.sqlite'
 c=sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)
 stops=dict(c.execute('select id,nazwa from przystanki'))
 c.close()
 for item in queue[:]:
  if item.get('retry',0)>time.time():continue
  item['retry']=time.time()+900
  atomic_json(pending,queue)
  day,trip,clock,var=(item[k] for k in ('day','trip','at','variant'))
  try:
   time.sleep(2)
   route=ET.fromstring(MKS.get('GetRouteVariantWithTransitPoints',dict(nIdKursu=trip,cRoute='',cRouteVariant='',nIdPodm='-1')))
   if route.get('r','').strip() not in ('_',item.get('line','_')) or route.get('t')!=var:continue
   ids=[]
   for segment in route.findall('T'):
    for key in ('i1','i2'):
     i=int(segment.get(key))
     if not ids or ids[-1]!=i:ids.append(i)
   if len(ids)<2 or any(i not in stops for i in ids):continue
   cache=folder/'technical-paths'
   cache.mkdir(exist_ok=True)
   (cache/(day+'-'+trip+'.xml')).write_bytes(ET.tostring(route,encoding='utf-8'))
   record=dict(label=item.get('label','PRZEJAZD TECHNICZNY'),day=day,at=clock,trip=trip,variant=var,stops=ids,origin=stops[ids[0]],destination=stops[ids[-1]])
   records.append(record)
   atomic_json(path,records)
   queue.remove(item)
   atomic_json(pending,queue)
  except urllib.error.HTTPError as e:
   if e.code==429:raise
  except (OSError,ValueError,TypeError,ET.ParseError):continue
 atomic_json(folder/'mks-technical-status.json',dict(checked=time.time(),pending=len(queue),confirmed=len(records),snapshot_ok=not failed))
 if failed:raise RuntimeError('MKS snapshot unavailable')

def departures(app,sid,body):
 path=Path(getattr(app,'regional_source_root',ROOT)).parent/'dane/data-updates'/FILE.name
 try:
  stamp=path.stat().st_mtime_ns
  if getattr(app,'_techstamp',None)!=stamp:
   index={}
   for r in json.loads(path.read_bytes()):index.setdefault(r['stops'][0],[]).append(r)
   app._techindex=index
   app._techstamp=stamp
 except (OSError,ValueError):return body
 rows=app._techindex.get(sid)
 if not rows:return body
 root=ET.fromstring(body)
 now=app.now()
 for r in rows:
  d=datetime.fromisoformat(r['day'])
  days=(d.date()-now.date()).days
  if days not in (0,1):continue
  h,m=map(int,r['at'].split(':'))
  t=days*86400+h*3600+m*60
  left=t-now.hour*3600-now.minute*60-now.second
  if left<0:continue
  stamp=d.strftime('%Y%m%d')
  if any(x.get('iks')==stamp and (x.get('i')==r['trip'] or (x.get('r','').strip()=='_' and x.get('t') in (str(t),str(t%86400)))) for x in root.findall('D')):continue
  row=ET.Element('D',dict(i=r['trip'],di='0_0',n='0',t=str(t),r='_',dd='MKS-'+r['trip'],d=description(r),p='A',kn='',vr=str(left),m='3',v=r['at'],vn='',iks=stamp,ip=str(sid)))
  root.insert(next((i for i,x in enumerate(root) if x.tag=='D' and x.get('t','').isdigit() and int(x.get('t'))>t),len(root)),row)
 return ET.tostring(root,encoding='utf-8')

if __name__=='__main__':
 try:collect()
 except urllib.error.HTTPError as e:
  if e.code==429:sys.exit(29)
  raise
def daily_text(app):
 from contextlib import closing
 today=app.now().date()
 source=Path(getattr(app,'regional_source_root',ROOT)).parent/'dane/data-updates'
 path=source/FILE.name
 records=json.loads(path.read_bytes()) if path.exists() else []
 result={}
 for r in records:
  result.setdefault(r['day'],set()).add((r['at'],r['origin'],r['destination']))
 status=source/'mks-technical-status.json'
 text=['Odjazdy techniczne · lista częściowa']
 if status.exists():
  meta=json.loads(status.read_bytes())
  checked=datetime.fromtimestamp(meta['checked'],ZoneInfo('Europe/Warsaw'))
  text.append(('Odczyt MKS ' if meta['snapshot_ok'] else 'Błąd odczytu MKS ')+checked.strftime('%d.%m %H:%M'))
 days=[today,today+timedelta(days=1)]
 db=app.root/'data/mybus-combined.sqlite'
 if db.exists():
  with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)) as c:
   names=dict(c.execute("select id,nazwa from przystanki where id<10000000"))
   marks=dict(c.execute("select ozn_uwagi,tresc_uwag from uwagi where trim(numer_lini)='_'"))
   for day in days:
    for sid,raw,route in c.execute("""select o.bus_stop_id,o.odjazdy,k.trasa from odjazdy o
      join kierunki k on o.id_krn=k.id_krn and o.numer_lini=k.numer
      join kalendarz d on o.typ_dnia=d.td_rj
      where o.numer_lini='_    ' and d.dt_kal=?""",(day.isoformat()+' 00:00:00',)):
     parts=raw.split(',')
     end=route.rstrip(',').split(',')[-1]
     if not end.isdigit() or int(end) not in names or sid not in names:continue
     for at,mark in zip(parts[::2],parts[1::2]):
      if not at.isdigit():continue
      if mark:
       weekday=('PONIEDZIAŁKI','WTOREK','ŚRODY','CZWARTKI','PIĄTE','SOBOT','NIEDZIEL')[day.weekday()]
       note=marks.get(mark,'').upper()
       if not note.startswith('KURSUJE ') or weekday not in note:continue
      clock='%02d:%02d'%(int(at)//3600,int(at)//60%60)
      result.setdefault(day.isoformat(),set()).add((clock,names[sid],names[int(end)]))
 for day in days+[today-timedelta(days=i) for i in range(1,8)]:
  entries=result.get(day.isoformat(),set())
  if not entries and day!=today:continue
  text.append('\n'+day.strftime('%d.%m.%Y'))
  if not entries:text.append('Brak potwierdzonych odjazdów.')
  for at,start,end in sorted(entries):
   text.append('_   '+at+'   '+kind(start,end)+'\n'+start+' → '+end+'\n')
 return '\n'.join(text)
def technical_response(app,handler):
 from urllib.parse import urlparse,parse_qs
 from contextlib import closing
 url=urlparse(handler.path)
 catalog=url.path=='/mymonis/technical-routes.json'
 if not catalog and not url.path.endswith('/SchedulesService.svc/GetRouteVariantWithTransitPoints'):return False
 args=parse_qs(url.query)
 line=args.get('cRoute',[''])[0].strip()
 variant=args.get('cRouteVariant',[''])[0].strip()
 trip=args.get('nIdKursu',[''])[0]
 # A tap on an online departure sends just nIdKursu, with both route fields empty.
 if not line and not variant and any('/'+p+'/' in url.path for p in ('combined','regional','wszystko')):
  variant={'790001':'N1-1','790021':'N1-2','790024':'N1-3'}.get(trip,'')
 if variant.startswith('N1-'):trip=''
 if not catalog and line!='_' and not variant.startswith(('MKS-','N1-')) and not (not line and not variant and trip.isdigit() and 0<int(trip)<10000000):return False
 directory=Path(getattr(app,'regional_source_root',ROOT)).parent/'dane/data-updates'
 path=directory/FILE.name
 rows=json.loads(path.read_bytes()) if path.exists() else []
 if catalog:
  result={r['trip']:dict(trip=r['trip'],stops=r['stops'],label=description(r)) for r in rows}
  app.response(handler,200,json.dumps(list(result.values())),'application/json; charset=utf-8')
  return True
 if variant.startswith('MKS-'):trip=variant[4:]
 if trip.isdigit() and int(trip)>0:
  for row in reversed(rows):
   if row['trip']!=trip:continue
   if not line and not variant:
    if '/rzeszow/' in url.path or '/compat/' in url.path or row['day']!=app.now().date().isoformat():continue
    variant='MKS-'+trip
   f=directory/'technical-paths'/(row['day']+'-'+trip+'.xml')
   if not f.exists():return False
   tree=ET.fromstring(f.read_bytes())
   tree.set('op',description(row))
   if variant:tree.set('t',variant)
   app.response(handler,200,ET.tostring(tree,encoding='utf-8'),'application/xml; charset=utf-8')
   return True
  return False
 if not variant:return False
 db=app.root/'data/mybus-combined.sqlite'
 with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)) as c:
  route=c.execute("SELECT trasa,opis_tabl FROM kierunki WHERE numer='_    ' AND war_trasy=?",(variant,)).fetchone()
  if not route:return False
  ids=[int(x) for x in route[0].split(',') if x.isdigit()]
  points=[c.execute('SELECT lon,lat FROM przystanki WHERE id=?',(i,)).fetchone() for i in ids]
 if len(ids)<2 or not all(points):return False
 tree=ET.Element('R',r='_    ',t=variant,op=route[1])
 road=None
 if variant.startswith('N1-') and len(ids)==2:
  road=json.loads((ROOT/'n1-roads.json').read_bytes()).get(variant)
  if road:
   tree.set('geometrySource','OSRM / OpenStreetMap (estimated)')
   road=[points[0],*road,points[1]]
 for i,(a,b) in enumerate(zip(ids,ids[1:])):
  seg=ET.SubElement(tree,'T',i1=str(a),i2=str(b))
  for j,(lon,lat) in enumerate(road or points[i:i+2],1):ET.SubElement(seg,'Pkt',l=str(j),x=str(lon),y=str(lat))
 ET.SubElement(tree,'T',i1=str(ids[-1]),i2=str(ids[-1]))
 app.response(handler,200,ET.tostring(tree,encoding='utf-8'),'application/xml; charset=utf-8')
 return True
