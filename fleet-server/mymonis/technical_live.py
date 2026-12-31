"""MKS technical trips: combine two public vehicle snapshots, never infer departure times."""
from pathlib import Path
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
import json,sqlite3,sys,time,urllib.request,urllib.error,xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
ROOT=Path(__file__).resolve().parent
DATA=ROOT.parent/'dane/data-updates'
FILE=DATA/'mks-technical.json'

def collect(folder=DATA):
 from combined_compat import MKS
 from auto_updates import atomic_json
 path=folder/FILE.name
 records=json.loads(path.read_bytes()) if path.exists() else []
 with urllib.request.urlopen('http://rj.mks.debica.pl/Routes/CNR_GetVehicles?r=',timeout=10) as f:
  now=parsedate_to_datetime(f.headers['Date']).astimezone(ZoneInfo('Europe/Warsaw'))
  rows=[json.loads(e.text) for e in ET.fromstring(f.read(1000000)).findall('p')]
 candidates=[v for v in rows if len(v)>26 and '_' in (v[2],v[19])]
 if not candidates:return
 vehicles={e.get('nb'):e for e in ET.fromstring(MKS.get('GetVehicles',{}))}
 db=ROOT/'references/mks-current.sqlite'
 active=folder/'active.json'
 if active.exists():db=folder/'generations'/json.loads(active.read_bytes())['generation']/'references/mks-current.sqlite'
 c=sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)
 stops=dict(c.execute('select id,nazwa from przystanki'))
 c.close()
 for v in candidates:
  x=vehicles.get(str(v[1]))
  if x is None:continue
  for current in (True,False):
   prefix='' if current else 'n'
   line,var,clock=(v[2],v[3],v[16]) if current else (v[19],v[20],v[18])
   trip=x.get('ik' if current else 'nk','')
   if line!='_' or x.get(prefix+'nr','').strip()!='_' or x.get(prefix+'wt')!=var or not trip.isdigit() or int(trip)<=0:continue
   if current and str(v[5])!=trip:continue
   try:at=datetime.strptime(clock,'%H:%M').time()
   except (ValueError,TypeError):continue
   date=now.date()
   if not current and now.hour>=20 and at.hour<4:date+=timedelta(days=1)
   if current and now.hour<4 and at.hour>=20:date-=timedelta(days=1)
   day=date.isoformat()
   if any(r['day']==day and r['trip']==trip and r['at']==clock for r in records):continue
   time.sleep(2)
   route=ET.fromstring(MKS.get('GetRouteVariantWithTransitPoints',dict(nIdKursu=trip,cRoute='',cRouteVariant='',nIdPodm='-1')))
   if route.get('r','').strip()!='_' or route.get('t')!=var:continue
   ids=[]
   for segment in route.findall('T'):
    for key in ('i1','i2'):
     i=int(segment.get(key))
     if not ids or ids[-1]!=i:ids.append(i)
   if len(ids)<2 or any(i not in stops for i in ids):continue
   record=dict(day=day,at=clock,trip=trip,variant=var,stops=ids,origin=stops[ids[0]],destination=stops[ids[-1]])
   records.append(record)
   atomic_json(path,records)
   print(record)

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
  row=ET.Element('D',dict(i=r['trip'],di='0_0',n='0',t=str(t),r='_',dd=r['variant'],d=r['destination'],p='A',kn='',vr=str(left),m='3',v=r['at'],vn='Przejazd techniczny MKS',iks=stamp,ip=str(sid)))
  root.insert(next((i for i,x in enumerate(root) if x.tag=='D' and x.get('t','').isdigit() and int(x.get('t'))>t),len(root)),row)
 return ET.tostring(root,encoding='utf-8')

if __name__=='__main__':
 try:collect()
 except urllib.error.HTTPError as e:
  if e.code==429:sys.exit(29)
  raise
