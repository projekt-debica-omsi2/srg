from mymonis.server import PassengerApp
"""SRG fleet test server. HTTP transport is unencrypted; use only test credentials."""
import argparse,hashlib,hmac,json,secrets,sqlite3,time,threading,gzip
from pathlib import Path
from simulations import merge_scheduled
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from admin_gateway import FleetHttpServer,handle_admin

class Connection(sqlite3.Connection):
 def __exit__(self,*args):
  try:return super().__exit__(*args)
  finally:self.close()

class Fleet:
 def __init__(self,directory):
  self.directory=Path(directory);self.directory.mkdir(parents=True,exist_ok=True);self.db=self.directory/'fleet.sqlite';self.sessions={};self.lock=threading.Lock();self.attempts={}
  with self.connect() as c:
   c.execute('PRAGMA journal_mode=WAL')
   c.execute('CREATE TABLE IF NOT EXISTS update_events(cmd INTEGER, seen REAL, message TEXT)')
   c.execute('CREATE INDEX IF NOT EXISTS update_events_cmd ON update_events(cmd,seen)')
   c.execute('CREATE TABLE IF NOT EXISTS controller_tests(id INTEGER PRIMARY KEY, number TEXT, code INTEGER, name TEXT, sha TEXT)')
   c.execute('CREATE TABLE IF NOT EXISTS controller_versions(device TEXT PRIMARY KEY, package TEXT, versionCode INTEGER, versionName TEXT, seen REAL)')
  with self.connect() as c:c.executescript('CREATE TABLE IF NOT EXISTS vehicles(device TEXT PRIMARY KEY,secret_hash TEXT NOT NULL,number TEXT NOT NULL UNIQUE,display TEXT NOT NULL DEFAULT "",last_seen REAL,sharing INTEGER NOT NULL DEFAULT 0,payload TEXT);CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);')
  with self.connect() as c:
   if 'position_seen' not in {r[1] for r in c.execute('PRAGMA table_info(vehicles)')}:c.execute('ALTER TABLE vehicles ADD COLUMN position_seen REAL')
  with self.connect() as c:
   if 'stop_mode' not in {r[1] for r in c.execute('PRAGMA table_info(vehicles)')}:c.execute('ALTER TABLE vehicles ADD COLUMN stop_mode TEXT')
  with self.connect() as c:
   if not c.execute('SELECT value FROM settings WHERE key="admin_hash"').fetchone():
    password=secrets.token_urlsafe(20);c.execute('INSERT INTO settings VALUES("admin_hash",?)',(self.digest(password),));(self.directory/'LOGOWANIE.txt').write_text('Panel lokalny: http://127.0.0.1:8790\nLogin: admin\nHasło: '+password+'\nNie publikuj tego pliku ani bazy SQL.\n',encoding='utf-8')
  with self.connect() as c:c.executescript('CREATE TABLE IF NOT EXISTS migrations(device TEXT PRIMARY KEY,token_hash TEXT NOT NULL UNIQUE,expires REAL NOT NULL);CREATE TABLE IF NOT EXISTS migrated_devices(device TEXT PRIMARY KEY);CREATE TABLE IF NOT EXISTS migration_receipts(token_hash TEXT PRIMARY KEY,device TEXT NOT NULL,expires REAL NOT NULL);')

 def connect(self):
  c=sqlite3.connect(self.db,timeout=10,factory=Connection);c.row_factory=sqlite3.Row;return c
 @staticmethod
 def digest(s):return hashlib.sha256(s.encode()).hexdigest()
 def auth_device(self,c,d):
  if c.execute('SELECT 1 FROM migrated_devices WHERE device=?',(d.get('device'),)).fetchone():raise PermissionError('Numer przeniesiono na inne urządzenie')
  row=c.execute('SELECT * FROM vehicles WHERE device=?',(d.get('device'),)).fetchone()
  if not row or not hmac.compare_digest(row['secret_hash'],self.digest(str(d.get('secret','')))):raise ValueError('Nieprawidłowy klucz sterownika')
  return row

 def reserve(self,d):
  number=str(d.get('number','')).lstrip('0');device=str(d.get('device',''));secret=str(d.get('secret',''));display=str(d.get('display','')).strip()
  if not number.isascii() or not number.isdigit() or len(number)>64 or not 16<=len(device)<=128 or len(secret)<32 or len(display)>100:raise ValueError('Nieprawidłowy numer, profil lub klucz')
  with self.connect() as c:
   c.execute('BEGIN IMMEDIATE');old=c.execute('SELECT * FROM vehicles WHERE device=?',(device,)).fetchone()
   if old:
    self.auth_device(c,d)
    if old['number']!=number:raise ValueError('Ten sterownik ma już numer '+old['number']+'. Administrator może zwolnić rezerwację.')
   try:c.execute('INSERT INTO vehicles(device,secret_hash,number,display) VALUES(?,?,?,?) ON CONFLICT(device) DO UPDATE SET display=excluded.display',(device,self.digest(secret),number,display))
   except sqlite3.IntegrityError:raise FileExistsError('Numer jest już zarezerwowany, także gdy pojazd jest offline')
   if not old:
    c.execute('DELETE FROM migrations WHERE device=?',(device,))
    c.execute('DELETE FROM migrated_devices WHERE device=?',(device,))
  return {'number':number,'display':display,'reserved':True}

 def migration_create(self,d):
  now=time.time()
  with self.connect() as c:
   c.execute('BEGIN IMMEDIATE');row=self.auth_device(c,d)
   token=secrets.token_urlsafe(32);expires=now+86400
   c.execute('DELETE FROM migrations WHERE expires<=?',(now,))
   c.execute('INSERT OR REPLACE INTO migrations VALUES(?,?,?)',(row['device'],self.digest(token),expires))
  return {'migrationToken':token,'number':row['number'],'expiresAt':int(expires*1000)}

 def migration_claim(self,d):
  device=str(d.get('device',''));secret=str(d.get('secret',''));token=str(d.get('migrationToken',''))
  if not 16<=len(device)<=128 or not 32<=len(secret)<=128 or not 32<=len(token)<=128:raise ValueError('Nieprawidłowy kod migracji')
  with self.connect() as c:
   c.execute('BEGIN IMMEDIATE')
   receipt=c.execute('SELECT * FROM migration_receipts WHERE token_hash=?',(self.digest(token),)).fetchone()
   if receipt and receipt['device']==device and receipt['expires']>time.time():
    row=self.auth_device(c,d)
    return {'number':row['number'],'display':row['display'],'migrated':True}
   migration=c.execute('SELECT * FROM migrations WHERE token_hash=?',(self.digest(token),)).fetchone()
   if not migration or migration['expires']<=time.time():raise ValueError('Kod wygasł lub został już wykorzystany')
   if migration['device']==device:raise ValueError('Zeskanuj kod na nowym urządzeniu')
   if c.execute('SELECT 1 FROM vehicles WHERE device=?',(device,)).fetchone():raise ValueError('Nowy telefon ma już zarezerwowany numer')
   row=c.execute('SELECT * FROM vehicles WHERE device=?',(migration['device'],)).fetchone()
   if not row:raise ValueError('Numer nie jest już dostępny')
   c.execute('UPDATE vehicles SET device=?,secret_hash=?,last_seen=NULL,position_seen=NULL,payload=NULL,sharing=0,stop_mode=NULL WHERE device=?',(device,self.digest(secret),row['device']))
   c.execute('INSERT OR IGNORE INTO migrated_devices VALUES(?)',(row['device'],))
   c.execute('DELETE FROM migrated_devices WHERE device=?',(device,))
   c.execute('DELETE FROM migrations WHERE device=?',(row['device'],))
   c.execute('DELETE FROM migration_receipts WHERE expires<=?',(time.time(),))
   c.execute('INSERT INTO migration_receipts VALUES(?,?,?)',(self.digest(token),device,migration['expires']))
  self.sessions={k:v for k,v in self.sessions.items() if v.get('device')!=row['device']}
  return {'number':row['number'],'display':row['display'],'migrated':True}

 def telemetry(self,d):
  p=d.get('payload',{});lat=p.get('lat');lon=p.get('lon');accuracy=p.get('accuracy');age=p.get('ageMs')
  if not isinstance(p,dict) or not isinstance(lat,(int,float)) or not isinstance(lon,(int,float)) or not -90<=lat<=90 or not -180<=lon<=180 or not isinstance(accuracy,(int,float)) or not 0<=accuracy<=10000 or not isinstance(age,(int,float)) or not 0<=age<=30000:raise ValueError('Brak świeżej prawidłowej pozycji GPS')
  if len(json.dumps(p))>40000:raise ValueError('Zbyt duża trasa')
  with self.connect() as c:
   recorder_row=self.auth_device(c,d);c.execute('UPDATE vehicles SET payload=?,last_seen=?,position_seen=?,sharing=1 WHERE device=?',(json.dumps(p,ensure_ascii=False),time.time(),time.time(),d['device']))
  try:
   from record777 import log_telemetry
   log_telemetry(recorder_row['number'],p)
  except Exception:
   import logging
   logging.getLogger('srg.record777').exception('Cannot record GPS sample')
  return {'ok':True}
 def update_event(self,c,cmd,message):
  prev=c.execute('SELECT message FROM update_events WHERE cmd=? ORDER BY seen DESC LIMIT 1',(cmd,)).fetchone()
  if not prev or prev[0]!=message:
   c.execute('INSERT INTO update_events VALUES(?,?,?)',(cmd,time.time(),message))
   c.execute('DELETE FROM update_events WHERE cmd=? AND rowid NOT IN (SELECT rowid FROM update_events WHERE cmd=? ORDER BY seen DESC LIMIT 40)',(cmd,cmd))
 def transfer_event(self,cmd,message):
  with self.connect() as c:self.update_event(c,cmd,message)
 def controller_commands(self,d):
  payload=d.get('payload',{})
  ack=payload.get('ack',0) if isinstance(payload,dict) else 0
  now=time.time()
  with self.connect() as c:
   vehicle=self.auth_device(c,d)
   if isinstance(payload,dict):
    code,name,pkg=(payload.get(k) for k in ('versionCode','versionName','package'))
    if type(code) is int and 0<code<=2147483647 and isinstance(name,str) and 0<len(name)<=80 and isinstance(pkg,str) and pkg.startswith('pl.srgmobile.') and len(pkg)<=100:
     c.execute('INSERT INTO controller_versions VALUES(?,?,?,?,?) ON CONFLICT(device) DO UPDATE SET package=excluded.package,versionCode=excluded.versionCode,versionName=excluded.versionName,seen=excluded.seen WHERE excluded.seen>controller_versions.seen',(vehicle['device'],pkg,code,name,now))
   hw=payload.get('hardware') if isinstance(payload,dict) else None
   if isinstance(hw,dict) and len(json.dumps(hw))<=2048:
    c.execute('CREATE TABLE IF NOT EXISTS controller_hw(device TEXT PRIMARY KEY,seen REAL,report TEXT)')
    c.execute('INSERT OR REPLACE INTO controller_hw VALUES(?,?,?)',(vehicle['device'],now,json.dumps(hw)))
   if not c.execute("SELECT 1 FROM sqlite_master WHERE name='controller_updates'").fetchone():
    return {'ok':True}
   if type(ack) is int and ack>0:
    c.execute('UPDATE controller_updates SET received=? WHERE id=? AND device=? AND received IS NULL',(now,ack,vehicle['device']))
    msg=payload.get('updateLog')
    if isinstance(msg,str) and msg.strip() and c.execute('SELECT 1 FROM controller_updates WHERE device=? AND id=? AND expires>?',(vehicle['device'],ack,now)).fetchone():
     self.update_event(c,ack,'Sterownik · '+' '.join(msg.split())[:220])
   row=c.execute('SELECT u.id,t.number,t.code,t.name,t.sha FROM controller_updates u LEFT JOIN controller_tests t ON t.id=u.id WHERE u.device=? AND u.received IS NULL AND u.expires>? ORDER BY u.id DESC LIMIT 1',(vehicle['device'],now)).fetchone()
   if row and row['sha']:
    if (row['number']!=vehicle['number'] or not isinstance(payload,dict) or payload.get('testChannel')!=1
        or pkg!='pl.srgmobile.testgps' or type(code) is not int or not 1159700<=code<row['code']):
     return {'ok':True}
    return {'ok':True,'updateId':row['id'],'test':{'package':pkg,'versionCode':row['code'],'versionName':row['name'],'sha256':row['sha']}}
  return {'ok':True,'updateId':row['id']} if row else {'ok':True}

 def test_apk(self,d):
  with self.connect() as c:
   vehicle=self.auth_device(c,d)
   row=c.execute('SELECT t.sha FROM controller_tests t JOIN controller_updates u ON u.id=t.id WHERE u.id=? AND u.device=? AND t.number=? AND u.expires>? AND NOT EXISTS (SELECT 1 FROM controller_updates n WHERE n.device=u.device AND n.id>u.id)',(d.get('updateId'),vehicle['device'],vehicle['number'],time.time())).fetchone()
  if not row or not isinstance(row['sha'],str) or len(row['sha'])!=64 or not all(ch in '0123456789abcdef' for ch in row['sha']):return None
  file=self.directory/'test-apks'/(row['sha']+'.apk')
  return file if file.is_file() and not file.is_symlink() else None

 def camera_poll(self,d):
  p=d.get('payload',{})
  count=p.get('count')
  session=p.get('session')
  if type(count)!=int or not 1<=count<=64 or not isinstance(session,str) or not 16<=len(session)<=64:raise ValueError('Nieprawidłowa sesja kamer')
  with self.connect() as c:
   vehicle=self.auth_device(c,d)
   n=vehicle['number']
   now=time.time()
   c.execute('CREATE TABLE IF NOT EXISTS camera_watch(number TEXT PRIMARY KEY,session TEXT,seen REAL,channels INTEGER,wanted INTEGER,until REAL)')
   c.execute('INSERT INTO camera_watch VALUES(?,?,?,?,0,0) ON CONFLICT(number) DO UPDATE SET seen=excluded.seen,channels=excluded.channels,session=excluded.session,until=CASE WHEN session=excluded.session AND seen>? THEN until ELSE 0 END',(n,session,now,count,now-10))
   row=c.execute('SELECT wanted FROM camera_watch WHERE number=? AND until>? AND wanted BETWEEN 1 AND channels',(n,now)).fetchone()
   return {'channel':row[0] if row else 0}

 def camera_frame(self,d):
  import base64,binascii
  p=d.get('payload')
  if not isinstance(p,dict):raise ValueError('Brak obrazu')
  channel=p.get('channel');encoded=p.get('jpeg')
  if type(channel) is not int or not 1<=channel<=64 or not isinstance(encoded,str) or len(encoded)>48000:
   raise ValueError('Nieprawidłowy kanał lub rozmiar obrazu')
  try:jpeg=base64.b64decode(encoded,validate=True)
  except binascii.Error:raise ValueError('Nieprawidłowy obraz')
  if not jpeg.startswith(b'\xff\xd8\xff') or not jpeg.endswith(b'\xff\xd9'):
   raise ValueError('Wymagany obraz JPEG')
  now=time.time()
  with self.connect() as c:
   vehicle=self.auth_device(c,d)
   c.execute('CREATE TABLE IF NOT EXISTS camera_frames(number TEXT, channel INTEGER, jpeg BLOB, received REAL, PRIMARY KEY(number,channel))')
   c.execute('DELETE FROM camera_frames WHERE received<?',(now-15,))
   c.execute('INSERT OR REPLACE INTO camera_frames VALUES(?,?,?,?)',(vehicle['number'],channel,jpeg,now))
  with self.lock:
   previous=getattr(self,'camera_cleanup',None)
   if previous:previous.cancel()
   self.camera_cleanup=threading.Timer(16,self.expire_camera_frames)
   self.camera_cleanup.daemon=True
   self.camera_cleanup.start()
  return {'ok':True}

 def expire_camera_frames(self):
  with self.connect() as c:
   c.execute('DELETE FROM camera_frames WHERE received<?',(time.time()-15,))

 def emergency(self,d):
  event=d.get('payload',{}).get('id','')
  if not isinstance(event,str) or len(event)!=36 or any(c not in '0123456789abcdef-' for c in event):
   raise ValueError('Nieprawidłowy identyfikator zgłoszenia')
  with self.connect() as c:
   c.execute('BEGIN IMMEDIATE')
   row=self.auth_device(c,d)
   c.execute('CREATE TABLE IF NOT EXISTS emergency_alerts(id TEXT PRIMARY KEY, number TEXT NOT NULL, display TEXT NOT NULL, received REAL NOT NULL, acknowledged REAL)')
   c.execute('INSERT OR IGNORE INTO emergency_alerts(id,number,display,received) VALUES(?,?,?,?)',(event,row['number'],row['display'],time.time()))
  return {'ok':True}

 def heartbeat(self,d):
  patch=d.get('payload')
  if patch is not None and (not isinstance(patch,dict) or len(json.dumps(patch))>40000):raise ValueError('Nieprawidłowy stan kursu')
  with self.connect() as c:
   row=self.auth_device(c,d);mode=d.get('stopMode')
   if patch is not None:
    # Course updates are independent from satellite observations. Never refresh
    # position_seen or replace coordinates/timestamps from a metadata heartbeat.
    current=json.loads(row['payload']) if row['payload'] else {}
    fields=('duty','tripNo','departure','arrival','serviceCode','stopMode','direction','currentStop','currentStopIndex','nextStop','delay','route')
    current.update({k:patch[k] for k in fields if k in patch})
    c.execute('UPDATE vehicles SET payload=? WHERE device=?',(json.dumps(current,ensure_ascii=False),d['device']))
   c.execute('UPDATE vehicles SET last_seen=?,sharing=1,stop_mode=COALESCE(?,stop_mode) WHERE device=?',(time.time(),mode if mode in ('auto','manual') else None,d['device']))
  return {'ok':True}
 def vehicles(self,device=None):
  with self.connect() as c:rows=c.execute('SELECT * FROM vehicles'+(' WHERE device=?' if device else ''),(device,) if device else ()).fetchall()
  return [{'number':r['number'],'display':r['display'],'sharing':bool(r['sharing']),'online':bool(r['sharing'] and r['last_seen'] and time.time()-r['last_seen']<75),'stopMode':r['stop_mode'],'lastSeen':r['last_seen'],'gpsFresh':bool(r['position_seen'] and time.time()-r['position_seen']<30),'gpsSeen':r['position_seen'],'payload':json.loads(r['payload']) if r['sharing'] and r['payload'] else None} for r in rows]

class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def answer(self,status,data,headers=None):
  raw=json.dumps(data,ensure_ascii=False).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
  for k,v in (headers or {}).items():self.send_header(k,v)
  self.end_headers();self.wfile.write(raw)
 def session(self):
  cookie=self.headers.get('Cookie','');token=next((x.strip()[4:] for x in cookie.split(';') if x.strip().startswith('srg=')),'');session=self.server.fleet.sessions.get(token)
  return session if session and session['expires']>time.time() else None
 def static_public(self,folder,prefix):
  from urllib.parse import urlsplit,unquote
  import mimetypes
  base=(self.server.assets/folder).resolve()
  rel=unquote(urlsplit(self.path).path[len(prefix):]).lstrip('/')
  file=(base/rel).resolve()
  if not file.is_relative_to(base):return self.answer(404,{'error':'Nie znaleziono'})
  if file.is_dir():file=file/'index.html'
  if not file.is_file() or file.suffix.lower() not in ('.html','.css','.js','.png','.jpg','.jpeg','.gif','.svg','.ico','.woff','.woff2','.ttf','.pdf','.apk','.zip'):return self.answer(404,{'error':'Nie znaleziono'})
  import os,shutil
  mime=mimetypes.guess_type(str(file))[0] or 'application/octet-stream'
  if file.suffix in ('.html','.css','.js'):mime+='; charset=utf-8'
  with file.open('rb') as src:
   self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(os.fstat(src.fileno()).st_size));self.send_header('X-Content-Type-Options','nosniff');self.end_headers()
   try:shutil.copyfileobj(src,self.wfile,65536)
   except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
 def static_large(self,folder,prefix):
  # Projekt Debica (OMSI 2): duze pliki strumieniowo, z obsluga Range (wznawianie pobierania)
  from urllib.parse import urlsplit,unquote
  import mimetypes,re
  base=(self.server.assets/folder).resolve()
  rel=unquote(urlsplit(self.path).path[len(prefix):]).lstrip('/')
  file=(base/rel).resolve()
  if not file.is_relative_to(base):return self.answer(404,{'error':'Nie znaleziono'})
  if file.is_dir():file=file/'index.html'
  if not file.is_file() or file.suffix.lower() not in ('.html','.txt','.zip','.sha256'):return self.answer(404,{'error':'Nie znaleziono'})
  size=file.stat().st_size;start,end=0,size-1
  m=re.fullmatch(r'bytes=(\d*)-(\d*)',self.headers.get('Range','').strip())
  if m and (m.group(1) or m.group(2)):
   if m.group(1):start=int(m.group(1));end=min(int(m.group(2)),size-1) if m.group(2) else size-1
   else:start=max(0,size-int(m.group(2)))
   if start>end or start>=size:
    self.send_response(416);self.send_header('Content-Range','bytes */%d'%size);self.send_header('Content-Length','0');self.end_headers();return
   self.send_response(206);self.send_header('Content-Range','bytes %d-%d/%d'%(start,end,size))
  else:self.send_response(200)
  mime=mimetypes.guess_type(str(file))[0] or 'application/octet-stream'
  if file.suffix.lower() in ('.html','.txt','.sha256'):mime='text/plain; charset=utf-8' if file.suffix.lower()!='.html' else 'text/html; charset=utf-8'
  self.send_header('Content-Type',mime);self.send_header('Accept-Ranges','bytes');self.send_header('Content-Length',str(end-start+1));self.send_header('X-Content-Type-Options','nosniff')
  if file.suffix.lower()=='.zip':self.send_header('Content-Disposition','attachment; filename="'+file.name+'"')
  self.end_headers()
  if self.command=='HEAD':return
  left=end-start+1
  try:
   with file.open('rb') as src:
    src.seek(start)
    while left>0:
     chunk=src.read(min(1<<20,left))
     if not chunk:break
     self.wfile.write(chunk);left-=len(chunk)
  except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
 def do_HEAD(self):
  if self.path.startswith('/do-pobrania/omsi-debica/'):return self.static_large('downloads/omsi-debica','/do-pobrania/omsi-debica/')
  self.send_response(405);self.end_headers()
 def do_OPTIONS(self):
  if self.path.split('?',1)[0]!='/api/transfers':return self.send_error(405)
  from mymonis.lcd_transfers import CORS
  self.send_response(204)
  for k,v in CORS.items():self.send_header(k,v)
  self.end_headers()
 def do_GET(self):
  if self.path.split('?',1)[0]=='/api/transfers':
   from mymonis.lcd_transfers import serve as serve_transfers
   return serve_transfers(self)
  if self.path=='/healthz':return self.answer(200,{'ok':True})
  if handle_admin(self):return
  if self.path.split('?',1)[0]=='/do-pobrania/omsi-debica':
   self.send_response(302);self.send_header('Location','/do-pobrania/omsi-debica/');self.end_headers();return
  if self.path.startswith('/do-pobrania/omsi-debica/'):return self.static_large('downloads/omsi-debica','/do-pobrania/omsi-debica/')
  if self.path.split('?',1)[0] in ('/monis','/do-pobrania'):
   self.send_response(302);self.send_header('Location',self.path.split('?',1)[0]+'/');self.end_headers();return
  if self.path.startswith('/monis/'):return self.static_public('monis','/monis/')
  if self.path.startswith('/do-pobrania/'):return self.static_public('downloads','/do-pobrania/')
  if self.path.split("?",1)[0]=="/mymonis" or self.path.startswith("/mymonis/"):
   return self.server.passenger.handle(self)
  if self.path=='/api/vehicles':
   return self.answer(200,{'vehicles':merge_scheduled(self.server.fleet.vehicles(),self.server.schedules),'role':'viewer'})
  if self.path in ('/SRGMobile-TestGPS.apk','/SRGMobile-TestGPS-1.4.91.apk','/SRGMobile-TestGPS-1.4.92.apk','/SRGMobile-TestGPS-1.4.93.apk','/SRGMobile-TestGPS-1.4.94.apk','/SRGMobile-TestGPS-1.4.95.apk','/SRGMobile-TestGPS-1.4.96.apk'):
   file=self.server.assets/self.path.lstrip('/')
   if not file.is_file():return self.answer(404,{'error':'APK unavailable'})
   self.send_response(200);self.send_header('Content-Type','application/vnd.android.package-archive');self.send_header('Content-Disposition','attachment; filename="'+file.name+'"');self.send_header('Content-Length',str(file.stat().st_size));self.end_headers()
   with file.open('rb') as source:
    import shutil
    shutil.copyfileobj(source,self.wfile)
   return
  files={'/':'index.html','/leaflet.js':'leaflet.js','/leaflet.css':'leaflet.css','/offline-roads.js':'offline-roads.js'}
  if self.path not in files:return self.answer(404,{'error':'Nie znaleziono'})
  # Read-only fleet map is public by owner request.
  file=self.server.assets/files[self.path]
  if not file.is_file():return self.answer(404,{'error':'Brak zasobu mapy'})
  compressed=False
  if self.path=='/offline-roads.js' and 'gzip' in self.headers.get('Accept-Encoding',''):
   with self.server.map_lock:
    stamp=file.stat().st_mtime_ns
    if self.server.map_cache is None or self.server.map_cache[0]!=stamp:self.server.map_cache=(stamp,gzip.compress(file.read_bytes(),compresslevel=5))
    raw=self.server.map_cache[1];compressed=True
  else:raw=file.read_bytes()
  self.send_response(200)
  if compressed:self.send_header('Content-Encoding','gzip');self.send_header('Vary','Accept-Encoding')
  self.send_header('Content-Length',str(len(raw)));self.send_header('Content-Type','text/html; charset=utf-8' if self.path=='/' else 'text/css' if self.path.endswith('.css') else 'application/javascript');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(raw)
 def do_POST(self):
  if handle_admin(self):return
  origin=self.headers.get('Origin')
  if origin and origin!='http://'+self.headers.get('Host',''):return self.answer(403,{'error':'Obce pochodzenie żądania'})
  try:
   size=int(self.headers.get('Content-Length','0'))
   if not 0<size<=60000:raise ValueError('Nieprawidłowy rozmiar')
   d=json.loads(self.rfile.read(size));f=self.server.fleet
   if self.path=='/api/login':
    key=self.client_address[0];now=time.time();hits=[t for t in f.attempts.get(key,[]) if now-t<60]
    if len(hits)>=15:return self.answer(429,{'error':'Odczekaj minutę'})
    f.attempts[key]=hits+[now]
    if d.get('login')=='admin':
     with f.connect() as c:stored=c.execute('SELECT value FROM settings WHERE key="admin_hash"').fetchone()[0]
     if not hmac.compare_digest(stored,f.digest(str(d.get('password','')))):return self.answer(401,{'error':'Błędny login lub hasło'})
     s={'role':'admin','expires':now+28800}
    else:
     with f.connect() as c:row=c.execute('SELECT * FROM vehicles WHERE number=?',(str(d.get('login','')).lstrip('0'),)).fetchone()
     if not row or not hmac.compare_digest(row['secret_hash'],f.digest(str(d.get('password','')))):return self.answer(401,{'error':'Błędny numer lub klucz kierowcy'})
     s={'role':'driver','device':row['device'],'expires':now+28800}
    token=secrets.token_urlsafe(32);f.sessions[token]=s;return self.answer(200,{'ok':True},{'Set-Cookie':'srg='+token+'; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800'})
   if self.path=='/api/migration/create':return self.answer(200,f.migration_create(d))
   if self.path=='/api/migration/claim':return self.answer(200,f.migration_claim(d))
   if self.path=='/api/reserve':return self.answer(200,f.reserve(d))
   if self.path=='/api/heartbeat':return self.answer(200,f.heartbeat(d))
   if self.path=='/api/emergency':return self.answer(200,f.emergency(d))
   if self.path in ('/api/camera/frame','/api/controller/commands','/api/camera/poll','/api/controller/test-apk'):
    import ssl
    if not isinstance(self.connection,ssl.SSLSocket):return self.answer(403,{'error':'Wymagane HTTPS'})
    if self.path=='/api/controller/test-apk':
     path=f.test_apk(d)
     if not path:return self.answer(404,{'error':'Brak aktywnego testu'})
     import shutil
     f.transfer_event(d['updateId'],'Rozpoczęto wysyłanie APK')
     with path.open('rb') as apk:
      self.send_response(200)
      self.send_header('Content-Type','application/vnd.android.package-archive')
      self.send_header('Cache-Control','private, no-store')
      self.send_header('Content-Length',str(path.stat().st_size))
      self.end_headers()
      try:
       shutil.copyfileobj(apk,self.wfile,65536)
      except OSError as error:
       f.transfer_event(d['updateId'],'Przerwano wysyłanie APK · '+type(error).__name__)
       raise
      f.transfer_event(d['updateId'],'Serwer wysłał APK')
     return
    if self.path=='/api/camera/poll':return self.answer(200,f.camera_poll(d))
    return self.answer(200,f.camera_frame(d) if self.path=='/api/camera/frame' else f.controller_commands(d))
   if self.path=='/api/telemetry':return self.answer(200,f.telemetry(d))
   if self.path=='/api/stop':
    with f.connect() as c:f.auth_device(c,d);c.execute('UPDATE vehicles SET sharing=0,payload=NULL WHERE device=?',(d['device'],))
    return self.answer(200,{'ok':True})
   if self.path=='/api/release':
    s=self.session()
    if not s or s['role']!='admin':return self.answer(403,{'error':'Tylko administrator'})
    with f.connect() as c:c.execute('DELETE FROM vehicles WHERE number=?',(str(d.get('number','')),))
    return self.answer(200,{'ok':True})
   return self.answer(404,{'error':'Nie znaleziono'})
  except PermissionError as e:self.answer(410,{'error':str(e),'migrated':True})
  except FileExistsError as e:self.answer(409,{'error':str(e)})
  except (ValueError,TypeError,KeyError) as e:self.answer(400,{'error':str(e)})
  except Exception:self.answer(500,{'error':'Błąd serwera'})

def serve(directory,assets,port=8790,host="127.0.0.1"):
 server=FleetHttpServer((host,port),Handler);server.passenger=PassengerApp(root=Path(__file__).parent/"mymonis",base="/mymonis");server.passenger.vehicle_provider=lambda:merge_scheduled(server.fleet.vehicles(),server.schedules);server.passenger.controller_provider=lambda:server.fleet.vehicles();server.fleet=Fleet(directory);server.assets=Path(assets);server.map_lock=threading.Lock();server.map_cache=None;feed=Path(assets)/'schedules.json';server.schedules=json.loads(feed.read_text(encoding='utf-8-sig')).get('trips',[]) if feed.exists() else [];
 from mymonis.auto_updates import attach
 attach(server,Path(__file__).parent/'mymonis',Path(directory)/'data-updates')
 server.start_admin_backend(Path(directory).resolve().parent)
 return server
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--data',required=True);a.add_argument('--assets',required=True);a.add_argument('--port',type=int,default=8790);a.add_argument('--host',default='127.0.0.1');args=a.parse_args();serve(args.data,args.assets,args.port,args.host).serve_forever()
