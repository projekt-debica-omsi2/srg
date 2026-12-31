"""Server-owned refresh worker. Publishes complete validated generations, never fleet SQL."""
from pathlib import Path
from contextlib import closing
from datetime import datetime,timezone
import json,hashlib,threading,urllib.request,urllib.error,shutil,subprocess,sys,sqlite3,gzip,time,logging
LOG=logging.getLogger('srg.data_updates')

def atomic_json(path,value):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);temp=path.with_suffix('.tmp');temp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');temp.replace(path)

def validate(root):
 root=Path(root)
 for name in ('mybus-monis','mybus-combined'):
  path=root/'data'/(name+'.sqlite')
  with closing(sqlite3.connect('file:'+path.as_posix()+'?mode=ro',uri=True)) as db:
   if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('Corrupt '+name)
   if not db.execute('SELECT count(*) FROM przystanki').fetchone()[0]:raise ValueError('Empty '+name)
  with gzip.open(path.with_suffix('.gz'),'rb') as packed,path.open('rb') as raw:
   while True:
    block=raw.read(1024*1024)
    if packed.read(len(block) or 1)!=block:raise ValueError('Compressed database mismatch')
    if not block:break
 json.loads((root/'data/mybus-combined-info.json').read_text(encoding='utf-8'))

class Updates:
 def __init__(self,source,storage,publish=None):
  self.source=Path(source).resolve();self.storage=Path(storage).resolve();self.storage.mkdir(parents=True,exist_ok=True);self.publish=publish;self.stop=threading.Event();self.lock=threading.Lock()
  self.config={'intervalSeconds':21600,'retrySeconds':900,'enabled':True}
  config=self.storage/'config.json'
  if config.exists():self.config.update(json.loads(config.read_text(encoding='utf-8')))
  else:atomic_json(config,self.config)
  try:self.state=json.loads((self.storage/'status.json').read_text(encoding='utf-8'))
  except (OSError,ValueError):self.state={}
 def workspace(self, prefix):
  import tempfile
  archive=Path('H:/SRG-archiwum')
  if archive.is_dir():
   try:
    if shutil.disk_usage(archive).free>10*1024**3:
     return tempfile.TemporaryDirectory(prefix=prefix,dir=archive)
   except OSError:pass
  return tempfile.TemporaryDirectory(prefix=prefix,dir=self.storage)
 def current(self):
  try:
   name=json.loads((self.storage/'active.json').read_text(encoding='utf-8'))['generation'];p=self.storage/'generations'/name
   if p.parent.resolve()!=(self.storage/'generations').resolve():raise ValueError('Invalid generation')
   validate(p);return p
  except (OSError,ValueError,KeyError,sqlite3.Error):return self.source
 def save(self):atomic_json(self.storage/'status.json',self.state)
 def rail(self):
  state=self.state.setdefault('rail',{});headers={'User-Agent':'SRGMobile-timetable-updater/1.0'}
  for key,header in [('etag','If-None-Match'),('modified','If-Modified-Since')]:
   if state.get(key):headers[header]=state[key]
  req=urllib.request.Request('https://mkuran.pl/gtfs/polish_trains.zip',headers=headers)
  try:
   with urllib.request.urlopen(req,timeout=90) as r:
    data=r.read(100000001)
    if len(data)>100000000:raise ValueError('Rail archive exceeds100MB')
    etag=r.headers.get('ETag');modified=r.headers.get('Last-Modified')
  except urllib.error.HTTPError as e:
   if e.code==304:return False
   raise
  digest=hashlib.sha256(data).hexdigest();folder=self.storage/'rail';folder.mkdir(exist_ok=True)
  existing=self.current()/'data/rail.json'
  if existing.exists() and not state.get('sha256'):
   state['sha256']=json.loads(existing.read_text(encoding='utf-8')).get('archiveSha256')
  if digest!=state.get('sha256') or not (folder/'rail.json').exists():
   archive=folder/('polish_trains-'+digest[:16]+'.zip');archive.write_bytes(data)
   try:from .import_rail import build
   except ImportError:from import_rail import build
   result=build(archive,self.source/'references/podkarpackie-prg.geojson')
   if not result.get('trips') or not result.get('shapes') or any(len(t['route'])<2 or not t['serviceDates'] for t in result['trips']):raise ValueError('Invalid rail dataset')
   atomic_json(folder/'rail.json',result)
   state.update(sha256=digest,trips=len(result['trips']),feed=result.get('feed'),artifact=str(folder/'rail.json'),integration='staged; passenger integration pending')
   changed=True
  else:changed=False
  state.update(etag=etag,modified=modified);return changed
 def mks(self):
  # Build in an isolated complete copy; live requests keep their old app instance.
  from xml.etree import ElementTree as ET
  base='http://rj.mks.debica.pl/AndroidService/SchedulesService.svc/'
  def get(method,token,limit):
   req=urllib.request.Request(base+method,headers={'User-Agent':'myBusOnline','Age':str(token+sum(map(ord,'DEBIC')))})
   with urllib.request.urlopen(req,timeout=30) as r:body=r.read(limit+1)
   if len(body)>limit:raise ValueError('MKS response too large')
   return body
  token=int(ET.fromstring(get('PingService',60,10000)).text);compressed=get('GetScheduleFile',token,8000000);digest=hashlib.sha256(compressed).hexdigest();state=self.state.setdefault('mks',{})
  active=self.current();old=active/'references/mks-current.gz'
  if old.exists() and hashlib.sha256(old.read_bytes()).hexdigest()==digest:state['sha256']=digest;return False
  raw=gzip.decompress(compressed)
  if len(raw)>50000000 or not raw.startswith(b'SQLite format 3\0'):raise ValueError('Invalid MKS database')
  generations=self.storage/'generations';generations.mkdir(exist_ok=True);stage=generations/(datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+digest[:12]);stage.mkdir()
  for p in self.source.glob('*.py'):shutil.copy2(p,stage/p.name)
  shutil.copytree(active/'data',stage/'data')
  if (self.source/'www').exists():shutil.copytree(self.source/'www',stage/'www')
  refs=stage/'references';refs.mkdir();(refs/'mks-current.sqlite').write_bytes(raw);(refs/'mks-current.gz').write_bytes(compressed)
  with closing(sqlite3.connect(refs/'mks-current.sqlite')) as db:
   if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('Invalid MKS SQLite')
   version=db.execute('SELECT id_wersja FROM wersje').fetchone()[0]
  try:from .archive_mks import archive_raw
  except ImportError:from archive_mks import archive_raw
  archive_raw(self.storage/'mks-raw',compressed,raw,version,base+'GetScheduleFile')
  for script in ('build_mybus_compat.py','build_combined.py'):
   run=subprocess.run([sys.executable,'-X','utf8',str(stage/script)],cwd=stage,timeout=180,capture_output=True,text=True,encoding='utf-8',errors='replace')
   if run.returncode:raise ValueError(script+': '+run.stderr[-1500:])
  validate(stage)
  # Callback constructs and swaps a new PassengerApp. Existing request objects remain valid.
  if self.publish:self.publish(stage)
  atomic_json(self.storage/'active.json',{'generation':stage.name,'previous':active.name if active!=self.source else None})
  state.update(sha256=digest,version=version,generation=stage.name);return True
 def regional(self):
  state=self.state.setdefault('regional',{});compressed={}
  sources={'MPK':('https://mkuran.pl/gtfs/rzeszow.zip','ztm-rzeszow.zip',2000000),'PKS':('https://www.mpkrzeszow.pl/gtfs-pks/latest.zip','pks-rzeszow.zip',5000000)}
  hashes={'importSchema':'2'}
  for name,(url,filename,base) in sources.items():
   with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'SRGMobile-timetable-updater/1.0'}),timeout=60) as response:data=response.read(50000001)
   if len(data)>50000000:raise ValueError('Bus archive too large')
   compressed[name]=data;hashes[name]=hashlib.sha256(data).hexdigest()
  mks=self.current()/'references/mks-current.sqlite'
  if not mks.exists():mks=self.source/'references/mks-current.sqlite'
  hashes['MKS']=hashlib.sha256(mks.read_bytes()).hexdigest()
  pointer=self.source/'regional-active.json'
  if hashes==state.get('hashes') and pointer.exists():return False
  stamp=datetime.now().strftime('%Y%m%d-%H%M%S')
  with self.workspace('regional-input-') as tmp:
   prep=Path(tmp);(prep/'references').mkdir(parents=True);shutil.copytree(self.source/'data',prep/'data')
   for py in self.source.glob('*.py'):shutil.copy2(py,prep/py.name)
   for name in ('mks-current.sqlite','mks-current.gz'):shutil.copy2(mks.parent/name,prep/'references'/name)
   try:
    from .import_bus_gtfs import import_feed
    from .build_regional import build
   except ImportError:
    from import_bus_gtfs import import_feed
    from build_regional import build
   feeds=[]
   for name,(url,filename,base) in sources.items():
    archive=prep/'references'/filename;archive.write_bytes(compressed[name]);feeds.append(import_feed(archive,name,base))
   if any(not f['trips'] for f in feeds):raise ValueError('Empty regional feed; keeping previous dataset')
   (prep/'data/rzeszow-gtfs.json').write_text(json.dumps({'feeds':feeds},ensure_ascii=False,separators=(',',':')),encoding='utf-8')
   output=self.source/('regional-'+stamp);build(prep,output);validate(output)
  previous=json.loads(pointer.read_text(encoding='utf-8')) if pointer.exists() else None
  atomic_json(pointer,{'directory':output.name,'previous':previous})
  state.update(hashes=hashes,directory=output.name,trips={f['source']:len(f['trips']) for f in feeds},integration='live fourth profile')
  return True
 def wszystko(self):
  try:from .refresh_all import refresh
  except ImportError:from refresh_all import refresh
  return refresh(self)
 def _defer_heavy(self,name):
  # Output and feed caches stay on the profile drive even if H: can stage inputs.
  gib=1024**3
  archive=Path('H:/SRG-archiwum')
  try: separate=archive.is_dir() and shutil.disk_usage(archive).free>10*gib
  except OSError: separate=False
  try: free=min(shutil.disk_usage(d).free for d in (self.storage,self.source))
  except OSError: return 'Cannot check local disk space, keeping the previous generation'
  required={'regional':(2 if separate else 3),'wszystko':(8 if separate else 12)}[name]
  if free<required*gib:
   return 'Low disk space: %.2f GiB available, %d GiB required for %s; keeping the previous generation'%(free/gib,required,name)
  return None
 def once(self):
  if not self.lock.acquire(False):return
  try:
   for name in ('rail','mks','regional','wszystko'):
    state=self.state.setdefault(name,{});state['lastCheck']=datetime.now(timezone.utc).isoformat()
    if name in ('regional','wszystko'):
     # GPS is fetched independently. Do not republish a database on each
     # startup or whenever a publisher merely changes its ZIP timestamps.
     pointer=self.source/(name+'-active.json')
     interval=max(0,int(self.config.get('profileIntervalDays',7)))*86400
     if pointer.is_file() and 0<=time.time()-pointer.stat().st_mtime<interval:
      state.update(changed=False,error=None,nextBuildAfter=pointer.stat().st_mtime+interval)
      state.pop('deferredLowSpace',None)
      self.save()
      continue
     reason=self._defer_heavy(name)
     if reason:
      state.update(changed=False,error=reason,deferredLowSpace=True)
      self.save()
      continue
     state.pop('deferredLowSpace',None)
    try:
     changed=getattr(self,name)();state.update(lastSuccess=datetime.now(timezone.utc).isoformat(),changed=changed,error=None)
    except Exception as e:state['error']=str(e);LOG.exception('Refresh failed: %s',name)
    self.save()
   if (self.source/'passenger-forward.enabled').is_file():
    try:
     if __package__:from .node_snapshot import publish
     else:from node_snapshot import publish
     publish(self.source,self.current(),self.source.parent/'dane/passenger-cache')
    except Exception:LOG.exception('Passenger snapshot update failed')
  finally:self.lock.release()
 def run(self):
  while not self.stop.is_set():
   self.once();failed=any(self.state.get(k,{}).get('error') for k in ('rail','mks','regional','wszystko'));delay=self.config['retrySeconds' if failed else 'intervalSeconds'];self.stop.wait(max(60,int(delay)))
 def rail_browser_watch(self):
  settings=self.config.get('railBrowserCollector') or {}
  while not self.stop.is_set() and settings.get('enabled'):
   healthy=False
   try:
    with urllib.request.urlopen('http://127.0.0.1:'+str(settings['port']),timeout=2) as response:healthy=json.load(response).get('running') is True
   except Exception:pass
   if not healthy:
    script=Path(settings['script']);logs=self.storage/'rail-browser';logs.mkdir(exist_ok=True)
    with (logs/'stdout.log').open('ab') as out,(logs/'stderr.log').open('ab') as err:subprocess.Popen([settings['node'],str(script),settings['config']],cwd=script.parent,stdout=out,stderr=err,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
   self.stop.wait(60)
 def start(self):
  if self.config.get('railBrowserCollector',{}).get('enabled'):threading.Thread(target=self.rail_browser_watch,name='SRG-rail-browser-watch',daemon=True).start()
  if self.config.get('enabled',True):threading.Thread(target=self.run,name='SRG-data-updates',daemon=True).start()
  return self


def attach(server,source,storage):
 """Called by server startup; no separate login, scheduled task or manual script."""
 try:from .server import PassengerApp
 except ImportError:from server import PassengerApp
 def publish(root):
  old=server.passenger
  replacement=PassengerApp(root=root,base=old.base,feed=old.feed,now=old.now)
  replacement.regional_source_root=Path(source).resolve()
  replacement.vehicle_provider=old.vehicle_provider
  replacement.passenger_lines=getattr(old,"passenger_lines",{})
  replacement.controller_provider=getattr(old,'controller_provider',None)
  server.passenger=replacement
 server.passenger.regional_source_root=Path(source).resolve()
 updater=Updates(source,storage,publish)
 current=updater.current()
 if current!=Path(source).resolve():publish(current)
 server.data_updates=updater.start()
 script=updater.source/'MKS-technical.bat'
 if script.is_file() and (updater.source.parent/'downloads/srg-rj.js').is_file():
  def technical():
   import subprocess,sys,os
   while not updater.stop.is_set():
    try:
     result=subprocess.run(['cmd.exe','/d','/c',script.name],cwd=updater.source,env=dict(os.environ,MKS_PYTHON=sys.executable,PYTHONIOENCODING='utf8'),timeout=90,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
     delay=120 if result.returncode==0 else 900
     if result.returncode:LOG.warning('MKS technical collector: %s',result.returncode)
    except Exception:
     LOG.exception('MKS technical collector failed')
     delay=900
    updater.stop.wait(delay)
  threading.Thread(target=technical,name='MKS-technical',daemon=True).start()
 if (updater.source.parent/'downloads/srg-rj.js').is_file():
  if __package__:from .monis_sync import watch
  else:from monis_sync import watch
  updater.set_lines=lambda mapping:setattr(server.passenger,'passenger_lines',mapping)
  threading.Thread(target=watch,args=(updater,),name='MONIS-duties',daemon=True).start()
 return updater
