# Import signed passenger duties and published controller assets, without executing APK code.
import base64,hashlib,json,math,os,shutil,sqlite3,subprocess,sys,threading,time,uuid,zipfile,gzip
from pathlib import Path
if __package__:
 from .auto_updates import atomic_json,validate
 from .node_snapshot import publish
 from .build_regional import finish
else:
 from auto_updates import atomic_json,validate
 from node_snapshot import publish
 from build_regional import finish

PUBLIC='MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAzTu+wc3FknDWRdV5YJJVjy9n8Uo/iFAZkZs3j6+gQRoOFXVZQNZRXUOcPBXhYkS9sN2Vkodf6XxV5eU4HR9EUYw7OyaRQtCrwy/rhEqyyQWfRHRI9MSIkU/zgQ7kO+5JpSx8NXuH+p6CLTruLJeUP07IpKt8b84SYL8A2qF/9DI4UFzQshIVKeyiHwJZZiKU73dNVgXd3sDLN8cWqVSkN5uzT8QGH53mwSwM+acUE4KU7ubIqp/I6ZlkKTJ5SlK8Sd76BWr2KtJcAjtgsgkSxTkxOyTFjO4nYPSwfMFuFQxs5zRzvSNKbfJ+YkSFY8vcfSkfefsg8qBGbQMMbQS2IQIDAQAB'
KNOWN={'S-24','S-25','S-27','B','S-5','S-6','S-9','S-66','S-66!','WIELOPOLE-1','WIELOPOLE-2'}
def dump(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def read(p):return json.loads(p.read_bytes())

def inputs(root):
 downloads=root.parent/'downloads'
 item=next(a for a in read(downloads/'srg-controller-updates.js')['apps'] if a['file'].startswith('SRGMobile-TestGPS-'))
 apk=downloads/Path(item['file']).name
 return apk,item['sha256'].lower(),downloads/'srg-rj.js'

def signed_events(path):
 from cryptography.hazmat.primitives import hashes,serialization
 from cryptography.hazmat.primitives.asymmetric import padding
 obj=read(path)
 data=base64.b64decode(obj['payload'])
 serialization.load_der_public_key(base64.b64decode(PUBLIC)).verify(base64.b64decode(obj['signature']),data,padding.PKCS1v15(),hashes.SHA256())
 return json.loads(data)

def records(apk,sha,feed):
 if hashlib.sha256(apk.read_bytes()).hexdigest()!=sha:raise ValueError('APK checksum')
 with zipfile.ZipFile(apk) as z:html=z.read('assets/index.html').decode()
 duties=json.JSONDecoder().raw_decode(html.split('const MANUAL_DUTIES=',1)[1])[0]
 for d in duties:
  for t in d['trips']:
   if t.get('technical'):continue
   op=t.get('operator') or d.get('operator')
   if (str(op).upper().startswith('MONIS') if op else d['id'] in KNOWN or d['id'].startswith('S-')):
    yield d['id'],t
 for e in signed_events(feed):
  t=e.get('trip')
  if t and t.get('operator')=='MONIS' and not t.get('technical'):yield e['id'],t

def lines(rows):
 return {(code,t['tripNo']):str(t.get('routeLine') or '').strip().upper().removeprefix('L').strip() if not t.get('noLine') else '' for code,t in rows}

def prepare(base,rows):
 data=read(base/'data/schedules.json')
 old=data['trips']
 by_alias={(a['duty'],a['tripNo']):t for t in old for a in t.get('aliases',[])}
 stops={}
 for t in old:
  for s in t['route']:stops.setdefault(s['id'],s)
 for c in read(base/'data/monis-dokumentacja.json')['courses']:
  for s in c['route']:stops.setdefault(s['id'],s)
 def identity(s):
  if s['id'] in stops and s['id']<80000000:return s['id']
  for i,q in stops.items():
   if ' '.join(s['name'].upper().split())!=' '.join(q['name'].upper().split()):continue
   if all(isinstance(z.get(k),(float,int)) for z in (s,q) for k in ('lat','lon')):
    if math.hypot((s['lat']-q['lat'])*111320,(s['lon']-q['lon'])*71600)<25:return i
  i=s['id']
  if i>=80000000:
   i=720000
   while i in stops:i+=1
  stops[i]=s
  return i
 additions=[]
 for code,t in rows:
  alias=dict(duty=code,label=code,tripNo=t['tripNo'])
  if (code,t['tripNo']) in by_alias:continue
  if t.get('technical') or t.get('startTime') in (None,'--:--'):continue
  route=t.get('routeStops')
  if not route:
   ref=read(Path(__file__).with_name('monis_routes.json'))
   pts={s['id']:s for s in ref['stops']}
   route=[pts[i] for i in ref['variants'][t['variantIndex']]['stopIds']]
  times=t.get('localStopTimes') or [None]*len(route)
  if len(route)<2 or len(times)!=len(route):raise ValueError('Invalid route '+code)
  seq=[]
  for s,v in zip(route,times):
   at=v or (t.get('stopTimes') or {}).get(str(s['id']))
   seq.append(dict(id=identity(s),name=s['name'],lat=s.get('lat'),lon=s.get('lon'),time=at))
  seq[0]['time']=t['startTime']
  seq[-1]['time']=t['endTime']
  service=t.get('serviceCode','')
  key=[service,[(s['id'],s['time']) for s in seq]]
  same=next((x for x in old+additions if x.get('operator','MONIS').startswith('MONIS') and x.get('serviceCode','')==service and [(s['id'],s['time']) for s in x['route']]==key[1]),None)
  if same:
   by_alias[code,t['tripNo']]=same
   same['aliases'].append(alias)
   continue
  new=dict(id='srg-'+hashlib.sha256(dump(key).encode()).hexdigest()[:20],duty=code,tripNo=t['tripNo'],aliases=[alias],departure=t['startTime'],arrival=t['endTime'],direction=seq[-1]['name'],route=seq,serviceCode=service,operator='MONIS',lineNumber='MONIS',source='SRGMobile '+code)
  if service=='CODZIENNIE':new['serviceDays']=list(range(7))
  by_alias[code,t["tripNo"]]=new
  additions.append(new)
 data['trips']=old+additions
 return data

def replace_prefix(src,dst,old,updated):
 with src.open('rb') as f,dst.open('wb') as out:
  head=f.read(len(dump(old).encode())*2+1048576)
  start=head.index(b'[',head.index(b'"trips"'))+1
  body=head[start:].decode(errors='ignore')
  decoder=json.JSONDecoder()
  i=0
  for n,t in enumerate(old):
   while body[i].isspace():i+=1
   if n:
    if body[i]!=',':raise ValueError('Missing base trip')
    i+=1
    while body[i].isspace():i+=1
   obj,i=decoder.raw_decode(body,i)
   if obj!=t:raise ValueError('Different base schedules')
  out.write(head[:start]+dump(updated)[1:-1].encode()+head[start+len(body[:i].encode()):])
  shutil.copyfileobj(f,out)

def rebuild(u,base,old,updated):
 root=u.source
 if shutil.disk_usage(root).free<6*1024**3:raise OSError('Minimum 6 GiB free required')
 stamp='-duties-'+uuid.uuid4().hex[:12]
 plan=[]
 for name in ('monis','regional','wszystko'):
  ptr=u.storage/'active.json' if name=='monis' else root/(name+'-active.json')
  if not ptr.exists():continue
  prev=read(ptr)
  src=base if name=='monis' else root/prev['directory']
  out=src.parent/(name+stamp)
  (out/'data').mkdir(parents=True)
  plan.append((ptr,prev,out))
  for f in root.glob('*.py'):shutil.copy2(f,out/f.name)
  shutil.copytree(src/'references',out/'references')
  for f in (src/'data').glob('*.json'):
   if f.name not in ('schedules.json','mybus-combined-info.json'):shutil.copy2(f,out/'data'/f.name)
  replace_prefix(src/'data/schedules.json',out/'data/schedules.json',old,updated)
  if name!='monis':
   finish(out,700000000 if name=='wszystko' else 500000000,name,read(out/'data/sources.json'),len(updated)-len(old))
  else:
   if (root/'www').is_dir():shutil.copytree(root/'www',out/'www')
   for script in ('build_mybus_compat.py','build_combined.py'):
    subprocess.run([sys.executable,'-X','utf8',script],cwd=out,check=True,timeout=3600,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
   db=out/'data/mybus-monis.sqlite'
   with sqlite3.connect(src/'data/mybus-monis.sqlite') as c:version=c.execute('SELECT id_wersja FROM wersje').fetchone()[0]
   with sqlite3.connect(db) as c:c.execute('UPDATE wersje SET id_wersja=?',(version+1,))
   db.with_suffix('.gz').write_bytes(gzip.compress(db.read_bytes(),mtime=0))
  validate(out)
 if any(read(p)!=prev for p,prev,out in plan):raise ValueError('Timetables changed during import')
 new=plan[0][2]
 try:
  for p,prev,out in plan:
   atomic_json(p,dict(generation=new.name,previous=base.name) if out==new else dict(directory=out.name,previous=prev))
  if (root/'passenger-forward.enabled').exists():publish(root,new,root.parent/'dane/passenger-cache')
  if u.publish:u.publish(new)
 except Exception:
  for p,prev,out in plan:atomic_json(p,prev)
  raise

def watch(u):
 status=u.storage/'monis-import.json'
 last=None
 while not u.stop.is_set():
  try:
   apk,sha,feed=inputs(u.source)
   sig=(sha,feed.stat().st_mtime_ns,read(u.storage/'active.json')['generation'])
   if sig!=last:
    rows=list(records(apk,sha,feed))
    u.set_lines(lines(rows))
    with u.lock:
     base=u.current()
     if base==u.source:raise ValueError('Missing active timetable')
     old=read(base/'data/schedules.json')['trips']
     updated=prepare(base,rows)['trips']
     if old!=updated:
      atomic_json(status,dict(status='building',added=len(updated)-len(old)))
      rebuild(u,base,old,updated)
     u.set_lines(lines(rows))
     last=(sha,sig[1],read(u.storage/'active.json')['generation'])
     atomic_json(status,dict(status='ok',generation=last[2],trips=len(updated),checked=time.time()))
  except Exception as exc:
   atomic_json(status,dict(status='error',error=str(exc)[:300],checked=time.time()))
   u.stop.wait(840)
  u.stop.wait(60)
